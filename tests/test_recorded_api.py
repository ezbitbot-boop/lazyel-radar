"""GitHub API를 쓰는 갱신 스크립트를 녹화된 응답(tests/fixtures/github/)으로 돌린다.

녹화본은 2026-12-10에 토큰 없이 받은 공개 응답이다. 시험은 네트워크를 쓰지 않는다(conftest.py).
"""

import io
import json
import sys
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURES = ROOT / "tests" / "fixtures" / "github"
sys.path.insert(0, str(ROOT / "scripts"))

import discover_trending as dt  # noqa: E402
import update_metrics as um  # noqa: E402


def _recording(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class _Response:
    def __init__(self, status, body):
        self.status = status
        self._raw = json.dumps(body).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class Replay:
    """urllib.request.urlopen 대신 녹화본을 돌려준다. 녹화되지 않은 주소는 unmatched에 남긴다."""

    def __init__(self, *names, every_search=None):
        self.by_url = {}
        for name in names:
            recording = _recording(name)
            self.by_url[recording["request"]["url"]] = recording
        self.every_search = _recording(every_search) if every_search else None
        self.requests = []
        self.unmatched = []

    def __call__(self, request, timeout=None):
        self.requests.append(request)
        url = request.full_url
        recording = self.by_url.get(url)
        if recording is None and self.every_search and url.startswith("https://api.github.com/search/repositories?"):
            recording = self.every_search
        if recording is None:
            self.unmatched.append(url)
            raise AssertionError(f"녹화되지 않은 요청: {url}")
        if recording["status"] != 200:
            body = io.BytesIO(json.dumps(recording["body"]).encode("utf-8"))
            raise urllib.error.HTTPError(url, recording["status"], recording["body"].get("message", ""), {}, body)
        return _Response(recording["status"], recording["body"])


def _install(monkeypatch, replay):
    monkeypatch.setattr(um.urllib.request, "urlopen", replay)
    monkeypatch.setattr(dt.urllib.request, "urlopen", replay)
    return replay


# ── update_metrics ──────────────────────────────────────────────────

def test_repo_fetch_reads_the_recorded_metrics(monkeypatch):
    replay = _install(monkeypatch, Replay("repo_ollama_ollama.json"))
    info = um.fetch_repo_data("ollama/ollama")
    assert replay.unmatched == []
    assert info == {
        "stars": 189788,
        "forks": 19498,
        "open_issues": 5052,
        "pushed_at": "2026-12-10T04:16:02Z",
        "description": "Get up and running with Inkling, Kimi, GLM, MiniMax, DeepSeek, gpt-oss, Qwen, Gemma and other models.",
        "archived": False,
    }
    [request] = replay.requests
    assert request.get_header("User-agent") == "lazyel-radar/0.1.0"
    assert request.get_header("Authorization") is None


def test_token_goes_only_into_the_authorization_header(monkeypatch):
    replay = _install(monkeypatch, Replay("repo_ollama_ollama.json"))
    um.fetch_repo_data("ollama/ollama", token="t0ken")
    [request] = replay.requests
    assert request.get_header("Authorization") == "Bearer t0ken"
    assert "t0ken" not in request.full_url


def test_recorded_404_is_not_found(monkeypatch):
    replay = _install(monkeypatch, Replay("repo_missing_404.json"))
    assert um.fetch_repo_data("ollama/this-repo-does-not-exist-lazyel-radar-fixture") == "not_found"
    assert replay.unmatched == []


def test_weekly_update_over_recorded_responses(monkeypatch):
    _install(monkeypatch, Replay("repo_ollama_ollama.json", "repo_missing_404.json"))
    monkeypatch.setattr(um.time, "sleep", lambda _s: None)
    items = [
        {"name": "ollama", "github": "https://github.com/ollama/ollama", "country": "미국 (United States)",
         "country_code": "US", "stars": 1, "forks": 1, "pushed_at": "2026-01-01T00:00:00Z", "rank_global": 2},
        {"name": "gone", "github": "https://github.com/ollama/this-repo-does-not-exist-lazyel-radar-fixture",
         "country": "미국 (United States)", "country_code": "US", "stars": 999999, "forks": 1, "rank_global": 1},
    ]
    now = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
    updated, removals = um.update_items(items, um.fetch_repo_data, now)
    ollama, gone = items
    assert (updated, removals) == (1, [])
    assert (ollama["stars"], ollama["forks"], ollama["rank_global"], ollama["rank_delta"]) == (189788, 19498, 1, "▲1")
    assert ollama["status"] == "🔥 Hot" and ollama["last_synced_at"] == "2026-12-10 12:00:00 UTC"
    assert gone["status"] == "unavailable" and gone["rank_global"] is None and gone["consecutive_unavailable"] == 1


# ── discover_trending ───────────────────────────────────────────────

def test_search_reads_the_recorded_page(monkeypatch):
    replay = _install(monkeypatch, Replay("search_topic_mcp.json"))
    items = dt.search_github("topic:mcp stars:>500", per_page=5)
    assert replay.unmatched == []
    assert [item["full_name"] for item in items] == [
        "morluto/rea", "affaan-m/ECC", "n8n-io/n8n", "Significant-Gravitas/AutoGPT", "langgenius/dify",
    ]
    assert replay.requests[0].get_header("User-agent") == "lazyel-radar/0.1.0"


def test_discovery_keeps_only_untracked_repos(monkeypatch, tmp_path):
    # 쿼리마다 날짜가 붙어 주소가 매주 바뀐다. 모든 검색에 같은 녹화 페이지를 돌려주고, 추적 중인 저장소를 빼는지만 본다.
    replay = _install(monkeypatch, Replay(every_search="search_topic_mcp.json"))
    monkeypatch.setattr(dt, "get_github_token", lambda: None)
    out = tmp_path / "emerging_candidates.json"
    monkeypatch.setattr(dt, "CANDIDATES_PATH", str(out))
    dt.main()
    assert replay.unmatched == []
    assert len(replay.requests) == 5
    assert all("created%3A%3E" in r.full_url or "pushed%3A%3E" in r.full_url for r in replay.requests)
    payload = json.loads(out.read_text(encoding="utf-8"))
    # n8n, AutoGPT, dify는 data/global_creations.json에 이미 있다.
    assert [c["full_name"] for c in payload["candidates"]] == ["morluto/rea", "affaan-m/ECC"]
    assert payload["total_emerging"] == 2


def test_tests_cannot_reach_the_network():
    import urllib.request

    try:
        urllib.request.urlopen("https://api.github.com/repos/ollama/ollama", timeout=2)
    except Exception as error:  # urllib이 감싸도 원인은 conftest의 차단이다
        assert "녹화본" in str(error)
    else:
        raise AssertionError("네트워크 요청이 나갔다")

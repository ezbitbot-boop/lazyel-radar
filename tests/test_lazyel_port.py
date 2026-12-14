"""이름 이식 시험 — lazyradar에서 lazyel-radar로."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_global_readme as gen  # noqa: E402

SKIP_DIRS = {".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".lazyel-radar", "recipes", "digests"}
# 남이 쓴 글이 들어 있는 곳: 순위 자료와 녹화된 API 응답.
THIRD_PARTY = (ROOT / "data", ROOT / "tests" / "fixtures")
TEXT_SUFFIXES = {".py", ".md", ".json", ".yml", ".yaml", ".txt", ".plist", ".example"}


def _our_text_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and Path(base, d) not in THIRD_PARTY]
        for name in files:
            path = Path(base, name)
            if path.suffix in TEXT_SUFFIXES or path.parent == ROOT / "bin" or name.startswith(".git"):
                yield path


def _run(*args, env=None):
    return subprocess.run(
        [sys.executable, *map(str, args)], capture_output=True, text=True, encoding="utf-8",
        cwd=ROOT, env=dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {})),
    )


def _item(name, **kw):
    base = {
        "name": name, "github": f"https://github.com/o/{name}",
        "country": "미국 (United States)", "country_code": "US",
        "author": "o", "model_affinity": "M", "stars": 100, "forks": 10,
        "score": 10.0, "status": "⚡ Active", "summary": "s", "use_case": "u",
        "rank_global": 1, "rank_country": 1, "rank_delta": "−",
    }
    base.update(kw)
    return base


def _generate(tmp_path, monkeypatch, items, meta):
    data = tmp_path / "global_creations.json"
    data.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    readme = tmp_path / "README.md"
    monkeypatch.setattr(gen, "plugin", lambda: meta)
    assert gen.main(["--data", str(data), "--candidates", str(tmp_path / "none.json"), "--readme", str(readme)]) == 0
    return readme.read_text(encoding="utf-8")


# ── 표기 ────────────────────────────────────────────────────────────

def test_brand_is_spelled_lazyel_everywhere():
    # 문서는 Lazyel, 명령과 파일은 lazyel. 대문자 꼴은 계약이 정한 환경변수 접두사(LAZYEL_…)뿐이다.
    wrong = re.compile("Lazy" + "El|LAZY" + "EL(?!_)")
    hits = [
        f"{path.relative_to(ROOT)}:{n}"
        for path in _our_text_files()
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if wrong.search(line)
    ]
    assert hits == []


def test_old_name_survives_only_where_the_move_is_explained():
    explains = {ROOT / "bin" / "lazyradar", ROOT / "CHANGELOG.md", Path(__file__).resolve()}
    hits = [
        f"{path.relative_to(ROOT)}:{n}"
        for path in _our_text_files() if path not in explains
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if "lazyradar" in line.lower() and "lazyel-radar" not in line
    ]
    assert hits == []


# ── 명령 ────────────────────────────────────────────────────────────

def test_new_command_runs_the_leaderboard_and_dates_it():
    done = _run(ROOT / "bin" / "lazyel-radar", "search", "--top", "3")
    assert done.returncode == 0, done.stderr
    assert "Global AI Leaderboard Top 3" in done.stdout
    assert "#01" in done.stdout and "#04" not in done.stdout
    items = json.loads((ROOT / "data" / "global_creations.json").read_text(encoding="utf-8"))
    newest = max(it["last_synced_at"] for it in items if it.get("last_synced_at"))
    assert f"자료 기준: {newest[:16]} UTC" in done.stdout


def test_old_command_points_at_the_new_one_then_runs_it():
    new = _run(ROOT / "bin" / "lazyel-radar", "search", "--top", "3")
    done = _run(ROOT / "bin" / "lazyradar", "search", "--top", "3")
    assert done.returncode == 0, done.stderr
    assert done.stdout == new.stdout  # 같은 명령을 그대로 돌린다
    assert "lazyel-radar search --top 3" in done.stderr and "0.2.0" in done.stderr
    assert "Leaderboard" not in done.stderr  # 안내는 stderr, 결과는 stdout


def test_old_command_passes_on_the_exit_code():
    done = _run(ROOT / "bin" / "lazyradar", "serach")
    assert done.returncode == 2 and "lazyel-radar serach" in done.stderr and "모르는 명령" in done.stderr


def test_unknown_command_is_a_usage_error():
    done = _run(ROOT / "bin" / "lazyel-radar", "serach")
    assert done.returncode == 2 and "모르는 명령" in done.stderr


# ── README ──────────────────────────────────────────────────────────

def test_committed_readme_is_what_the_generator_writes():
    # README의 Lazyel 이름이 손으로 고친 것이면 다음 주간 갱신이 되돌린다.
    assert gen.main(["--check"]) == 0
    assert (ROOT / "README.md").read_text(encoding="utf-8").startswith("# 🛰️ Lazyel Radar:")


def test_readme_check_notices_a_hand_edit(tmp_path, monkeypatch):
    meta = {"version": "0.1.0"}
    _generate(tmp_path, monkeypatch, [_item("x")], meta)
    paths = ["--data", str(tmp_path / "global_creations.json"), "--candidates", str(tmp_path / "none.json"),
             "--readme", str(tmp_path / "README.md")]
    assert gen.main(["--check", *paths]) == 0
    with open(tmp_path / "README.md", "a", encoding="utf-8") as f:
        f.write("손으로 붙인 줄\n")
    assert gen.main(["--check", *paths]) == 1


def test_workflow_badge_and_maintainer_follow_plugin_json(tmp_path, monkeypatch):
    bare = _generate(tmp_path, monkeypatch, [_item("x")], {"version": "0.1.0"})
    assert "actions/workflows" not in bare and "관리 주체" not in bare  # 등록하지 않은 저장소를 가리키지 않는다

    named = _generate(tmp_path, monkeypatch, [_item("x")], {
        "version": "0.1.0",
        "repository": "https://github.com/acme/lazyel-radar",
        "author": {"name": "acme", "url": "https://github.com/acme"},
    })
    assert "(https://github.com/acme/lazyel-radar/actions/workflows/weekly-sync.yml/badge.svg)" in named
    assert "- 관리 주체: [acme](https://github.com/acme)" in named


def test_last_synced_badge_comes_from_the_data_not_the_clock(tmp_path, monkeypatch):
    meta = {"version": "0.1.0"}
    never = _generate(tmp_path, monkeypatch, [_item("x")], meta)
    assert "Last%20Synced-never-blue" in never

    synced = _generate(tmp_path, monkeypatch, [
        _item("old", last_synced_at="2026-09-23 15:17:57 UTC"),
        _item("new", last_synced_at="2026-11-30 07:21:32 UTC"),
    ], meta)
    assert "Last%20Synced-2026-11-30%2007:21%20UTC-blue" in synced

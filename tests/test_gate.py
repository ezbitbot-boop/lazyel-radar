"""완료 관문 시험 — 결과 낱말은 영수증과 지금 파일에서만 나온다."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_global_readme as gen  # noqa: E402
import radar_gate as gate  # noqa: E402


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


def _write_data(root, items):
    (root / "data").mkdir(exist_ok=True)
    (root / "data" / "global_creations.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")


def _regenerate(root):
    assert gen.main([
        "--data", str(root / "data" / "global_creations.json"),
        "--candidates", str(root / "data" / "emerging_candidates.json"),
        "--readme", str(root / "README.md"),
    ]) == 0


@pytest.fixture
def radar(tmp_path):
    """자료와 README가 맞는 작은 레이더 사본."""
    root = tmp_path / "radar"
    root.mkdir()
    _write_data(root, [_item("alpha"), _item("beta", rank_global=2, rank_country=2)])
    (root / "data" / "emerging_candidates.json").write_text('{"candidates": []}', encoding="utf-8")
    _regenerate(root)
    return root, tmp_path / "state"


def test_no_receipt_is_unknown_never_confirmed(radar):
    root, state = radar
    receipt, unreadable = gate.latest_receipt(str(state))
    assert receipt is None
    assert gate.verdict(receipt, str(root), unreadable)[0] == gate.UNKNOWN
    assert gate.cmd_report(str(root), str(state)) == 3


def test_passing_checks_leave_a_receipt_that_confirms(radar):
    root, state = radar
    assert gate.cmd_check(str(root), str(state)) == 0
    receipt, _ = gate.latest_receipt(str(state))
    assert [(c["name"], c["exit"]) for c in receipt["checks"]] == [("data.schema", 0), ("readme.in-sync", 0)]
    assert gate.verdict(receipt, str(root)) == (gate.CONFIRMED, "확인 2개가 모두 종료 0")
    assert gate.cmd_report(str(root), str(state)) == 0


def test_change_after_the_check_voids_the_receipt(radar):
    root, state = radar
    assert gate.cmd_check(str(root), str(state)) == 0
    with open(root / "README.md", "a", encoding="utf-8") as f:
        f.write("확인한 뒤에 붙인 줄\n")
    word, reason = gate.verdict(gate.latest_receipt(str(state))[0], str(root))
    assert word == gate.UNKNOWN and "README.md" in reason
    assert gate.cmd_report(str(root), str(state)) == 3


def test_broken_data_fails_and_the_log_says_why(radar):
    root, state = radar
    _write_data(root, [_item("alpha"), _item("alpha")])  # 같은 저장소 두 번
    _regenerate(root)
    assert gate.cmd_check(str(root), str(state)) == 1
    receipt, _ = gate.latest_receipt(str(state))
    by_name = {c["name"]: c for c in receipt["checks"]}
    assert by_name["data.schema"]["exit"] == 1 and by_name["readme.in-sync"]["exit"] == 0
    log = (state / "receipts" / by_name["data.schema"]["log"]).read_text(encoding="utf-8")
    assert "중복 레포" in log
    word, reason = gate.verdict(receipt, str(root))
    assert word == gate.FAILED and "data.schema (종료 1)" in reason


def test_readme_left_behind_by_new_data_fails(radar):
    root, state = radar
    _write_data(root, [_item("alpha"), _item("gamma", rank_global=2, rank_country=2)])  # README는 다시 만들지 않았다
    assert gate.cmd_check(str(root), str(state)) == 1
    word, reason = gate.verdict(gate.latest_receipt(str(state))[0], str(root))
    assert word == gate.FAILED and "readme.in-sync (종료 1)" in reason


def test_timeout_is_unknown_not_failed(radar):
    root, state = radar
    slow = [("slow", [sys.executable, "-c", "import time; time.sleep(30)"])]
    receipt = gate.run_checks(str(root), str(state), checks=slow, timeout=0.5)
    assert receipt["checks"][0]["timed_out"] is True and receipt["checks"][0]["exit"] is None
    word, reason = gate.verdict(receipt, str(root))
    assert word == gate.UNKNOWN and "slow" in reason


def test_command_that_cannot_start_is_unknown(radar):
    root, state = radar
    receipt = gate.run_checks(str(root), str(state), checks=[("ghost", [str(root / "no-such-program")])])
    assert receipt["checks"][0]["exit"] == 127
    assert gate.verdict(receipt, str(root))[0] == gate.UNKNOWN
    assert gate.cmd_report(str(root), str(state)) == 3


def test_unreadable_latest_receipt_is_unknown(radar):
    root, state = radar
    assert gate.cmd_check(str(root), str(state)) == 0
    (state / "receipts" / "99991231T235959000000Z.json").write_text("{잘린 영수증", encoding="utf-8")
    receipt, unreadable = gate.latest_receipt(str(state))
    assert receipt is None and "99991231T235959000000Z.json" in unreadable
    assert gate.cmd_report(str(root), str(state)) == 3


def test_partial_success_is_not_a_completed_gate(radar):
    root, state = radar
    gate.run_checks(str(root), str(state), checks=[("data.schema", [sys.executable, "--version"])])
    assert gate.cmd_report(str(root), str(state)) == 3


def test_edits_during_a_check_cannot_be_certified(radar):
    root, state = radar
    checks = gate.default_checks(str(root))
    checks[-1] = (checks[-1][0], [sys.executable, "-c",
                                  "import sys; open(sys.argv[1], 'a').write('changed')",
                                  str(root / "README.md")])
    receipt = gate.run_checks(str(root), str(state), checks=checks)
    assert receipt["changed_during_check"] == ["README.md"]
    assert gate.cmd_report(str(root), str(state)) == 3


def test_an_earlier_pass_does_not_cover_a_later_failure(radar):
    root, state = radar
    assert gate.cmd_check(str(root), str(state)) == 0
    _write_data(root, [_item("alpha"), _item("alpha")])
    _regenerate(root)
    assert gate.cmd_check(str(root), str(state)) == 1
    assert gate.cmd_report(str(root), str(state)) == 1  # 가장 최근 영수증만 본다


def test_committed_radar_passes_its_own_gate_through_the_cli(tmp_path):
    env = dict(os.environ, PYTHONIOENCODING="utf-8", LAZYEL_RADAR_STATE_DIR=str(tmp_path / "state"))
    cli = [sys.executable, str(ROOT / "bin" / "lazyel-radar")]
    before = subprocess.run([*cli, "report"], capture_output=True, text=True, encoding="utf-8", env=env)
    assert before.returncode == 3 and "판정불가" in before.stdout
    check = subprocess.run([*cli, "check"], capture_output=True, text=True, encoding="utf-8", env=env)
    assert check.returncode == 0, check.stdout + check.stderr
    after = subprocess.run([*cli, "report"], capture_output=True, text=True, encoding="utf-8", env=env)
    assert after.returncode == 0 and "확인됨" in after.stdout

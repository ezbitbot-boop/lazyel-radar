"""완료 관문. 레이더 갱신이 끝났다는 말은 영수증에서만 나온다.

check  : 정해진 확인 명령을 실제로 돌리고, 종료 코드와 그때의 파일 해시를 영수증으로 남긴다.
report : 가장 최근 영수증만 보고 확인됨 / 실패 / 판정불가 중 하나를 낸다.

결과 낱말과 종료 코드는 Lazyel 코어의 것을 따른다: 확인됨 0, 실패 1, 판정불가 3.
영수증이 없거나, 확인이 시간을 넘겼거나, 확인한 뒤에 파일이 바뀌었으면 판정불가다.
"""

import hashlib
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone

from radar_meta import ROOT

CONFIRMED, FAILED, UNKNOWN = "확인됨", "실패", "판정불가"
EXIT_CODES = {CONFIRMED: 0, FAILED: 1, UNKNOWN: 3}
TIMEOUT_SECONDS = 120
# 영수증이 보증하는 파일. 확인한 뒤 이 가운데 하나라도 바뀌면 영수증은 효력을 잃는다.
VOUCHED = ("data/global_creations.json", "data/emerging_candidates.json", "README.md")


def state_dir() -> str:
    return os.environ.get("LAZYEL_RADAR_STATE_DIR") or os.path.join(os.getcwd(), ".lazyel-radar")


def default_checks(root: str) -> list:
    scripts = os.path.join(ROOT, "scripts")
    data = os.path.join(root, "data", "global_creations.json")
    return [
        ("data.schema", [sys.executable, os.path.join(scripts, "validate_data.py"), "--data", data]),
        ("readme.in-sync", [
            sys.executable, os.path.join(scripts, "generate_global_readme.py"), "--check",
            "--data", data,
            "--candidates", os.path.join(root, "data", "emerging_candidates.json"),
            "--readme", os.path.join(root, "README.md"),
        ]),
    ]


def tree_hashes(root: str) -> dict:
    hashes = {}
    for rel in VOUCHED:
        try:
            with open(os.path.join(root, rel), "rb") as f:
                hashes[rel] = hashlib.sha256(f.read()).hexdigest()
        except OSError:
            hashes[rel] = None
    return hashes


def run_checks(root: str, state: str, checks=None, timeout: float = TIMEOUT_SECONDS) -> dict:
    """확인 명령을 차례로 돌리고 영수증을 쓴 뒤 돌려준다."""
    receipts = os.path.join(state, "receipts")
    os.makedirs(receipts, exist_ok=True)
    now = datetime.now(timezone.utc)
    receipt_id = now.strftime("%Y%m%dT%H%M%S%fZ")
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    results = []
    before = tree_hashes(root)
    for name, command in checks if checks is not None else default_checks(root):
        log_name = f"{receipt_id}.{name}.log"
        started = time.monotonic()
        timed_out = False
        with open(os.path.join(receipts, log_name), "wb") as log:
            try:
                code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=timeout, env=env).returncode
            except subprocess.TimeoutExpired:
                code, timed_out = None, True
            except OSError as error:
                log.write(f"실행하지 못했다: {error}\n".encode("utf-8"))
                code = 127
        results.append({
            "name": name,
            "command": command,
            "exit": code,
            "timed_out": timed_out,
            "seconds": round(time.monotonic() - started, 2),
            "log": log_name,
        })
    after = tree_hashes(root)
    receipt = {
        "version": 1,
        "id": receipt_id,
        "checked_at": now.strftime("%Y-%m-%d %H:%M:%S UTC"),
        "checks": results,
        "tree": after,
        "changed_during_check": [rel for rel in VOUCHED if before[rel] != after[rel]],
    }
    with open(os.path.join(receipts, f"{receipt_id}.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(receipt, f, ensure_ascii=False, indent=2)
        f.write("\n")
    return receipt


def latest_receipt(state: str):
    """(영수증, 읽지 못한 이유). 영수증이 없으면 (None, None)."""
    receipts = os.path.join(state, "receipts")
    try:
        names = sorted(name for name in os.listdir(receipts) if name.endswith("Z.json"))
    except OSError:
        return None, None
    if not names:
        return None, None
    try:
        with open(os.path.join(receipts, names[-1]), "r", encoding="utf-8") as f:
            receipt = json.load(f)
        if not isinstance(receipt.get("checks"), list) or not isinstance(receipt.get("tree"), dict):
            raise ValueError("checks 또는 tree가 없다")
        if receipt.get("version") != 1 or receipt.get("id") != names[-1][:-5]:
            raise ValueError("영수증 버전 또는 식별자가 맞지 않는다")
        if any(not isinstance(check, dict) or not isinstance(check.get("name"), str)
               or type(check.get("timed_out")) is not bool for check in receipt["checks"]):
            raise ValueError("확인 명령 기록이 잘못되었다")
        return receipt, None
    except (OSError, ValueError, AttributeError) as error:
        return None, f"최근 영수증 {names[-1]}을 읽지 못했다 ({error})"


def verdict(receipt, root: str, unreadable=None) -> tuple:
    """(결과 낱말, 이유). 영수증과 지금 파일 해시에서만 나온다."""
    if unreadable:
        return UNKNOWN, unreadable
    if receipt is None:
        return UNKNOWN, "영수증이 없다. lazyel-radar check를 먼저 돌린다"
    if receipt.get("changed_during_check"):
        return UNKNOWN, "확인 중 자료가 바뀌었다. lazyel-radar check를 다시 돌린다"
    now = tree_hashes(root)
    changed = [rel for rel in VOUCHED if receipt["tree"].get(rel) != now[rel]]
    if changed:
        return UNKNOWN, f"확인한 뒤에 바뀌었다: {', '.join(changed)}. lazyel-radar check를 다시 돌린다"
    checks = receipt["checks"]
    if not checks:
        return UNKNOWN, "영수증에 확인 명령이 하나도 없다"
    slow = [check["name"] for check in checks if check.get("timed_out")]
    if slow:
        return UNKNOWN, f"시간을 넘겼다: {', '.join(slow)}"
    for check in checks:
        code = check.get("exit")
        if type(code) is not int or code in (126, 127) or code < 0:
            return UNKNOWN, f"{check['name']}: 확인 명령을 마치지 못했다 (종료 {code})"
    failed = [f"{check['name']} (종료 {check.get('exit')})" for check in checks if check.get("exit") != 0]
    if failed:
        return FAILED, f"통과하지 못했다: {', '.join(failed)}"
    if [check["name"] for check in checks] != [name for name, _ in default_checks(root)]:
        return UNKNOWN, "필수 확인 명령 기록이 맞지 않는다"
    if any(digest is None for digest in now.values()):
        return UNKNOWN, "보증 대상 파일을 읽지 못했다"
    return CONFIRMED, f"확인 {len(checks)}개가 모두 종료 0"


def print_report(receipt, root: str, state: str, unreadable=None) -> int:
    word, reason = verdict(receipt, root, unreadable)
    if receipt:
        for check in receipt["checks"]:
            outcome = "시간 초과" if check.get("timed_out") else f"종료 {check.get('exit')}"
            print(f"  {check['name']}: {outcome} ({check.get('seconds')}초, 로그 {check.get('log')})")
        print(f"영수증: {os.path.join(state, 'receipts', receipt['id'] + '.json')} ({receipt.get('checked_at')})")
    print(f"{word}: {reason}")
    return EXIT_CODES[word]


def cmd_check(root: str = ROOT, state=None) -> int:
    state = state or state_dir()
    return print_report(run_checks(root, state), root, state)


def cmd_report(root: str = ROOT, state=None) -> int:
    state = state or state_dir()
    receipt, unreadable = latest_receipt(state)
    return print_report(receipt, root, state, unreadable)

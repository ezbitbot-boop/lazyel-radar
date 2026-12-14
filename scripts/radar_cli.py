"""lazyel-radar 명령. 조회 명령은 기존 스크립트를 그대로 부르고, 관문과 doctor만 여기서 돈다."""

import json
import os
import subprocess
import sys

import radar_doctor
import radar_gate
from radar_meta import NAME, ROOT, last_synced, plugin

USAGE = f"""사용법: {NAME} <명령> [옵션]

  search [옵션]   순위 조회. 옵션은 scripts/search.py와 같다
                  (--country kr, --top 10, --model, --query, --list-countries, --list-categories)
  adopt <도구>    도입 레시피. 옵션은 scripts/adopt.py와 같다 (--list, --save)
  validate        자료 규칙 검사
  check           완료 확인. 확인 명령을 돌리고 영수증을 남긴다
  report          최근 영수증으로 확인됨 / 실패 / 판정불가를 낸다
  doctor          설치 상태와 Lazyel 애드온 계약 검사
  version         버전

종료 코드: 0 확인됨 또는 정상, 1 실패, 2 쓰는 법이 틀림, 3 판정불가
"""

PASSTHROUGH = {"search": "search.py", "adopt": "adopt.py", "validate": "validate_data.py"}


def _data_stamp() -> str:
    try:
        with open(os.path.join(ROOT, "data", "global_creations.json"), "r", encoding="utf-8") as f:
            raw = json.load(f)
    except (OSError, ValueError):
        return "모름"
    return last_synced(raw if isinstance(raw, list) else raw.get("items", [])) or "모름"


def main(argv) -> int:
    if sys.stdout:
        sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(USAGE)
        return 0 if argv else 2
    command, rest = argv[0], list(argv[1:])
    if command in PASSTHROUGH:
        script = os.path.join(ROOT, "scripts", PASSTHROUGH[command])
        code = subprocess.run([sys.executable, script, *rest], env=dict(os.environ, PYTHONIOENCODING="utf-8")).returncode
        if command == "search" and code == 0:
            print(f"자료 기준: {_data_stamp()} (주간 갱신)")
        return code
    if rest:
        print(f"{NAME} {command}: 인자를 받지 않는다\n", file=sys.stderr)
        return 2
    if command == "check":
        return radar_gate.cmd_check()
    if command == "report":
        return radar_gate.cmd_report()
    if command == "doctor":
        return radar_doctor.main()
    if command == "version":
        print(f"{NAME} {plugin()['version']}")
        return 0
    print(f"{NAME}: 모르는 명령 '{command}'\n\n{USAGE}", file=sys.stderr)
    return 2

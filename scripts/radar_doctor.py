"""lazyel-radar doctor: 설치 상태와 Lazyel 애드온 계약 v1을 오프라인으로 검사한다.

읽기만 한다. 네트워크를 쓰지 않고, 코어 쪽에서는 plugin.json의 이름과 버전만 읽는다.
FAIL이 하나라도 있으면 종료 코드 1이다.
"""

import hashlib
import json
import os
import re
import sys

import validate_data
from radar_meta import ROOT
from radar_schema import validate

# 코어의 상한(lib/budget.mjs, lib/registry.mjs)과 같은 값이다.
RULES_MAX = 1500
DESCRIPTION_CHARS_MAX = 1024
DESCRIPTION_BYTES_ADVISED = 300
SESSION_LINE_BYTES_MAX = 160
MIN_PYTHON = (3, 9)


def _json(root, rel):
    with open(os.path.join(root, rel), "r", encoding="utf-8") as f:
        return json.load(f)


def _bytes(text: str) -> int:
    return len(text.encode("utf-8"))


def frontmatter(text: str) -> dict:
    """SKILL.md 머리말에서 `키: 값`과 접힌 블록(`키: >-`)만 읽는다."""
    match = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?", text, re.S)
    fields, key = {}, None
    for line in match.group(1).splitlines() if match else []:
        pair = re.match(r"^([A-Za-z][\w-]*):\s*(.*)$", line)
        if pair:
            key = pair.group(1)
            value = pair.group(2)
            fields[key] = "" if re.match(r"^[>|][+-]?$", value) else value.strip("\"'")
        elif key and re.match(r"^\s+\S", line):
            fields[key] = f"{fields[key]} {line.strip()}".strip()
    return fields


def satisfies(version: str, wanted: str) -> bool:
    """`>=0.1.0 <1.0.0` 꼴의 범위. 코어 registry의 satisfies와 같은 규칙이다."""
    def parse(text):
        return [int(re.match(r"\d*", part).group() or 0) for part in re.split(r"[.+-]", text)[:3]]

    have = parse(version)
    for part in wanted.split():
        match = re.match(r"^(>=|<=|>|<|=)?(\d+\.\d+\.\d+)$", part)
        if not match:
            return False
        want = parse(match.group(2))
        op = match.group(1) or "="
        ok = {">=": have >= want, "<=": have <= want, ">": have > want, "<": have < want, "=": have == want}[op]
        if not ok:
            return False
    return True


def _find_cores(root):
    """형제 폴더에서 코어를 찾는다. 코어의 plugin.json 이름과 버전만 읽는다."""
    parent = os.path.dirname(os.path.realpath(root))
    found = []
    try:
        names = sorted(os.listdir(parent))
    except OSError:
        return found
    for name in names:
        try:
            meta = _json(os.path.join(parent, name), "plugin.json")
        except (OSError, ValueError):
            continue
        if isinstance(meta, dict) and meta.get("name") == "lazyel":
            found.append((name, str(meta.get("version", "?"))))
    return found


def run(root: str = ROOT) -> list:
    rows = []

    def add(level, name, detail):
        rows.append((level, name, detail))

    ok = sys.version_info >= MIN_PYTHON
    add("PASS" if ok else "FAIL", "python", f"{sys.version.split()[0]} (필요: {'.'.join(map(str, MIN_PYTHON))} 이상)")

    # 계약 사본이 고정한 해시와 같은지 먼저 본다. 아래 검사가 이 사본을 쓴다.
    try:
        pin = _json(root, "contract/PIN.json")
        drift = []
        for rel, want in pin["sha256"].items():
            with open(os.path.join(root, "contract", rel), "rb") as f:
                if hashlib.sha256(f.read()).hexdigest() != want:
                    drift.append(rel)
        if drift:
            add("FAIL", "contract.pin", f"사본이 PIN.json과 다르다: {', '.join(drift)}")
        else:
            add("PASS", "contract.pin", f"계약 v{pin['contract']} 사본 {len(pin['sha256'])}개가 PIN.json과 같다")
    except (OSError, ValueError, KeyError) as error:
        add("FAIL", "contract.pin", f"contract/PIN.json을 읽지 못했다: {error}")

    plugin = addon = None
    try:
        plugin = _json(root, "plugin.json")
        errors = validate(_json(root, "contract/plugin.schema.json"), plugin)
        if errors:
            add("FAIL", "plugin.schema", errors[0])
        else:
            add("PASS", "plugin.schema", f"plugin.json이 공식 스키마에 맞는다 ({plugin['name']} {plugin.get('version')})")
    except (OSError, ValueError) as error:
        add("FAIL", "plugin.schema", f"plugin.json: {error}")

    try:
        addon = _json(root, "lazyel.addon.json")
        errors = validate(_json(root, "contract/addon.schema.json"), addon)
        if errors:
            add("FAIL", "addon.schema", errors[0])
        elif plugin and (addon["id"] != plugin.get("name") or addon["version"] != plugin.get("version")):
            add("FAIL", "addon.schema", "lazyel.addon.json의 id와 version이 plugin.json의 name, version과 같아야 한다")
        else:
            add("PASS", "addon.schema", f"lazyel.addon.json이 계약 v{addon['contract']}에 맞는다")
    except (OSError, ValueError) as error:
        addon = None
        add("FAIL", "addon.schema", f"lazyel.addon.json: {error}")

    if addon and addon.get("routing"):
        try:
            fragment = _json(root, addon["routing"])
            errors = validate(_json(root, "contract/routing.schema.json"), fragment)
            missing = [
                kind for kind, spec in fragment.get("task_kinds", {}).items()
                if spec.get("role") not in fragment.get("roles", {})
            ]
            # 조각은 역할과 등급만 요청한다. 원소 이름 검사는 코어(lazyel addons)가 자기 등급표로 한다.
            pinned = re.search(r"gemini-|claude-|gpt-", json.dumps(fragment, ensure_ascii=False), re.I)
            if errors:
                add("FAIL", "routing", errors[0])
            elif missing:
                add("FAIL", "routing", f"없는 역할을 가리킨다: {', '.join(missing)}")
            elif pinned:
                add("FAIL", "routing", f'라우팅 조각에 모델 이름이 있다 ("{pinned.group()}")')
            else:
                add("PASS", "routing", f"역할 {len(fragment.get('roles', {}))}개가 등급만 요청한다. 모델 이름 없음")
        except (OSError, ValueError) as error:
            add("FAIL", "routing", f"{addon['routing']}: {error}")

    if addon:
        declared = addon.get("alwaysOn", {}).get("rulesBytes", 0)
        rules_dir = os.path.join(root, "rules")
        actual = 0
        if os.path.isdir(rules_dir):
            for base, _dirs, files in os.walk(rules_dir):
                actual += sum(os.path.getsize(os.path.join(base, name)) for name in files)
        line = addon.get("alwaysOn", {}).get("sessionLine", "")
        detail = f"상시 규칙 {actual} B (선언 {declared} B, 상한 {RULES_MAX} B), 세션 한 줄 {_bytes(line)} B"
        if actual > declared or declared > RULES_MAX or _bytes(line) > SESSION_LINE_BYTES_MAX:
            add("FAIL", "budget.always-on", detail)
        else:
            add("PASS", "budget.always-on", detail)

        state = addon.get("state", {})
        if state.get("dir") == ".lazyel" or state.get("env") == "LAZYEL_":
            add("FAIL", "state", "코어의 .lazyel/ 과 LAZYEL_ 을 쓰면 안 된다")
        else:
            add("PASS", "state", f"상태 폴더 {state.get('dir')}/, 환경변수 {state.get('env')}*")

    skills_dir = os.path.join(root, "skills")
    skill_names = sorted(os.listdir(skills_dir)) if os.path.isdir(skills_dir) else []
    for name in skill_names:
        try:
            with open(os.path.join(skills_dir, name, "SKILL.md"), "r", encoding="utf-8") as f:
                fields = frontmatter(f.read())
        except OSError as error:
            add("FAIL", f"skill.{name}", f"SKILL.md를 읽지 못했다: {error}")
            continue
        description = fields.get("description", "")
        if fields.get("name") != name:
            add("FAIL", f"skill.{name}", f"폴더 이름과 name이 다르다 ({fields.get('name')})")
        elif not description or len(description) > DESCRIPTION_CHARS_MAX:
            add("FAIL", f"skill.{name}", f"description {len(description)}자 (1자 이상 {DESCRIPTION_CHARS_MAX}자 이하)")
        else:
            level = "PASS" if _bytes(description) <= DESCRIPTION_BYTES_ADVISED else "WARN"
            add(level, f"skill.{name}", f"description {_bytes(description)} B (권장 {DESCRIPTION_BYTES_ADVISED} B 이하)")

    # 훅도 `agy` 실행도 없다. 스크립트에 끼어들면 계정 안전 기본값이 깨진다.
    wrappers = []
    for folder in ("bin", "scripts"):
        if not os.path.isdir(os.path.join(root, folder)):
            continue
        for name in sorted(os.listdir(os.path.join(root, folder))):
            path = os.path.join(root, folder, name)
            if not os.path.isfile(path) or name == os.path.basename(__file__):
                continue
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                if re.search(r"""["'\[ ]agy["' ]""", f.read()):
                    wrappers.append(f"{folder}/{name}")
    if os.path.exists(os.path.join(root, "hooks.json")) or wrappers:
        add("FAIL", "safety", f"훅 또는 agy 실행이 있다: {', '.join(wrappers) or 'hooks.json'}")
    else:
        add("PASS", "safety", "훅 없음, agy 실행 없음")

    try:
        raw = _json(root, "data/global_creations.json")
        items = raw if isinstance(raw, list) else raw.get("items", [])
        errors = validate_data.validate(items)
        if errors:
            add("FAIL", "data", f"자료 위반 {len(errors)}건. 첫 건: {errors[0]}")
        else:
            add("PASS", "data", f"추적 항목 {len(items)}개가 자료 규칙에 맞는다")
    except (OSError, ValueError) as error:
        add("FAIL", "data", f"data/global_creations.json: {error}")

    cores = _find_cores(root)
    wanted = (addon or {}).get("requires", {}).get("lazyel")
    if not cores:
        add("NOTE", "core", "형제 폴더에 Lazyel 코어가 없다. 단독으로 돈다")
    else:
        folder, version = cores[0]
        more = f" 외 {len(cores) - 1}개" if len(cores) > 1 else ""
        if wanted and not satisfies(version, wanted):
            add("WARN", "core", f"코어 lazyel {version} (폴더 {folder}{more})이 요구 범위 {wanted} 밖이다")
        else:
            add("PASS", "core", f"코어 lazyel {version} (폴더 {folder}{more}). 켜짐 여부는 호스트 화면에서 본다")
    return rows


def main(root: str = ROOT) -> int:
    rows = run(root)
    for level, name, detail in rows:
        print(f"{level:<4}  {name:<18}  {detail}")
    fails = sum(level == "FAIL" for level, _name, _detail in rows)
    warns = sum(level == "WARN" for level, _name, _detail in rows)
    print(f"FAIL {fails}, WARN {warns}")
    return 1 if fails else 0

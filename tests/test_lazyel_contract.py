"""적합성 시험 — Lazyel 코어의 코드로 이 애드온을 읽어 본다.

애드온은 실행 중에 코어를 읽지 않는다. 이 시험만 코어 체크아웃이 있을 때 코어의 registry,
classify, 완료 확인 검사를 불러, 코어가 이 폴더를 지금 모습 그대로 받아들이는지 본다.
코어는 LAZYEL_RADAR_CORE 또는 형제 폴더(plugin.json의 extensions.lazyel.role이 core)에서 찾는다.
코어나 node가 없으면 건너뛴다.
"""

import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _find_core():
    named = os.environ.get("LAZYEL_RADAR_CORE")
    candidates = [Path(named)] if named else sorted(p for p in ROOT.resolve().parent.iterdir() if p.is_dir())
    for path in candidates:
        try:
            meta = json.loads((path / "plugin.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        role = (meta.get("extensions") or {}).get("lazyel", {}).get("role")
        if role == "core" and (path / "lib" / "registry.mjs").is_file():
            return path
    return None


CORE = _find_core()
NODE = shutil.which("node")
pytestmark = pytest.mark.skipif(
    CORE is None or NODE is None,
    reason="Lazyel 코어 체크아웃(LAZYEL_RADAR_CORE 또는 형제 폴더)이나 node가 없다",
)

LOOKUPS = ["기술 레이더에서 한국 Top 20 순위를 보여 줘", "Show me the tech radar top 10"]
REFRESHES = ["레이더 갱신 돌리고 README 다시 만들어", "run the radar refresh for this week"]
OTHERS = ["실패하는 테스트를 고치고 통과 로그를 남겨 줘", "README의 설치 절차를 확인해 줘", "fix the login bug"]
DONE_COMMANDS = ["python bin/lazyel-radar check", "python3 bin/lazyel-radar report"]

PROBE = """
import { pathToFileURL } from 'node:url';
const [core, parent, home, workspace, input] = process.argv.slice(2);
const load = (rel) => import(pathToFileURL(`${core}/lib/${rel}`).href);
const { discoverAddons } = await load('registry.mjs');
const { loadConfig } = await load('config.mjs');
const { classify } = await load('classify.mjs');
const { screenDoneCommand } = await load('run.mjs');
const { tasks, done } = JSON.parse(input);
const registry = discoverAddons({ coreRoot: core, parent });
const config = loadConfig({ root: core, home });
const classified = Object.fromEntries(tasks.map((t) => {
  const c = classify(t, { config, registry });
  return [t, { kinds: c.kinds, role: c.role, tier: c.tier }];
}));
const screened = Object.fromEntries(done.map((cmd) => {
  try { screenDoneCommand(cmd, { workspace }); return [cmd, 'accepted']; }
  catch (error) { return [cmd, `refused: ${error.message}`]; }
}));
console.log(JSON.stringify({ registry, configOk: config.ok, classified, screened }));
"""


@pytest.fixture(scope="module")
def core_view(tmp_path_factory):
    scratch = tmp_path_factory.mktemp("core")
    parent = scratch / "plugins"
    parent.mkdir()
    (parent / "lazyel-radar").symlink_to(ROOT, target_is_directory=True)
    (scratch / "home").mkdir()
    probe = scratch / "probe.mjs"
    probe.write_text(PROBE, encoding="utf-8")
    payload = json.dumps({"tasks": LOOKUPS + REFRESHES + OTHERS, "done": DONE_COMMANDS}, ensure_ascii=False)
    done = subprocess.run(
        [NODE, str(probe), str(CORE), str(parent), str(scratch / "home"), str(ROOT), payload],
        capture_output=True, text=True, encoding="utf-8", timeout=60,
        env=dict(os.environ, LAZYEL_HOME=str(scratch / "home")),
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


def _json(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def test_core_finds_the_add_on_in_a_sibling_folder_without_problems(core_view):
    registry = core_view["registry"]
    assert registry["problems"] == []
    [addon] = registry["addons"]
    manifest = _json("lazyel.addon.json")
    assert (addon["id"], addon["version"]) == ("lazyel-radar", manifest["version"])
    assert addon["rulesBytes"] == 0 and addon["sessionLine"] is None
    assert addon["state"] == {"dir": ".lazyel-radar", "env": "LAZYEL_RADAR_"}
    assert registry["providers"] == {cap: "lazyel-radar" for cap in manifest["provides"]}
    assert addon["protected"] == {"kinds": [], "signals": [], "paths": []}


def test_core_takes_the_roles_as_tiers_with_the_rules_intact(core_view):
    [addon] = core_view["registry"]["addons"]
    fragment = _json("lazyel/routing.json")
    assert sorted(addon["kinds"]) == ["lazyel-radar.lookup", "lazyel-radar.refresh"]
    for name, spec in fragment["roles"].items():
        role = addon["roles"][f"lazyel-radar.{name}"]
        assert (role["tier"], role["level"]) == (spec["tier"], spec["level"])
        assert role["rule"] == spec["rule"]  # 코어의 주입 검사를 그대로 통과한다
        assert role["delegation"] == "allowed" and role["measured"] is None


def test_core_classifier_sends_radar_work_here_and_nothing_else(core_view):
    assert core_view["configOk"] is True
    classified = core_view["classified"]
    for task in LOOKUPS:
        assert classified[task]["kinds"] == ["lazyel-radar.lookup"], task
        assert (classified[task]["role"], classified[task]["tier"]) == ("lazyel-radar.lookup", "flash"), task
    for task in REFRESHES:
        assert "lazyel-radar.refresh" in classified[task]["kinds"], task
    for task in OTHERS:
        assert not any(kind.startswith("lazyel-radar.") for kind in classified[task]["kinds"]), task


def test_core_accepts_the_gate_as_a_done_check(core_view):
    assert core_view["screened"] == {command: "accepted" for command in DONE_COMMANDS}


def test_contract_copies_match_the_core_byte_for_byte():
    for name in _json("contract/PIN.json")["sha256"]:
        ours = hashlib.sha256((ROOT / "contract" / name).read_bytes()).hexdigest()
        core = hashlib.sha256((CORE / "contract" / name).read_bytes()).hexdigest()
        assert ours == core, name

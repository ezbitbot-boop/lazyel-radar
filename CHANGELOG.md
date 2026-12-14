# Changelog

## 0.1.0 — lazyradar becomes Lazyel Radar (unreleased)

lazyradar is now `lazyel-radar`, a Lazyel add-on that also runs alone. The data, the ranking formula
and the weekly pipeline are unchanged.

Core `eba8638`: the three contract schemas are unchanged. A check that cannot start or is interrupted is inconclusive, not a finding against the data. For `/lz`, create the radar receipt with `check` and use the read-only `report` as the done check.

The `/radar` skill advertises a one-line lookup description. The README now distinguishes enabling the host skill from core discovery.

### Moving from lazyradar

| Before | Now |
|---|---|
| `python scripts/search.py --country kr` | `python bin/lazyel-radar search --country kr` (same options) |
| `python scripts/adopt.py fastmcp` | `python bin/lazyel-radar adopt fastmcp` |
| `python scripts/validate_data.py` | `python bin/lazyel-radar validate` |
| workflow "Weekly lazyradar Sync & Leaderboard" | "Weekly lazyel-radar Sync & Leaderboard" |
| issue title "lazyradar cleanup: …" | "lazyel-radar cleanup: …" (label `radar-cleanup` unchanged) |

- The `scripts/*.py` entry points still work as before.
- `bin/lazyradar` is an alias for this version only: it names the new command on stderr, then runs
  it with the same arguments and exit code. It is removed in 0.2.0.
- The weekly workflow runs on schedule only when the repository variable `LAZYEL_RADAR_SYNC` is
  `on`. Set it in the repository that should publish; manual runs (`workflow_dispatch`) need no
  variable.

### Added

- `lazyel-radar check` / `report`: completion gate. `check` runs the data-rule check and the
  README-matches-data check and writes a receipt under `.lazyel-radar/receipts/`; `report` prints
  확인됨 (0), 실패 (1) or 판정불가 (3) from the latest receipt only. The weekly workflow commits
  only after `report` says 확인됨.
- `lazyel-radar doctor`: offline install and add-on contract check (manifests, pinned contract
  copies, always-on 0 B, skill description size, no hooks).
- `lazyel.addon.json` and `lazyel/routing.json`: the core finds the add-on in a sibling folder;
  the routing fragment asks for roles and tiers, never a model name.
- `/radar` skill.
- `generate_global_readme.py --check`, and `--data`/`--candidates`/`--readme` paths;
  `validate_data.py --data`.
- Tests over recorded GitHub API responses (`tests/fixtures/github/`); tests block the network.

### Changed

- The README's Last Synced badge comes from the newest `last_synced_at` in the data, not the clock,
  so regenerating the README alone no longer looks like a sync.
- The workflow badge, maintainer line and API User-Agent follow `plugin.json`; no repository URL is
  printed until `plugin.json` names one.

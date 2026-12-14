"""Lazyel Radar의 이름, 버전, 저장소 주소. plugin.json 한 곳에서만 읽는다."""

import json
import os

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
NAME = "lazyel-radar"


def plugin() -> dict:
    with open(os.path.join(ROOT, "plugin.json"), "r", encoding="utf-8") as f:
        return json.load(f)


def user_agent() -> str:
    """GitHub API 요청의 User-Agent. 저장소 주소는 plugin.json에 적혀 있을 때만 붙인다."""
    meta = plugin()
    repository = meta.get("repository")
    return f"{NAME}/{meta['version']}" + (f" (+{repository})" if repository else "")


def last_synced(items) -> "str | None":
    """자료가 마지막으로 갱신된 시각(분 단위, UTC). 갱신된 적이 없으면 None."""
    stamps = [it["last_synced_at"] for it in items if it.get("last_synced_at")]
    return max(stamps)[:16] + " UTC" if stamps else None

from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def empty_state() -> dict[str, Any]:
    return {
        "version": 1,
        "updated_at": None,
        "fingerprint": None,
        "discovery_complete": False,
        "sitemap_movie_ids": [],
        "sitemap_episode_ids": [],
        "sitemap_clip_ids": [],
        "pending_resolve_ids": [],
        "resolved_ids": {},
        "titles": {},
        "pending_index_ids": [],
        "unavailable_ids": [],
        "first_seen": {},
        "recent": [],
    }


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return empty_state()
    state = empty_state()
    if isinstance(data, dict):
        state.update(data)
    for key in (
        "sitemap_movie_ids",
        "sitemap_episode_ids",
        "sitemap_clip_ids",
        "pending_resolve_ids",
        "pending_index_ids",
        "unavailable_ids",
        "recent",
    ):
        if not isinstance(state.get(key), list):
            state[key] = []
    for key in ("resolved_ids", "titles", "first_seen"):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    return state


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


def title_fingerprint_row(title: dict[str, Any]) -> dict[str, Any]:
    art = title.get("artwork") or {}
    return {
        "id": title.get("id"),
        "type": title.get("type"),
        "title_ar": title.get("title_ar"),
        "title_en": title.get("title_en"),
        "year": title.get("year"),
        "available": title.get("available"),
        "poster": art.get("poster") or title.get("poster"),
        "logo": art.get("logo") or title.get("logo"),
        "backdrop": art.get("backdrop") or title.get("backdrop"),
        "season_count": title.get("season_count"),
        "episode_count": title.get("episode_count"),
        "tmdb_id": title.get("tmdb_id"),
        "modified_date": title.get("modified_date"),
    }


def content_fingerprint(titles: list[dict[str, Any]]) -> str:
    rows = [title_fingerprint_row(item) for item in titles]
    rows.sort(key=lambda row: int(row.get("id") or 0))
    blob = json.dumps(rows, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def diff_sitemap_ids(previous: list[int], current: list[int]) -> dict[str, list[int]]:
    prev = set(int(x) for x in previous)
    cur = set(int(x) for x in current)
    return {
        "added": sorted(cur - prev),
        "removed": sorted(prev - cur),
        "unchanged": sorted(cur & prev),
    }


def mark_first_seen(state: dict[str, Any], title_id: int, when: str | None = None) -> str:
    key = str(title_id)
    if key not in state["first_seen"]:
        state["first_seen"][key] = when or utc_now()
    return state["first_seen"][key]


def push_recent(state: dict[str, Any], event: dict[str, Any], limit: int = 250) -> None:
    recent = list(state.get("recent") or [])
    recent.insert(0, event)
    state["recent"] = recent[:limit]


def apply_sitemap_diff(
    state: dict[str, Any],
    *,
    movie_ids: list[int],
    episode_ids: list[int],
    clip_ids: list[int],
) -> dict[str, Any]:
    movie_diff = diff_sitemap_ids(state.get("sitemap_movie_ids") or [], movie_ids)
    episode_diff = diff_sitemap_ids(state.get("sitemap_episode_ids") or [], episode_ids)
    clip_diff = diff_sitemap_ids(state.get("sitemap_clip_ids") or [], clip_ids)
    previous_all = set(state.get("sitemap_movie_ids") or []) | set(
        state.get("sitemap_episode_ids") or []
    ) | set(state.get("sitemap_clip_ids") or [])
    current_all = set(movie_ids) | set(episode_ids) | set(clip_ids)
    added = sorted(current_all - previous_all)
    removed = sorted(previous_all - current_all)

    pending = [int(x) for x in state.get("pending_resolve_ids") or []]
    resolved = {str(k) for k in (state.get("resolved_ids") or {})}
    for pid in added:
        if str(pid) not in resolved and pid not in pending:
            pending.append(pid)
    if not previous_all:
        pending = sorted(current_all)
        state["discovery_complete"] = False

    pending = [pid for pid in pending if pid in current_all]
    state["pending_resolve_ids"] = pending
    state["sitemap_movie_ids"] = sorted(set(int(x) for x in movie_ids))
    state["sitemap_episode_ids"] = sorted(set(int(x) for x in episode_ids))
    state["sitemap_clip_ids"] = sorted(set(int(x) for x in clip_ids))
    if pending:
        state["discovery_complete"] = False
    return {
        "added": added,
        "removed": removed,
        "movies": movie_diff,
        "episodes": episode_diff,
        "clips": clip_diff,
    }


def snapshot_state(state: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(state)

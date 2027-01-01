from __future__ import annotations

import hashlib
import json
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from shahid_index.config import GAP_RETRY_DAYS, UNAVAILABLE_RETRY_DAYS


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
        "unavailable_reasons": {},
        "first_seen": {},
        "recent": [],
        "sitemap_lastmod": {},
        "gap_attempts": {},
        "unavailable_attempts": {},
    }


class StateError(ValueError):
    """Raised when an existing crawl state file cannot be parsed."""


def load_state(path: Path) -> dict[str, Any]:
    if not path.exists():
        return empty_state()
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise StateError(f"Unable to read crawl state {path}: {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise StateError(f"Corrupt crawl state {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise StateError(f"Corrupt crawl state {path}: expected a JSON object")
    state = empty_state()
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
    for key in (
        "resolved_ids",
        "titles",
        "first_seen",
        "unavailable_reasons",
        "sitemap_lastmod",
        "gap_attempts",
        "unavailable_attempts",
    ):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    return state


def resolved_title_id(info: Any) -> int | None:
    if isinstance(info, dict):
        title_id = info.get("title_id")
        return int(title_id) if title_id else None
    if isinstance(info, int):
        return info or None
    return None


def compact_resolved_ids(resolved: dict[str, Any] | None) -> dict[str, int]:
    compact: dict[str, int] = {}
    for key, info in (resolved or {}).items():
        title_id = resolved_title_id(info)
        compact[str(key)] = int(title_id) if title_id else 0
    return compact


def compact_state(state: dict[str, Any]) -> dict[str, Any]:
    compacted = dict(state)
    compacted["resolved_ids"] = compact_resolved_ids(state.get("resolved_ids"))
    titles = {}
    for key, meta in (state.get("titles") or {}).items():
        if not isinstance(meta, dict):
            continue
        titles[str(key)] = {
            "id": meta.get("id"),
            "type": meta.get("type"),
            "title": meta.get("title"),
            "source_ids": [int(x) for x in meta.get("source_ids") or []],
            "indexed": bool(meta.get("indexed")),
            "modified_date": meta.get("modified_date"),
        }
    compacted["titles"] = titles
    compacted["recent"] = list(state.get("recent") or [])[:250]
    compacted["sitemap_lastmod"] = {
        str(k): str(v) for k, v in (state.get("sitemap_lastmod") or {}).items() if v
    }
    compacted["unavailable_reasons"] = {
        str(k): str(v) for k, v in (state.get("unavailable_reasons") or {}).items() if v
    }
    compacted["unavailable_ids"] = sorted({int(x) for x in state.get("unavailable_ids") or []})
    compacted["gap_attempts"] = {
        str(k): str(v) for k, v in (state.get("gap_attempts") or {}).items() if v
    }
    compacted["unavailable_attempts"] = {
        str(k): str(v) for k, v in (state.get("unavailable_attempts") or {}).items() if v
    }
    return compacted


def save_state(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = compact_state(state)
    path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    state["resolved_ids"] = payload["resolved_ids"]


def episode_fingerprint_hash(title: dict[str, Any]) -> str:
    rows: list[dict[str, Any]] = []
    for season in title.get("seasons") or []:
        if not isinstance(season, dict):
            continue
        season_id = season.get("id")
        season_number = season.get("season_number")
        for episode in season.get("episodes") or []:
            if not isinstance(episode, dict):
                continue
            rows.append(
                {
                    "id": episode.get("id"),
                    "season_id": episode.get("season_id") or season_id,
                    "season_number": episode.get("season_number") or season_number,
                    "number": episode.get("number"),
                    "title_ar": episode.get("title_ar"),
                    "title_en": episode.get("title_en"),
                    "thumbnail": episode.get("thumbnail"),
                    "available": episode.get("available"),
                }
            )
    rows.sort(
        key=lambda row: (
            int(row.get("season_id") or 0),
            int(row.get("id") or 0),
            str(row.get("number") or ""),
        )
    )
    blob = json.dumps(rows, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def title_fingerprint_row(title: dict[str, Any]) -> dict[str, Any]:
    art = title.get("artwork") or {}
    genres = []
    for genre in title.get("genres") or []:
        if isinstance(genre, dict):
            genres.append(
                {
                    "id": genre.get("id"),
                    "title_ar": genre.get("title_ar"),
                    "title_en": genre.get("title_en"),
                }
            )
        else:
            genres.append(genre)
    people = []
    for person in title.get("people") or []:
        if isinstance(person, dict):
            people.append(
                {
                    "id": person.get("id"),
                    "name_ar": person.get("name_ar"),
                    "name_en": person.get("name_en"),
                    "role": person.get("role"),
                }
            )
    return {
        "id": title.get("id"),
        "type": title.get("type"),
        "title_ar": title.get("title_ar"),
        "title_en": title.get("title_en"),
        "description_ar": title.get("description_ar"),
        "description_en": title.get("description_en"),
        "year": title.get("year"),
        "dialect_ar": title.get("dialect_ar"),
        "dialect_en": title.get("dialect_en"),
        "genres": genres,
        "people": people,
        "available": title.get("available"),
        "poster": art.get("poster") or title.get("poster"),
        "logo": art.get("logo") or title.get("logo"),
        "backdrop": art.get("backdrop") or title.get("backdrop"),
        "season_count": title.get("season_count"),
        "episode_count": title.get("episode_count"),
        "episode_hash": episode_fingerprint_hash(title),
        "tmdb_id": title.get("tmdb_id"),
        "tmdb_matched": (title.get("tmdb") or {}).get("matched"),
        "missing_arabic_title": (title.get("tmdb") or {}).get("missing_arabic_title"),
        "missing_arabic_poster": (title.get("tmdb") or {}).get("missing_arabic_poster"),
        "missing_arabic_overview": (title.get("tmdb") or {}).get("missing_arabic_overview"),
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


def unavailable_retry_due(
    state: dict[str, Any],
    product_id: int,
    *,
    now: str | None = None,
    days: int = UNAVAILABLE_RETRY_DAYS,
) -> bool:
    last = (state.get("unavailable_attempts") or {}).get(str(product_id))
    previous = parse_utc(last if isinstance(last, str) else None)
    if previous is None:
        return True
    current = parse_utc(now) or datetime.now(timezone.utc)
    return current - previous >= timedelta(days=days)


def mark_product_unavailable(
    state: dict[str, Any], product_id: int, when: str | None = None
) -> None:
    attempts = state.setdefault("unavailable_attempts", {})
    attempts[str(int(product_id))] = when or utc_now()
    resolved = state.setdefault("resolved_ids", {})
    resolved[str(int(product_id))] = 0


def clear_product_unavailable(state: dict[str, Any], product_id: int) -> None:
    attempts = state.get("unavailable_attempts")
    if isinstance(attempts, dict):
        attempts.pop(str(int(product_id)), None)


def retry_unresolved_ids(
    state: dict[str, Any],
    current_ids: set[int] | None = None,
    *,
    now: str | None = None,
    retry_days: int = UNAVAILABLE_RETRY_DAYS,
) -> list[int]:
    """Re-queue sitemap ids that previously resolved to 0, honoring unavailability cooldown."""
    pending = [int(x) for x in state.get("pending_resolve_ids") or []]
    pending_set = set(pending)
    retried: list[int] = []
    stamp = now or utc_now()
    for key, info in (state.get("resolved_ids") or {}).items():
        if resolved_title_id(info):
            continue
        try:
            pid = int(key)
        except (TypeError, ValueError):
            continue
        if current_ids is not None and pid not in current_ids:
            continue
        if not unavailable_retry_due(state, pid, now=stamp, days=retry_days):
            continue
        if pid not in pending_set:
            pending.append(pid)
            pending_set.add(pid)
            retried.append(pid)
    state["pending_resolve_ids"] = pending
    if retried:
        state["discovery_complete"] = False
    return retried


def apply_sitemap_diff(
    state: dict[str, Any],
    *,
    movie_ids: list[int],
    episode_ids: list[int],
    clip_ids: list[int],
    lastmods: dict[int, str] | None = None,
    retry_unresolved: bool = False,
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
    retried = retry_unresolved_ids(state, current_all) if retry_unresolved else []
    pending = [int(x) for x in state.get("pending_resolve_ids") or []]
    kept_pending: list[int] = []
    for pid in pending:
        if unavailable_retry_due(state, pid):
            kept_pending.append(pid)
        else:
            mark_product_unavailable(
                state,
                pid,
                (state.get("unavailable_attempts") or {}).get(str(pid)),
            )
    state["pending_resolve_ids"] = kept_pending
    pending = [int(x) for x in state.get("pending_resolve_ids") or []]
    if pending:
        state["discovery_complete"] = False
    lastmod_changed = changed_lastmod_ids(state, lastmods or {})
    if lastmods:
        state["sitemap_lastmod"] = {str(int(k)): str(v) for k, v in lastmods.items() if v}
    refresh_ids = queue_titles_for_sitemap_changes(
        state,
        added=added,
        removed=removed,
        changed=lastmod_changed,
    )
    return {
        "added": added,
        "removed": removed,
        "refresh_ids": refresh_ids,
        "retried_unresolved": retried,
        "lastmod_changed": lastmod_changed,
        "movies": movie_diff,
        "episodes": episode_diff,
        "clips": clip_diff,
    }


def changed_lastmod_ids(state: dict[str, Any], lastmods: dict[int, str]) -> list[int]:
    previous = state.get("sitemap_lastmod") or {}
    if not previous or not lastmods:
        return []
    changed: list[int] = []
    for pid, lastmod in lastmods.items():
        old = previous.get(str(int(pid)))
        if old and lastmod and old != lastmod:
            changed.append(int(pid))
    return sorted(changed)


def parse_utc(value: str | None) -> datetime | None:
    if not value:
        return None
    text = str(value).strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def gap_retry_due(
    state: dict[str, Any],
    title_id: int,
    *,
    now: str | None = None,
    days: int = GAP_RETRY_DAYS,
) -> bool:
    last = (state.get("gap_attempts") or {}).get(str(title_id))
    previous = parse_utc(last if isinstance(last, str) else None)
    if previous is None:
        return True
    current = parse_utc(now) or datetime.now(timezone.utc)
    return current - previous >= timedelta(days=days)


def mark_gap_attempt(state: dict[str, Any], title_id: int, when: str | None = None) -> None:
    attempts = state.setdefault("gap_attempts", {})
    attempts[str(title_id)] = when or utc_now()


def clear_gap_attempt(state: dict[str, Any], title_id: int) -> None:
    attempts = state.get("gap_attempts")
    if isinstance(attempts, dict):
        attempts.pop(str(title_id), None)


def queue_title_refresh(state: dict[str, Any], title_id: int) -> None:
    pending_index = [int(x) for x in state.get("pending_index_ids") or []]
    if title_id not in pending_index:
        pending_index.append(int(title_id))
        state["pending_index_ids"] = pending_index
    meta = (state.get("titles") or {}).get(str(title_id))
    if isinstance(meta, dict):
        meta["indexed"] = False


def queue_titles_for_sitemap_changes(
    state: dict[str, Any],
    *,
    added: list[int],
    removed: list[int],
    changed: list[int] | None = None,
) -> list[int]:
    """Re-queue already indexed titles when seasons/episodes/clips change."""
    resolved = state.get("resolved_ids") or {}
    titles_meta = state.get("titles") or {}
    current_sources = set(int(x) for x in state.get("sitemap_movie_ids") or [])
    current_sources |= set(int(x) for x in state.get("sitemap_episode_ids") or [])
    current_sources |= set(int(x) for x in state.get("sitemap_clip_ids") or [])
    refresh: set[int] = set()

    for pid in list(added) + list(changed or []):
        title_id = resolved_title_id(resolved.get(str(pid)))
        if not title_id:
            if str(pid) in titles_meta:
                title_id = int(pid)
            else:
                continue
        meta = titles_meta.get(str(title_id)) or {}
        if meta.get("indexed") or str(title_id) in titles_meta:
            refresh.add(int(title_id))

    for pid in removed:
        title_id = resolved_title_id(resolved.get(str(pid)))
        if not title_id and str(pid) in titles_meta:
            title_id = int(pid)
        if not title_id:
            continue
        meta = titles_meta.get(str(title_id)) or {}
        source_ids = [int(x) for x in meta.get("source_ids") or []]
        still_present = any(sid in current_sources for sid in source_ids) or title_id in current_sources
        if still_present:
            refresh.add(int(title_id))

    for title_id in sorted(refresh):
        queue_title_refresh(state, title_id)
    return sorted(refresh)


def snapshot_state(state: dict[str, Any]) -> dict[str, Any]:
    return deepcopy(state)

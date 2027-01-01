from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from shahid_index.api import ShahidAPI
from shahid_index.config import (
    BATCH_SIZE,
    CHECKPOINT_EVERY,
    DEFAULT_BACKFILL_TITLES,
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_DAILY_TITLES,
    DEFAULT_READ_TIMEOUT,
    GAP_RETRY_DAYS,
    MAX_RESOLVE_ATTEMPTS,
    SITEMAP_INDEX_URL,
    SMOKE_MOVIE_ID,
    Settings,
)
from shahid_index.http_client import HttpClient, HttpError
from shahid_index.metadata import fetch_movie, fetch_show
from shahid_index.sitemap import (
    SitemapEntry,
    arabic_child_sitemaps,
    parse_sitemap_index,
    parse_urlset,
    sitemap_kind,
)
from shahid_index.state import (
    StateError,
    apply_sitemap_diff,
    clear_gap_attempt,
    clear_product_unavailable,
    content_fingerprint,
    gap_retry_due,
    load_state,
    mark_first_seen,
    mark_gap_attempt,
    mark_product_unavailable,
    push_recent,
    queue_title_refresh,
    resolved_title_id,
    save_state,
    utc_now,
)
from shahid_index.store import export_outputs, write_json
from shahid_index.tmdb import (
    TmdbClient,
    match_title,
    recheck_arabic_poster,
    tmdb_needs_poster_recheck,
    tmdb_needs_refresh,
)


class PipelineError(RuntimeError):
    pass


def _chunks(items: list[int], size: int) -> list[list[int]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def load_existing_titles(data_dir: Path) -> dict[int, dict[str, Any]]:
    titles: dict[int, dict[str, Any]] = {}
    titles_dir = data_dir / "titles"
    if titles_dir.exists():
        for path in titles_dir.glob("*.json"):
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if isinstance(payload, dict) and payload.get("id") is not None:
                titles[int(payload["id"])] = payload
    catalog_path = data_dir / "catalog.json"
    if not titles and catalog_path.exists():
        try:
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            catalog = {}
        for item in catalog.get("titles") or []:
            if item.get("id") is not None:
                titles[int(item["id"])] = item
    return titles


def stored_episode_rows(title: dict[str, Any]) -> int:
    return sum(len(season.get("episodes") or []) for season in title.get("seasons") or [])


def title_has_gap(title: dict[str, Any]) -> bool:
    art = title.get("artwork") or {}
    if not (art.get("poster") or title.get("poster")):
        return True
    if not (art.get("logo") or title.get("logo")):
        return True
    if not str(title.get("title_ar") or "").strip():
        return True
    if title.get("type") == "MOVIE":
        return False
    declared = int(title.get("episode_count") or 0)
    return declared > stored_episode_rows(title)


def preserve_previous_episodes(previous: dict[str, Any] | None, record: dict[str, Any]) -> dict[str, Any]:
    """Keep stored episodes when a playlist fetch fails instead of wiping history."""
    if not previous or record.get("type") == "MOVIE":
        return record
    previous_seasons = {
        int(season["id"]): season
        for season in previous.get("seasons") or []
        if season.get("id") is not None
    }
    restored_total = 0
    for season in record.get("seasons") or []:
        fetched = bool(season.get("episodes_fetched", True))
        season_id = int(season["id"]) if season.get("id") is not None else None
        previous_season = previous_seasons.get(season_id) if season_id is not None else None
        current_rows = list(season.get("episodes") or [])
        previous_rows = list((previous_season or {}).get("episodes") or [])
        if not fetched and previous_rows and not current_rows:
            season["episodes"] = previous_rows
            season["episode_count"] = int(
                (previous_season or {}).get("episode_count")
                or len([ep for ep in previous_rows if ep.get("available", True)])
                or season.get("episode_count")
                or 0
            )
            if previous_season and previous_season.get("playlist_id") and not season.get("playlist_id"):
                season["playlist_id"] = previous_season.get("playlist_id")
        elif not fetched:
            season["episode_count"] = max(
                int(season.get("episode_count") or 0),
                int((previous_season or {}).get("episode_count") or 0),
            )
        restored_total += int(season.get("episode_count") or 0)
    if restored_total:
        record["episode_count"] = restored_total
    elif previous.get("episode_count") and not stored_episode_rows(record):
        record["episode_count"] = previous.get("episode_count")
    return record


def strip_internal_season_fields(record: dict[str, Any]) -> dict[str, Any]:
    for season in record.get("seasons") or []:
        season.pop("episodes_fetched", None)
    return record


def preserve_previous_tmdb(previous: dict[str, Any] | None, record: dict[str, Any]) -> dict[str, Any]:
    """Keep stored TMDB match fields when this run has no TMDB client."""
    if not previous:
        return record
    if previous.get("tmdb") and not record.get("tmdb"):
        record["tmdb"] = previous.get("tmdb")
    if previous.get("tmdb_id") is not None and record.get("tmdb_id") is None:
        record["tmdb_id"] = previous.get("tmdb_id")
    if previous.get("tmdb_confidence") is not None and record.get("tmdb_confidence") is None:
        record["tmdb_confidence"] = previous.get("tmdb_confidence")
    return record


def queue_catalog_gaps(
    state: dict[str, Any],
    existing: dict[int, dict[str, Any]],
    *,
    now: str | None = None,
    retry_days: int = GAP_RETRY_DAYS,
) -> list[int]:
    queued: list[int] = []
    stamp = now or utc_now()
    for title_id, title in existing.items():
        tid = int(title_id)
        if not title_has_gap(title):
            clear_gap_attempt(state, tid)
            continue
        if not gap_retry_due(state, tid, now=stamp, days=retry_days):
            continue
        queue_title_refresh(state, tid)
        mark_gap_attempt(state, tid, stamp)
        queued.append(tid)
    return queued


def sync_unavailable_ids(state: dict[str, Any], titles: list[dict[str, Any]]) -> None:
    unavailable = []
    reasons = dict(state.get("unavailable_reasons") or {})
    for title in titles:
        title_id = title.get("id")
        if title_id is None:
            continue
        if title.get("available", True):
            reasons.pop(str(title_id), None)
            continue
        unavailable.append(int(title_id))
        reasons.setdefault(str(title_id), "api")
    state["unavailable_ids"] = sorted(set(unavailable))
    state["unavailable_reasons"] = reasons


class Indexer:
    def __init__(self, settings: Settings, client: HttpClient | None = None):
        self.settings = settings
        self.client = client or HttpClient(
            pause=settings.pause,
            connect_timeout=DEFAULT_CONNECT_TIMEOUT,
            read_timeout=DEFAULT_READ_TIMEOUT,
        )
        self.api = ShahidAPI(self.client, country=settings.country)
        self.tmdb = (
            TmdbClient(
                HttpClient(
                    pause=max(settings.pause, 0.15),
                    connect_timeout=DEFAULT_CONNECT_TIMEOUT,
                    read_timeout=DEFAULT_READ_TIMEOUT,
                ),
                settings.tmdb_api_key,
            )
            if settings.tmdb_enabled and settings.tmdb_api_key
            else None
        )
        self.sitemap_titles: dict[int, str] = {}
        self.sitemap_entries: dict[int, SitemapEntry] = {}
        self._run_started = time.monotonic()
        minutes = float(getattr(settings, "time_budget_minutes", 0) or 0)
        self._deadline = None if minutes <= 0 else self._run_started + (minutes * 60.0)
        self.time_budget_hit = False
        self.marked_unavailable_ids: list[int] = []

    def elapsed_seconds(self) -> float:
        return max(0.0, time.monotonic() - self._run_started)

    def budget_exceeded(self) -> bool:
        if self._deadline is None:
            return False
        if time.monotonic() >= self._deadline:
            self.time_budget_hit = True
            return True
        return False

    def smoke(self) -> dict[str, Any]:
        try:
            xml_text = self.client.get_text(SITEMAP_INDEX_URL)
        except HttpError as exc:
            raise PipelineError(
                f"تعذر جلب خريطة الموقع ({exc.status}). قد يكون المشغّل محجوباً جغرافياً."
            ) from exc
        children = parse_sitemap_index(xml_text)
        arabic = arabic_child_sitemaps(children)
        if len(children) < 8 or not arabic:
            raise PipelineError(
                f"خريطة الموقع غير مكتملة: {len(children)} فرعاً، منها {len(arabic)} عربياً للفهرسة."
            )
        movie = self.api.product_id(SMOKE_MOVIE_ID, language="AR")
        if not movie or not movie.get("id"):
            raise PipelineError(
                "فشل طلب product/id مع country=SA. غالباً حجب جغرافي أو تغيّر في الواجهة."
            )
        stats_path = self.settings.data_dir / "stats.json"
        previous_total = None
        if stats_path.exists():
            try:
                previous_total = json.loads(stats_path.read_text(encoding="utf-8")).get("total_titles")
            except (OSError, json.JSONDecodeError):
                previous_total = None
        return {
            "ok": True,
            "sitemap_children": len(children),
            "arabic_sitemaps": len(arabic),
            "smoke_movie_id": movie.get("id"),
            "smoke_movie_title": movie.get("title"),
            "previous_total": previous_total,
        }

    def fetch_sitemaps(self) -> dict[str, Any]:
        xml_text = self.client.get_text(SITEMAP_INDEX_URL)
        children = arabic_child_sitemaps(parse_sitemap_index(xml_text))
        movie_ids: list[int] = []
        episode_ids: list[int] = []
        clip_ids: list[int] = []
        for url in children:
            if self.budget_exceeded():
                print("توقف جلب خرائط الموقع بسبب ميزانية الوقت.", flush=True)
                break
            kind = sitemap_kind(url)
            xml_child = self.client.get_text(url)
            entries = parse_urlset(xml_child, kind=kind)
            for entry in entries:
                self.sitemap_entries[entry.product_id] = entry
                if entry.title:
                    self.sitemap_titles[entry.product_id] = entry.title
                if kind == "movie":
                    movie_ids.append(entry.product_id)
                elif kind == "clip":
                    clip_ids.append(entry.product_id)
                else:
                    episode_ids.append(entry.product_id)
        lastmods = {
            int(pid): entry.lastmod
            for pid, entry in self.sitemap_entries.items()
            if entry.lastmod
        }
        complete = not self.time_budget_hit
        return {
            "movie_ids": sorted(set(movie_ids)),
            "episode_ids": sorted(set(episode_ids)),
            "clip_ids": sorted(set(clip_ids)),
            "lastmods": lastmods,
            "complete": complete,
        }

    def _apply_resolved_batch(
        self,
        state: dict[str, Any],
        batch: list[int],
        found: dict[int, dict[str, Any]],
    ) -> None:
        titles_meta = state.setdefault("titles", {})
        resolved_ids = state.setdefault("resolved_ids", {})
        for pid in batch:
            product = found.get(pid)
            if not product:
                resolved_ids[str(pid)] = 0
                continue
            parent = self.api.parent_for_product(product, language="AR") if product else None
            resolved_ids[str(pid)] = 0 if not parent else int(parent["id"])
            if parent:
                clear_product_unavailable(state, pid)
            if not parent:
                continue
            key = str(parent["id"])
            current = titles_meta.get(key) or {
                "id": parent["id"],
                "type": parent["type"],
                "title": parent.get("title"),
                "source_ids": [],
                "indexed": False,
            }
            source_ids = set(int(x) for x in current.get("source_ids") or [])
            is_new_source = pid not in source_ids
            source_ids.add(pid)
            current["source_ids"] = sorted(source_ids)
            current["type"] = parent["type"]
            if parent.get("title"):
                current["title"] = parent.get("title")
            titles_meta[key] = current
            pending_index = [int(x) for x in state.get("pending_index_ids") or []]
            needs_index = (not current.get("indexed")) or is_new_source
            if needs_index and parent["id"] not in pending_index:
                pending_index.append(parent["id"])
                state["pending_index_ids"] = pending_index
            if is_new_source and current.get("indexed"):
                queue_title_refresh(state, int(parent["id"]))

    def _resolve_batch(self, batch: list[int]) -> tuple[dict[int, dict[str, Any]], list[int]]:
        resolver = getattr(self.api, "resolve_ids_with_status", None)
        if callable(resolver):
            return resolver(batch, language="AR")
        return self.api.resolve_ids(batch, language="AR"), []

    def _mark_unavailable_products(self, state: dict[str, Any], product_ids: list[int]) -> None:
        now = utc_now()
        resolved_ids = state.setdefault("resolved_ids", {})
        for pid in product_ids:
            mark_product_unavailable(state, pid, now)
            resolved_ids[str(pid)] = 0
            if pid not in self.marked_unavailable_ids:
                self.marked_unavailable_ids.append(pid)

    def resolve_pending(self, state: dict[str, Any], budget: int | None) -> int:
        pending = [int(x) for x in state.get("pending_resolve_ids") or []]
        resolved_count = 0
        titles_meta = state.setdefault("titles", {})
        discovered_before = set(int(k) for k in titles_meta)
        max_new_titles = None if budget is None else max(budget * 3, budget)
        workers = max(1, int(self.settings.workers or 1))
        batches_since_checkpoint = 0
        attempts: dict[int, int] = {}
        deferred: list[int] = []
        while pending:
            if self.budget_exceeded():
                print("توقف حل المعرّفات بسبب ميزانية الوقت.", flush=True)
                break
            if max_new_titles is not None and (len(titles_meta) - len(discovered_before)) >= max_new_titles:
                break
            wave_size = BATCH_SIZE * workers
            wave = pending[:wave_size]
            pending = pending[wave_size:]
            batches = _chunks(wave, BATCH_SIZE)
            results: list[tuple[list[int], dict[int, dict[str, Any]], list[int]]] = []
            failed_ids: list[int] = []
            permanent_fail_ids: list[int] = []
            if workers == 1 or len(batches) == 1:
                for batch in batches:
                    try:
                        found, unavailable = self._resolve_batch(batch)
                        results.append((batch, found, unavailable))
                    except HttpError as exc:
                        print(f"تعذر حل دفعة المعرّفات {batch[:3]}…: {exc}", flush=True)
                        if exc.permanent_client_error:
                            permanent_fail_ids.extend(batch)
                        else:
                            failed_ids.extend(batch)
                    except Exception as exc:  # noqa: BLE001
                        print(f"تعذر حل دفعة المعرّفات {batch[:3]}…: {exc}", flush=True)
                        failed_ids.extend(batch)
            else:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    future_map = {
                        pool.submit(self._resolve_batch, batch): batch for batch in batches
                    }
                    for future in as_completed(future_map):
                        batch = future_map[future]
                        try:
                            found, unavailable = future.result()
                            results.append((batch, found, unavailable))
                        except HttpError as exc:
                            print(f"تعذر حل دفعة المعرّفات {batch[:3]}…: {exc}", flush=True)
                            if exc.permanent_client_error:
                                permanent_fail_ids.extend(batch)
                            else:
                                failed_ids.extend(batch)
                        except Exception as exc:  # noqa: BLE001
                            print(f"تعذر حل دفعة المعرّفات {batch[:3]}…: {exc}", flush=True)
                            failed_ids.extend(batch)
            for batch, found, unavailable in results:
                self._apply_resolved_batch(state, batch, found)
                if unavailable:
                    self._mark_unavailable_products(state, unavailable)
                resolved_count += len(batch)
                batches_since_checkpoint += 1
            if permanent_fail_ids:
                # 4xx other than 429 is not retried in this run.
                deferred.extend(permanent_fail_ids)
            if failed_ids:
                retry_now: list[int] = []
                for pid in failed_ids:
                    attempts[pid] = attempts.get(pid, 0) + 1
                    if attempts[pid] < MAX_RESOLVE_ATTEMPTS:
                        retry_now.append(pid)
                    else:
                        deferred.append(pid)
                pending = retry_now + pending
            state["pending_resolve_ids"] = pending + deferred
            if batches_since_checkpoint >= CHECKPOINT_EVERY:
                save_state(self.settings.data_dir / "state.json", state)
                print(
                    f"حلّ المعرّفات: {resolved_count}، المتبقي {len(pending) + len(deferred)}، العناوين المكتشفة {len(titles_meta)}",
                    flush=True,
                )
                batches_since_checkpoint = 0
        pending = list(dict.fromkeys(pending + deferred))
        if not pending:
            state["discovery_complete"] = True
        else:
            state["pending_resolve_ids"] = pending
            state["discovery_complete"] = False
        save_state(self.settings.data_dir / "state.json", state)
        return resolved_count

    def _index_one(self, title_id: int, meta: dict[str, Any]) -> dict[str, Any] | None:
        media_type = meta.get("type") or "SERIES"
        if media_type == "MOVIE":
            record = fetch_movie(self.api, title_id)
        else:
            record = fetch_show(
                self.api,
                title_id,
                media_type=media_type,
                with_episodes=self.settings.with_episodes,
                sitemap_titles=self.sitemap_titles,
            )
        if not record:
            return None
        return record

    def _apply_tmdb_match(self, record: dict[str, Any], previous: dict[str, Any] | None = None) -> None:
        if self.tmdb is None:
            return
        cached = previous or record
        if cached.get("tmdb") and not tmdb_needs_refresh(cached):
            record["tmdb"] = cached.get("tmdb")
            if cached.get("tmdb_id") is not None:
                record["tmdb_id"] = cached.get("tmdb_id")
            if cached.get("tmdb_confidence") is not None:
                record["tmdb_confidence"] = cached.get("tmdb_confidence")
            return
        previous_tmdb = cached.get("tmdb") if isinstance(cached.get("tmdb"), dict) else None
        match = match_title(self.tmdb, record, previous=previous_tmdb)
        if match is not None:
            match = dict(match)
            match["checked_at"] = utc_now()
            record["tmdb"] = match
            record["tmdb_confidence"] = match.get("confidence")
            if match.get("tmdb_id"):
                record["tmdb_id"] = match["tmdb_id"]
            else:
                record["tmdb_id"] = None

    def _recheck_arabic_poster(self, record: dict[str, Any]) -> bool:
        if self.tmdb is None:
            return False
        updated = recheck_arabic_poster(self.tmdb, record)
        if updated is None:
            return False
        record["tmdb"] = updated
        return True

    def match_catalog_tmdb(
        self,
        state: dict[str, Any],
        existing: dict[int, dict[str, Any]],
    ) -> int:
        """Match titles that were never checked, or whose cached TMDB result is stale."""
        if self.tmdb is None:
            return 0
        titles_dir = self.settings.data_dir / "titles"
        titles_dir.mkdir(parents=True, exist_ok=True)
        pending = [
            title_id
            for title_id, title in existing.items()
            if title.get("available", True) and tmdb_needs_refresh(title)
        ]
        pending.sort()
        matched_now = 0
        for title_id in pending:
            if self.budget_exceeded():
                print("توقف مطابقة TMDB بسبب ميزانية الوقت.", flush=True)
                break
            record = existing.get(title_id)
            if not record:
                continue
            self._apply_tmdb_match(record)
            existing[title_id] = record
            write_json(titles_dir / f"{title_id}.json", strip_internal_season_fields(record), compact=True)
            matched_now += 1
            if matched_now % CHECKPOINT_EVERY == 0:
                save_state(self.settings.data_dir / "state.json", state)
                print(f"طابقت TMDB الآن {matched_now} عنواناً من أصل {len(pending)}", flush=True)
        if matched_now:
            print(f"اكتملت مطابقة TMDB لـ {matched_now} عنواناً في هذا التشغيل.", flush=True)

        poster_pending = [
            title_id
            for title_id, title in existing.items()
            if title.get("available", True)
            and not tmdb_needs_refresh(title)
            and tmdb_needs_poster_recheck(title)
        ]
        poster_pending.sort()
        poster_now = 0
        for title_id in poster_pending:
            if self.budget_exceeded():
                print("توقف إعادة فحص بوستر TMDB العربي بسبب ميزانية الوقت.", flush=True)
                break
            record = existing.get(title_id)
            if not record:
                continue
            if not self._recheck_arabic_poster(record):
                continue
            existing[title_id] = record
            write_json(titles_dir / f"{title_id}.json", strip_internal_season_fields(record), compact=True)
            poster_now += 1
            matched_now += 1
            if poster_now % CHECKPOINT_EVERY == 0:
                save_state(self.settings.data_dir / "state.json", state)
                print(
                    f"أعدت فحص بوستر TMDB العربي لـ {poster_now} عنواناً من أصل {len(poster_pending)}",
                    flush=True,
                )
        if poster_now:
            print(f"اكتملت إعادة فحص بوستر TMDB العربي لـ {poster_now} عنواناً في هذا التشغيل.", flush=True)
        return matched_now

    def index_pending(
        self,
        state: dict[str, Any],
        existing: dict[int, dict[str, Any]],
        limit: int | None,
    ) -> list[int]:
        pending = [int(x) for x in state.get("pending_index_ids") or []]
        # Prefer a mix of types for small sample runs.
        meta_map = state.get("titles") or {}
        movies = [tid for tid in pending if (meta_map.get(str(tid)) or {}).get("type") == "MOVIE"]
        series = [tid for tid in pending if (meta_map.get(str(tid)) or {}).get("type") == "SERIES"]
        programs = [tid for tid in pending if (meta_map.get(str(tid)) or {}).get("type") == "PROGRAM"]
        mixed: list[int] = []
        while movies or series or programs:
            if movies:
                mixed.append(movies.pop(0))
            if series:
                mixed.append(series.pop(0))
            if programs:
                mixed.append(programs.pop(0))
        indexed_now: list[int] = []
        remaining: list[int] = []
        selected: list[int] = []
        for title_id in mixed:
            if limit is not None and len(selected) >= limit:
                remaining.append(title_id)
                continue
            selected.append(title_id)

        workers = max(1, int(self.settings.workers or 1))

        def _fetch(title_id: int) -> tuple[int, dict[str, Any] | None, Exception | None]:
            meta = meta_map.get(str(title_id)) or {"id": title_id, "type": "SERIES"}
            try:
                return title_id, self._index_one(title_id, meta), None
            except Exception as exc:  # noqa: BLE001
                return title_id, None, exc

        titles_dir = self.settings.data_dir / "titles"
        titles_dir.mkdir(parents=True, exist_ok=True)
        wave_size = max(workers, CHECKPOINT_EVERY)
        stopped_for_budget = False
        for wave_start in range(0, len(selected), wave_size):
            if self.budget_exceeded():
                print("توقف فهرسة العناوين بسبب ميزانية الوقت.", flush=True)
                remaining.extend(selected[wave_start:])
                stopped_for_budget = True
                break
            wave = selected[wave_start : wave_start + wave_size]
            fetched: dict[int, dict[str, Any] | None] = {}
            failed: set[int] = set()
            if workers == 1 or len(wave) <= 1:
                results = [_fetch(title_id) for title_id in wave]
            else:
                results = []
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    future_map = {pool.submit(_fetch, title_id): title_id for title_id in wave}
                    for future in as_completed(future_map):
                        results.append(future.result())
            for tid, record, error in results:
                if error is not None:
                    print(f"تعذر فهرسة {tid}: {error}", flush=True)
                    failed.add(tid)
                else:
                    fetched[tid] = record

            for title_id in wave:
                if title_id in failed:
                    remaining.append(title_id)
                    continue
                meta = meta_map.get(str(title_id)) or {"id": title_id, "type": "SERIES"}
                record = fetched.get(title_id)
                now = utc_now()
                if record is None:
                    previous = existing.get(title_id)
                    if previous:
                        previous["available"] = False
                        previous["removed_at"] = previous.get("removed_at") or now
                        existing[title_id] = previous
                        write_json(titles_dir / f"{title_id}.json", previous, compact=True)
                    unavailable = set(int(x) for x in state.get("unavailable_ids") or [])
                    unavailable.add(title_id)
                    state["unavailable_ids"] = sorted(unavailable)
                    reasons = dict(state.get("unavailable_reasons") or {})
                    reasons[str(title_id)] = "api"
                    state["unavailable_reasons"] = reasons
                    if title_id not in self.marked_unavailable_ids:
                        self.marked_unavailable_ids.append(title_id)
                    meta["indexed"] = True
                    meta_map[str(title_id)] = meta
                    indexed_now.append(title_id)
                    continue
                first_seen = mark_first_seen(state, title_id, now)
                previous = existing.get(title_id)
                record = preserve_previous_episodes(previous, record)
                if self.tmdb is None:
                    record = preserve_previous_tmdb(previous, record)
                else:
                    self._apply_tmdb_match(record, previous)
                record["first_seen"] = first_seen
                record["last_seen"] = now
                record["removed_at"] = None
                if previous is None:
                    push_recent(
                        state,
                        {
                            "id": title_id,
                            "kind": "title",
                            "type": record.get("type"),
                            "title_ar": record.get("title_ar"),
                            "title_en": record.get("title_en"),
                            "detected_at": now,
                            "message_ar": "عنوان جديد أُضيف إلى الفهرس",
                        },
                    )
                    for season in record.get("seasons") or []:
                        for episode in season.get("episodes") or []:
                            if not episode.get("first_seen"):
                                episode["first_seen"] = first_seen
                else:
                    old_seasons = {int(s["id"]) for s in previous.get("seasons") or [] if s.get("id")}
                    new_seasons = {int(s["id"]) for s in record.get("seasons") or [] if s.get("id")}
                    for season_id in sorted(new_seasons - old_seasons):
                        push_recent(
                            state,
                            {
                                "id": title_id,
                                "kind": "season",
                                "season_id": season_id,
                                "title_ar": record.get("title_ar"),
                                "detected_at": now,
                                "message_ar": "موسم جديد",
                            },
                        )
                    old_eps = {
                        int(ep["id"]): ep
                        for season in previous.get("seasons") or []
                        for ep in season.get("episodes") or []
                        if ep.get("id")
                    }
                    for season in record.get("seasons") or []:
                        for episode in season.get("episodes") or []:
                            eid = int(episode["id"])
                            previous_episode = old_eps.get(eid)
                            if previous_episode is None and previous is not None:
                                episode["first_seen"] = now
                                push_recent(
                                    state,
                                    {
                                        "id": title_id,
                                        "kind": "episode",
                                        "episode_id": eid,
                                        "title_ar": record.get("title_ar"),
                                        "episode_title": episode.get("title_ar"),
                                        "detected_at": now,
                                        "message_ar": "حلقة جديدة",
                                    },
                                )
                            elif previous_episode is not None:
                                episode["first_seen"] = (
                                    previous_episode.get("first_seen") or previous.get("first_seen") or now
                                )
                    new_eps = {
                        int(ep["id"])
                        for season in record.get("seasons") or []
                        for ep in season.get("episodes") or []
                        if ep.get("id")
                    }
                    seasons_by_id = {
                        int(season["id"]): season
                        for season in record.get("seasons") or []
                        if season.get("id")
                    }
                    for season in previous.get("seasons") or []:
                        season_id = int(season["id"]) if season.get("id") else None
                        target_season = seasons_by_id.get(season_id) if season_id else None
                        if target_season is None and season_id:
                            target_season = {
                                "id": season_id,
                                "season_number": season.get("season_number"),
                                "title_ar": season.get("title_ar"),
                                "title_en": season.get("title_en"),
                                "episode_count": 0,
                                "playlist_id": season.get("playlist_id"),
                                "episodes": [],
                            }
                            record.setdefault("seasons", []).append(target_season)
                            seasons_by_id[season_id] = target_season
                        if target_season is None:
                            continue
                        kept = list(target_season.get("episodes") or [])
                        for previous_episode in season.get("episodes") or []:
                            eid = previous_episode.get("id")
                            if eid is None or int(eid) in new_eps:
                                continue
                            removed_episode = dict(previous_episode)
                            removed_episode["available"] = False
                            kept.append(removed_episode)
                        target_season["episodes"] = kept
                        available_rows = len([ep for ep in kept if ep.get("available", True)])
                        if target_season.get("episodes_fetched", True) or available_rows:
                            target_season["episode_count"] = available_rows
                        else:
                            target_season["episode_count"] = max(
                                int(target_season.get("episode_count") or 0),
                                int(season.get("episode_count") or 0),
                                available_rows,
                            )
                    record["season_count"] = len(record.get("seasons") or [])
                    record["episode_count"] = sum(
                        int(season.get("episode_count") or 0) for season in record.get("seasons") or []
                    )
                if record.get("available", True) is False:
                    unavailable = set(int(x) for x in state.get("unavailable_ids") or [])
                    unavailable.add(title_id)
                    state["unavailable_ids"] = sorted(unavailable)
                    reasons = dict(state.get("unavailable_reasons") or {})
                    reasons[str(title_id)] = "api"
                    state["unavailable_reasons"] = reasons
                    if title_id not in self.marked_unavailable_ids:
                        self.marked_unavailable_ids.append(title_id)
                    if previous is None or previous.get("available", True):
                        push_recent(
                            state,
                            {
                                "id": title_id,
                                "kind": "unavailable",
                                "title_ar": record.get("title_ar"),
                                "detected_at": now,
                                "message_ar": "العنوان غير متاح في واجهة البيانات",
                            },
                        )
                existing[title_id] = record
                if title_has_gap(record):
                    mark_gap_attempt(state, title_id, now)
                else:
                    clear_gap_attempt(state, title_id)
                meta["indexed"] = True
                meta["modified_date"] = record.get("modified_date")
                meta_map[str(title_id)] = meta
                write_json(titles_dir / f"{title_id}.json", strip_internal_season_fields(record), compact=True)
                indexed_now.append(title_id)

            state["pending_index_ids"] = list(
                dict.fromkeys(
                    remaining
                    + [tid for tid in selected if tid not in indexed_now]
                    + [tid for tid in pending if tid not in mixed]
                )
            )
            state["titles"] = meta_map
            save_state(self.settings.data_dir / "state.json", state)
            print(
                f"فُهرس الآن {len(indexed_now)} عنواناً، الإجمالي المحفوظ {len(existing)}",
                flush=True,
            )
        leftover = remaining + [
            tid for tid in selected if tid not in indexed_now and tid not in remaining
        ] + [tid for tid in pending if tid not in mixed and tid not in indexed_now]
        if stopped_for_budget:
            leftover = list(dict.fromkeys(leftover))
        # Keep failed titles queued; titles marked unavailable are already indexed.
        leftover = list(dict.fromkeys(leftover))
        state["pending_index_ids"] = leftover
        state["titles"] = meta_map
        save_state(self.settings.data_dir / "state.json", state)
        return indexed_now

    def mark_removed_titles(self, state: dict[str, Any], existing: dict[int, dict[str, Any]], removed_ids: list[int]) -> None:
        if not removed_ids:
            return
        resolved = state.get("resolved_ids") or {}
        current_sources = set(int(x) for x in state.get("sitemap_movie_ids") or [])
        current_sources |= set(int(x) for x in state.get("sitemap_episode_ids") or [])
        current_sources |= set(int(x) for x in state.get("sitemap_clip_ids") or [])
        now = utc_now()
        affected: set[int] = set()
        for pid in removed_ids:
            title_id = resolved_title_id(resolved.get(str(pid)))
            if title_id:
                affected.add(int(title_id))
            if pid in existing:
                affected.add(int(pid))
        for title_id in affected:
            meta = (state.get("titles") or {}).get(str(title_id)) or {}
            source_ids = [int(x) for x in meta.get("source_ids") or []]
            still_present = any(sid in current_sources for sid in source_ids) or title_id in current_sources
            record = existing.get(title_id)
            if record and not still_present:
                record["available"] = False
                record["removed_at"] = record.get("removed_at") or now
                existing[title_id] = record
                unavailable = set(int(x) for x in state.get("unavailable_ids") or [])
                unavailable.add(title_id)
                state["unavailable_ids"] = sorted(unavailable)
                reasons = dict(state.get("unavailable_reasons") or {})
                reasons[str(title_id)] = "sitemap"
                state["unavailable_reasons"] = reasons
                push_recent(
                    state,
                    {
                        "id": title_id,
                        "kind": "unavailable",
                        "title_ar": record.get("title_ar"),
                        "detected_at": now,
                        "message_ar": "العنوان لم يعد ظاهراً في خرائط الموقع",
                    },
                )

    def run(self) -> dict[str, Any]:
        mode = self.settings.mode
        if mode == "smoke":
            result = self.smoke()
            result["mode"] = "smoke"
            return result

        self.settings.data_dir.mkdir(parents=True, exist_ok=True)
        try:
            state = load_state(self.settings.data_dir / "state.json")
        except StateError as exc:
            raise PipelineError(str(exc)) from exc
        existing = load_existing_titles(self.settings.data_dir)
        previous_fingerprint = state.get("fingerprint")
        episodes_before = sum(int(title.get("episode_count") or 0) for title in existing.values())
        unavailable_before = set(int(x) for x in state.get("unavailable_ids") or [])

        if mode == "export":
            titles = list(existing.values())
            sync_unavailable_ids(state, titles)
            exported = export_outputs(
                data_dir=self.settings.data_dir,
                docs_data_dir=self.settings.docs_data_dir,
                root=self.settings.root,
                titles=titles,
                state=state,
                tmdb_enabled=bool(self.tmdb),
            )
            episodes_after = sum(int(title.get("episode_count") or 0) for title in titles)
            return {
                "mode": "export",
                "titles": len(titles),
                "indexed_titles": 0,
                "episodes_before": episodes_before,
                "episodes_after": episodes_after,
                "marked_unavailable": 0,
                "elapsed_seconds": round(self.elapsed_seconds(), 1),
                "time_budget_hit": False,
                "changed": exported["fingerprint"] != previous_fingerprint,
                "fingerprint": exported["fingerprint"],
                "stats": exported["stats"],
            }

        smoke = self.smoke()
        sitemap_ids = self.fetch_sitemaps()
        diff: dict[str, Any] = {"added": [], "removed": []}
        resolved = 0
        indexed: list[int] = []
        tmdb_checked = 0
        if sitemap_ids.get("complete", True) and not self.budget_exceeded():
            diff = apply_sitemap_diff(
                state,
                movie_ids=sitemap_ids["movie_ids"],
                episode_ids=sitemap_ids["episode_ids"],
                clip_ids=sitemap_ids["clip_ids"],
                lastmods=sitemap_ids.get("lastmods") or {},
                retry_unresolved=(mode == "daily"),
            )
            if mode == "daily":
                queue_catalog_gaps(state, existing)

            if self.settings.max_titles == 0:
                limit = None
                resolve_budget = None
            elif mode == "daily":
                limit = self.settings.max_titles or DEFAULT_DAILY_TITLES
                # Daily still continues unfinished backfill in bounded chunks.
                resolve_budget = limit
            else:
                limit = self.settings.max_titles or DEFAULT_BACKFILL_TITLES
                resolve_budget = limit

            resolved = self.resolve_pending(state, budget=resolve_budget)
            indexed = self.index_pending(state, existing, limit=limit)
            self.mark_removed_titles(state, existing, diff.get("removed") or [])
            tmdb_checked = self.match_catalog_tmdb(state, existing)
        else:
            save_state(self.settings.data_dir / "state.json", state)

        titles = list(existing.values())
        sync_unavailable_ids(state, titles)
        exported = export_outputs(
            data_dir=self.settings.data_dir,
            docs_data_dir=self.settings.docs_data_dir,
            root=self.settings.root,
            titles=titles,
            state=state,
            tmdb_enabled=bool(self.tmdb),
        )
        save_state(self.settings.data_dir / "state.json", state)
        unavailable_after = set(int(x) for x in state.get("unavailable_ids") or [])
        marked_unavailable = len(
            set(self.marked_unavailable_ids) | (unavailable_after - unavailable_before)
        )
        episodes_after = sum(int(title.get("episode_count") or 0) for title in titles)
        changed = exported["fingerprint"] != previous_fingerprint or bool(indexed) or bool(diff.get("added"))
        return {
            "mode": mode,
            "smoke": smoke,
            "resolved_ids": resolved,
            "indexed_titles": len(indexed),
            "titles": len(titles),
            "pending_resolve": len(state.get("pending_resolve_ids") or []),
            "pending_index": len(state.get("pending_index_ids") or []),
            "discovery_complete": bool(state.get("discovery_complete")),
            "added_sitemap_ids": len(diff.get("added") or []),
            "removed_sitemap_ids": len(diff.get("removed") or []),
            "episodes_before": episodes_before,
            "episodes_after": episodes_after,
            "marked_unavailable": marked_unavailable,
            "elapsed_seconds": round(self.elapsed_seconds(), 1),
            "time_budget_hit": bool(self.time_budget_hit),
            "changed": changed,
            "fingerprint": exported["fingerprint"] or content_fingerprint(titles),
            "stats": exported["stats"],
            "tmdb_enabled": bool(self.tmdb),
            "tmdb_checked": tmdb_checked,
        }

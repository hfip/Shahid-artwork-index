from __future__ import annotations

import gzip
import json
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

from shahid_index.artwork import artwork_complete
from shahid_index.config import SQLITE_RELEASE_URL
from shahid_index.feed import write_feed
from shahid_index.state import compact_state, content_fingerprint, utc_now

SCHEMA = """
CREATE TABLE IF NOT EXISTS titles (
  id INTEGER PRIMARY KEY,
  type TEXT NOT NULL,
  title_ar TEXT,
  title_en TEXT,
  description_ar TEXT,
  description_en TEXT,
  year INTEGER,
  dialect_ar TEXT,
  dialect_en TEXT,
  shahid_original INTEGER,
  explicit_content INTEGER,
  available INTEGER,
  duration INTEGER,
  season_count INTEGER,
  episode_count INTEGER,
  shahid_url TEXT,
  player_url TEXT,
  first_seen TEXT,
  last_seen TEXT,
  removed_at TEXT,
  modified_date TEXT,
  tmdb_id INTEGER,
  tmdb_confidence REAL
);
CREATE TABLE IF NOT EXISTS seasons (
  id INTEGER PRIMARY KEY,
  title_id INTEGER NOT NULL,
  season_number TEXT,
  title_ar TEXT,
  title_en TEXT,
  episode_count INTEGER,
  playlist_id TEXT,
  FOREIGN KEY(title_id) REFERENCES titles(id)
);
CREATE TABLE IF NOT EXISTS episodes (
  id INTEGER PRIMARY KEY,
  title_id INTEGER NOT NULL,
  season_id INTEGER,
  season_number TEXT,
  episode_number INTEGER,
  title_ar TEXT,
  title_en TEXT,
  description_ar TEXT,
  description_en TEXT,
  duration INTEGER,
  thumbnail TEXT,
  available INTEGER,
  url TEXT,
  created_date TEXT,
  release_date TEXT,
  first_seen TEXT,
  FOREIGN KEY(title_id) REFERENCES titles(id)
);
CREATE TABLE IF NOT EXISTS artwork (
  title_id INTEGER NOT NULL,
  kind TEXT NOT NULL,
  url TEXT,
  PRIMARY KEY (title_id, kind)
);
CREATE TABLE IF NOT EXISTS genres (
  title_id INTEGER NOT NULL,
  genre_id INTEGER,
  title_ar TEXT,
  title_en TEXT
);
CREATE TABLE IF NOT EXISTS people (
  title_id INTEGER NOT NULL,
  person_id INTEGER,
  name_ar TEXT,
  name_en TEXT,
  role TEXT
);
CREATE TABLE IF NOT EXISTS tmdb_matches (
  title_id INTEGER PRIMARY KEY,
  tmdb_id INTEGER,
  media_type TEXT,
  confidence REAL,
  matched INTEGER,
  missing_arabic_poster INTEGER,
  missing_arabic_overview INTEGER,
  missing_arabic_title INTEGER,
  tmdb_url TEXT
);
CREATE INDEX IF NOT EXISTS idx_titles_type ON titles(type);
CREATE INDEX IF NOT EXISTS idx_episodes_title ON episodes(title_id);
CREATE INDEX IF NOT EXISTS idx_seasons_title ON seasons(title_id);
CREATE INDEX IF NOT EXISTS idx_genres_title ON genres(title_id);
CREATE INDEX IF NOT EXISTS idx_people_title ON people(title_id);
"""


def write_json(path: Path, payload: Any, *, compact: bool = False) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    if compact:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if path.exists():
        try:
            if path.read_text(encoding="utf-8") == text:
                return False
        except OSError:
            pass
    path.write_text(text, encoding="utf-8")
    return True


def catalog_entry(title: dict[str, Any], recent_ids: set[int] | None = None) -> dict[str, Any]:
    art = title.get("artwork") or {}
    recent_ids = recent_ids or set()
    tmdb = title.get("tmdb") or {}
    genres = [g.get("title_ar") or g.get("title_en") for g in title.get("genres") or [] if g]
    genres_en = [g.get("title_en") or g.get("title_ar") for g in title.get("genres") or [] if g]
    matched = bool(tmdb.get("matched") or title.get("tmdb_id"))
    return {
        "id": title.get("id"),
        "type": title.get("type"),
        "type_ar": {"MOVIE": "فيلم", "SERIES": "مسلسل", "PROGRAM": "برنامج"}.get(
            title.get("type"), title.get("type")
        ),
        "title_ar": title.get("title_ar"),
        "title_en": title.get("title_en"),
        "year": title.get("year"),
        "genres": genres,
        "genres_en": genres_en,
        "dialect": title.get("dialect_ar"),
        "dialect_en": title.get("dialect_en"),
        "shahid_original": bool(title.get("shahid_original")),
        "explicit_content": bool(title.get("explicit_content")),
        "available": bool(title.get("available", True)),
        "poster": art.get("poster"),
        "logo": art.get("logo"),
        "logo_png": art.get("logo_png"),
        "backdrop": art.get("backdrop"),
        "has_poster": bool(art.get("poster")),
        "has_logo": bool(art.get("logo")),
        "has_backdrop": bool(art.get("backdrop")),
        "artwork_complete": artwork_complete(art),
        "season_count": title.get("season_count") or 0,
        "episode_count": title.get("episode_count") or 0,
        "duration": title.get("duration"),
        "shahid_url": title.get("shahid_url"),
        "tmdb_id": tmdb.get("tmdb_id") or title.get("tmdb_id"),
        "tmdb_matched": matched,
        "tmdb_url": tmdb.get("tmdb_url"),
        "missing_arabic_title": tmdb.get("missing_arabic_title") if matched else None,
        "missing_arabic_poster": tmdb.get("missing_arabic_poster") if matched else None,
        "missing_arabic_overview": tmdb.get("missing_arabic_overview") if matched else None,
        "first_seen": title.get("first_seen"),
        "created_date": title.get("created_date"),
        "recent": int(title.get("id") or 0) in recent_ids,
    }


def build_stats(titles: list[dict[str, Any]], *, tmdb_enabled: bool, generated_at: str) -> dict[str, Any]:
    available = [t for t in titles if t.get("available", True)]
    posters = sum(1 for t in titles if (t.get("artwork") or {}).get("poster") or t.get("poster"))
    logos = sum(1 for t in titles if (t.get("artwork") or {}).get("logo") or t.get("logo"))
    backdrops = sum(1 for t in titles if (t.get("artwork") or {}).get("backdrop") or t.get("backdrop"))
    total = len(titles)
    episodes = sum(int(t.get("episode_count") or 0) for t in titles)
    originals = sum(1 for t in titles if t.get("shahid_original"))
    matched = sum(1 for t in titles if (t.get("tmdb") or {}).get("matched") or t.get("tmdb_id"))

    def pct(part: int) -> float:
        return round((part / total) * 100, 1) if total else 0.0

    return {
        "generated_at": generated_at,
        "last_updated": generated_at,
        "total_titles": total,
        "available_titles": len(available),
        "unavailable_titles": total - len(available),
        "movies": sum(1 for t in titles if t.get("type") == "MOVIE"),
        "series": sum(1 for t in titles if t.get("type") == "SERIES"),
        "programs": sum(1 for t in titles if t.get("type") == "PROGRAM"),
        "episodes": episodes,
        "shahid_originals": originals,
        "poster_coverage": posters,
        "logo_coverage": logos,
        "backdrop_coverage": backdrops,
        "poster_coverage_pct": pct(posters),
        "logo_coverage_pct": pct(logos),
        "backdrop_coverage_pct": pct(backdrops),
        "tmdb_enabled": tmdb_enabled,
        "tmdb_matched": matched,
    }


def _as_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _filled_field_count(record: dict[str, Any], keys: tuple[str, ...]) -> int:
    score = 0
    for key in keys:
        value = record.get(key)
        if value is None:
            continue
        if isinstance(value, str) and not value.strip():
            continue
        if isinstance(value, (list, dict)) and not value:
            continue
        score += 1
    return score


def season_completeness(season: dict[str, Any]) -> int:
    episodes = season.get("episodes") or []
    return _filled_field_count(
        season,
        ("season_number", "title_ar", "title_en", "episode_count", "playlist_id"),
    ) + len(episodes)


def episode_completeness(episode: dict[str, Any]) -> int:
    score = _filled_field_count(
        episode,
        (
            "season_id",
            "season_number",
            "number",
            "title_ar",
            "title_en",
            "description_ar",
            "description_en",
            "duration",
            "thumbnail",
            "url",
            "created_date",
            "release_date",
            "first_seen",
        ),
    )
    if episode.get("available") is not None:
        score += 1
    return score


def _stable_title_order(titles: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(titles, key=lambda title: (_as_int(title.get("id")) is None, _as_int(title.get("id")) or 0))


def _prefer_more_complete(current_score: int, candidate_score: int) -> bool:
    return candidate_score > current_score


def plan_sqlite_child_rows(
    titles: list[dict[str, Any]],
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    """Choose one season row and one episode row per global id.

    Titles are scanned in stable id order. A later row replaces the kept row
    only when it is more complete. JSON title records are not mutated.
    """
    kept_seasons: dict[int, dict[str, Any]] = {}
    kept_episodes: dict[int, dict[str, Any]] = {}
    season_conflicts: list[str] = []
    episode_conflicts: list[str] = []

    for title in _stable_title_order(titles):
        title_id = _as_int(title.get("id"))
        for season in title.get("seasons") or []:
            if not isinstance(season, dict):
                continue
            season_id = _as_int(season.get("id"))
            if season_id is None:
                print(
                    f"Warning: skipping season without a numeric id on title_id {title_id}.",
                    file=sys.stderr,
                    flush=True,
                )
            else:
                score = season_completeness(season)
                current = kept_seasons.get(season_id)
                if current is None:
                    kept_seasons[season_id] = {
                        "title_id": title_id,
                        "season": season,
                        "score": score,
                    }
                else:
                    season_conflicts.append(
                        f"{season_id} (title_ids {current['title_id']} and {title_id})"
                    )
                    if _prefer_more_complete(int(current["score"]), score):
                        kept_seasons[season_id] = {
                            "title_id": title_id,
                            "season": season,
                            "score": score,
                        }
            for episode in season.get("episodes") or []:
                if not isinstance(episode, dict):
                    continue
                episode_id = _as_int(episode.get("id"))
                if episode_id is None:
                    print(
                        f"Warning: skipping episode without a numeric id on title_id {title_id}.",
                        file=sys.stderr,
                        flush=True,
                    )
                    continue
                score = episode_completeness(episode)
                current = kept_episodes.get(episode_id)
                candidate = {
                    "title_id": title_id,
                    "season_id": season_id if season_id is not None else _as_int(episode.get("season_id")),
                    "season_number": episode.get("season_number") or season.get("season_number"),
                    "episode": episode,
                    "score": score,
                }
                if current is None:
                    kept_episodes[episode_id] = candidate
                    continue
                episode_conflicts.append(
                    f"{episode_id} (title_ids {current['title_id']} and {title_id})"
                )
                if _prefer_more_complete(int(current["score"]), score):
                    kept_episodes[episode_id] = candidate

    if season_conflicts:
        print(
            "Warning: duplicate season ids in SQLite export: " + "; ".join(season_conflicts) + ".",
            file=sys.stderr,
            flush=True,
        )
    if episode_conflicts:
        print(
            "Warning: duplicate episode ids in SQLite export: " + "; ".join(episode_conflicts) + ".",
            file=sys.stderr,
            flush=True,
        )
    return kept_seasons, kept_episodes


def write_sqlite(path: Path, titles: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    kept_seasons, kept_episodes = plan_sqlite_child_rows(titles)
    conn = sqlite3.connect(path)
    try:
        conn.executescript(SCHEMA)
        for title in titles:
            art = title.get("artwork") or {}
            tmdb = title.get("tmdb") or {}
            conn.execute(
                """
                INSERT INTO titles (
                  id, type, title_ar, title_en, description_ar, description_en, year,
                  dialect_ar, dialect_en, shahid_original, explicit_content, available,
                  duration, season_count, episode_count, shahid_url, player_url,
                  first_seen, last_seen, removed_at, modified_date, tmdb_id, tmdb_confidence
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    title.get("id"),
                    title.get("type"),
                    title.get("title_ar"),
                    title.get("title_en"),
                    title.get("description_ar"),
                    title.get("description_en"),
                    title.get("year"),
                    title.get("dialect_ar"),
                    title.get("dialect_en"),
                    int(bool(title.get("shahid_original"))),
                    int(bool(title.get("explicit_content"))),
                    int(bool(title.get("available", True))),
                    title.get("duration"),
                    title.get("season_count") or 0,
                    title.get("episode_count") or 0,
                    title.get("shahid_url"),
                    title.get("player_url"),
                    title.get("first_seen"),
                    title.get("last_seen"),
                    title.get("removed_at"),
                    title.get("modified_date"),
                    tmdb.get("tmdb_id") or title.get("tmdb_id"),
                    tmdb.get("confidence"),
                ),
            )
            for kind in (
                "poster",
                "logo",
                "logo_png",
                "backdrop",
                "thumbnail",
                "landscape_clean",
                "poster_clean",
            ):
                url = art.get(kind)
                if url:
                    conn.execute(
                        "INSERT INTO artwork(title_id, kind, url) VALUES (?,?,?)",
                        (title.get("id"), kind, url),
                    )
            for genre in title.get("genres") or []:
                conn.execute(
                    "INSERT INTO genres(title_id, genre_id, title_ar, title_en) VALUES (?,?,?,?)",
                    (title.get("id"), genre.get("id"), genre.get("title_ar"), genre.get("title_en")),
                )
            for person in title.get("people") or []:
                conn.execute(
                    "INSERT INTO people(title_id, person_id, name_ar, name_en, role) VALUES (?,?,?,?,?)",
                    (
                        title.get("id"),
                        person.get("id"),
                        person.get("name_ar"),
                        person.get("name_en"),
                        person.get("role"),
                    ),
                )
            if tmdb:
                conn.execute(
                    """
                    INSERT INTO tmdb_matches(
                      title_id, tmdb_id, media_type, confidence, matched,
                      missing_arabic_poster, missing_arabic_overview, missing_arabic_title, tmdb_url
                    ) VALUES (?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        title.get("id"),
                        tmdb.get("tmdb_id"),
                        tmdb.get("media_type"),
                        tmdb.get("confidence"),
                        int(bool(tmdb.get("matched"))),
                        None
                        if tmdb.get("missing_arabic_poster") is None
                        else int(bool(tmdb.get("missing_arabic_poster"))),
                        None
                        if tmdb.get("missing_arabic_overview") is None
                        else int(bool(tmdb.get("missing_arabic_overview"))),
                        None
                        if tmdb.get("missing_arabic_title") is None
                        else int(bool(tmdb.get("missing_arabic_title"))),
                        tmdb.get("tmdb_url"),
                    ),
                )
            title_id = _as_int(title.get("id"))
            for season in title.get("seasons") or []:
                if not isinstance(season, dict):
                    continue
                season_id = _as_int(season.get("id"))
                kept = kept_seasons.get(season_id) if season_id is not None else None
                if not kept or kept.get("title_id") != title_id or kept.get("season") is not season:
                    continue
                try:
                    conn.execute(
                        """
                        INSERT INTO seasons(id, title_id, season_number, title_ar, title_en, episode_count, playlist_id)
                        VALUES (?,?,?,?,?,?,?)
                        """,
                        (
                            season_id,
                            title.get("id"),
                            season.get("season_number"),
                            season.get("title_ar"),
                            season.get("title_en"),
                            season.get("episode_count") or len(season.get("episodes") or []),
                            season.get("playlist_id"),
                        ),
                    )
                except sqlite3.IntegrityError as exc:
                    print(
                        f"Warning: skipped duplicate season id {season_id} for title_id {title_id}: {exc}",
                        file=sys.stderr,
                        flush=True,
                    )
        for episode_id, kept in kept_episodes.items():
            episode = kept["episode"]
            try:
                conn.execute(
                    """
                    INSERT INTO episodes(
                      id, title_id, season_id, season_number, episode_number, title_ar, title_en,
                      description_ar, description_en, duration, thumbnail, available, url,
                      created_date, release_date, first_seen
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        episode_id,
                        kept.get("title_id"),
                        kept.get("season_id"),
                        kept.get("season_number"),
                        episode.get("number"),
                        episode.get("title_ar"),
                        episode.get("title_en"),
                        episode.get("description_ar"),
                        episode.get("description_en"),
                        episode.get("duration"),
                        episode.get("thumbnail"),
                        int(bool(episode.get("available", True))),
                        episode.get("url"),
                        episode.get("created_date"),
                        episode.get("release_date"),
                        episode.get("first_seen"),
                    ),
                )
            except sqlite3.IntegrityError as exc:
                print(
                    f"Warning: skipped duplicate episode id {episode_id} for title_id {kept.get('title_id')}: {exc}",
                    file=sys.stderr,
                    flush=True,
                )
        conn.commit()
        conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conn.close()
    vacuum = sqlite3.connect(path)
    try:
        vacuum.execute("VACUUM")
        vacuum.commit()
    finally:
        vacuum.close()


def gzip_file(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as src, destination.open("wb") as raw:
        with gzip.GzipFile(filename="", mode="wb", fileobj=raw, compresslevel=9, mtime=0) as dst:
            shutil.copyfileobj(src, dst)


def render_llms_txt(stats: dict[str, Any] | None = None) -> str:
    stats = stats or {}
    return f"""# Arabic & English Media Metadata Index

> Open dataset of Arabic and English movies, series, and programs: bilingual metadata, artwork reference URLs, seasons, and episodes.
> Sources: public catalog sitemaps and anonymous metadata API endpoints with `country=SA`.
> Optional TMDB matching runs only when `TMDB_API_KEY` is set.

Project: https://github.com/hfip/Shahid-artwork-index
Dashboard: https://hfip.github.io/Shahid-artwork-index/
Agent guide: AGENTS.md
License: MIT for code. Metadata and artwork remain with their owners.

## What this dataset is for

Use it to:
- Look up poster, transparent PNG logo, and 1920x1080 backdrop reference URLs
- Search Arabic and English titles, genres, dialect, and original productions
- Match a local library by source catalog id, then optionally by `tmdb_id`
- Track newly added titles, seasons, episodes, and removals

This project stores publicly accessible metadata and reference URLs only. It does not host, mirror, distribute, or provide access to video streams, audio files, DRM content, or image binaries.

## Files

Canonical generated JSON lives in `data/`. GitHub Pages reads a mirror from `docs/data/`: catalog, stats, recent updates, and per-title JSON. The gzipped SQLite database is generated locally and published as a GitHub Release asset, not committed.

| File | Purpose |
| --- | --- |
| `data/catalog.json` | Lightweight title index for search and filters |
| `data/recent.json` | Newly added titles, seasons, episodes, and removals |
| `data/stats.json` | Counts by type, artwork coverage, last updated |
| `data/state.json` | Compact crawl queue, sitemap ids, unavailable-id cooldown, and content fingerprint |
| `{SQLITE_RELEASE_URL}` | Gzipped normalized SQLite database |
| `docs/feed.xml` | Atom feed of new titles and episodes |
| `data/titles/<id>.json` | Full title record with seasons and episodes |
| `schema/*.schema.json` | JSON Schema (draft 2020-12) for catalog, stats, recent, and title records |

Current snapshot: {stats.get("total_titles", 0)} titles, {stats.get("episodes", 0)} episodes, last updated {stats.get("last_updated") or "n/a"}.

## JSON Schema

Consumers can validate downloaded files against the published schemas:

- Catalog: https://hfip.github.io/Shahid-artwork-index/schema/catalog.schema.json
- Stats: https://hfip.github.io/Shahid-artwork-index/schema/stats.schema.json
- Recent updates: https://hfip.github.io/Shahid-artwork-index/schema/recent.schema.json
- Title records: https://hfip.github.io/Shahid-artwork-index/schema/title.schema.json

The indexer validates exported JSON with `python -m shahid_index --mode validate` before a daily run commits data.

## catalog.json schema

```json
{{
  "generated_at": "ISO-8601",
  "count": 0,
  "titles": [
    {{
      "id": 955713,
      "type": "SERIES",
      "title_ar": "<Arabic title>",
      "title_en": "Example Series Title",
      "year": 2022,
      "poster": "https://shahid.mbc.net/mediaObject/...",
      "logo_png": "https://shahid.mbc.net/mediaObject/...?type=png",
      "backdrop": "https://shahid.mbc.net/mediaObject/...",
      "shahid_original": false,
      "tmdb_id": null
    }}
  ]
}}
```

Artwork URLs are stored without `{{height}}` / `{{width}}` / `{{croppingPoint}}` placeholders. Logos also expose `logo_png` with `?type=png` for a transparent PNG.

## SQLite

Download the gzipped database from the rolling release, then decompress it:

```bash
curl -L -o shahid.sqlite.gz {SQLITE_RELEASE_URL}
gunzip -k shahid.sqlite.gz
```

Local indexer runs still write `data/shahid.sqlite.gz`. That file is gitignored.

```sql
SELECT title_ar, title_en, year, type, shahid_url
FROM titles
WHERE type = 'SERIES' AND available = 1
ORDER BY year DESC;
```

```sql
SELECT t.title_ar, a.kind, a.url
FROM titles t
JOIN artwork a ON a.title_id = t.id
WHERE t.id = 955713;
```

```sql
SELECT season_number, episode_number, title_ar, url
FROM episodes
WHERE title_id = 955713 AND available = 1
ORDER BY season_number, episode_number;
```

Tables: `titles`, `seasons`, `episodes`, `artwork`, `genres`, `people`, `tmdb_matches`.

## Usage notes for media apps

- Prefer `poster`, `logo_png`, and `backdrop` from `catalog.json`; they are already direct high-res URLs.
- Match libraries by source catalog `id` first, then by `tmdb_id` when present, then by normalized title + year.
- Re-fetch `stats.json` or `recent.json` to detect catalog changes.
- Subscribe to `docs/feed.xml` for new titles and episodes.
- Episode titles are often empty in the source catalog; the indexer fills a display title from season and episode number.
- AI coding agents should read `AGENTS.md` for exact schemas, matching rules, and edit guardrails.

## Scanner

```bash
python -m shahid_index --mode smoke
python -m shahid_index --mode backfill --max-titles 40 --with-episodes
python -m shahid_index --mode daily
python -m shahid_index --mode validate
```

Set `TMDB_API_KEY` to enable optional TMDB matching. Without the key, the metadata index still works fully. Catalog rows may include `genres_en`, `dialect_en`, `created_date`, and TMDB gap flags `missing_arabic_title`, `missing_arabic_overview`, and `missing_arabic_poster` after export. `missing_arabic_poster` is true when a matched title has no TMDB poster tagged `ar`.

## Disclaimer

This project is an independent, unofficial open-source metadata indexing tool and is not affiliated with, endorsed by, or sponsored by any streaming platform or media network.

It stores publicly accessible metadata and reference URLs only. It does not host, mirror, distribute, or provide access to any video streams, audio files, DRM content, or image binaries.

All titles, descriptions, trademarks, and artwork remain the exclusive property of their respective copyright and trademark owners.

Code is released under the MIT license. Any takedown or removal requests will be honored promptly.
"""


def export_outputs(
    *,
    data_dir: Path,
    docs_data_dir: Path,
    root: Path,
    titles: list[dict[str, Any]],
    state: dict[str, Any],
    tmdb_enabled: bool,
) -> dict[str, Any]:
    generated_at = utc_now()
    recent_items = list(state.get("recent") or [])
    recent_ids = {int(item["id"]) for item in recent_items if item.get("kind") == "title" and item.get("id")}
    catalog_titles = [catalog_entry(title, recent_ids) for title in titles]
    catalog_titles.sort(key=lambda item: ((item.get("title_ar") or ""), int(item.get("id") or 0)))
    stats = build_stats(titles, tmdb_enabled=tmdb_enabled, generated_at=generated_at)
    fingerprint = content_fingerprint(titles)
    state["fingerprint"] = fingerprint
    state["updated_at"] = generated_at

    catalog = {"generated_at": generated_at, "count": len(catalog_titles), "titles": catalog_titles}
    recent = {"generated_at": generated_at, "count": len(recent_items), "items": recent_items}

    data_dir.mkdir(parents=True, exist_ok=True)
    docs_data_dir.mkdir(parents=True, exist_ok=True)
    titles_dir = data_dir / "titles"
    docs_titles_dir = docs_data_dir / "titles"
    titles_dir.mkdir(parents=True, exist_ok=True)
    docs_titles_dir.mkdir(parents=True, exist_ok=True)

    write_json(data_dir / "catalog.json", catalog, compact=True)
    write_json(data_dir / "recent.json", recent)
    write_json(data_dir / "stats.json", stats)
    compacted = compact_state(state)
    state.clear()
    state.update(compacted)
    (data_dir / "state.json").write_text(
        json.dumps(state, ensure_ascii=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    write_sqlite(data_dir / "shahid.sqlite", titles)

    for title in titles:
        write_json(titles_dir / f"{title['id']}.json", title, compact=True)

    llms = render_llms_txt(stats)
    llms_path = root / "llms.txt"
    docs_llms_path = root / "docs" / "llms.txt"
    if not llms_path.exists() or llms_path.read_text(encoding="utf-8") != llms:
        llms_path.write_text(llms, encoding="utf-8")
    docs_llms_path.parent.mkdir(parents=True, exist_ok=True)
    if not docs_llms_path.exists() or docs_llms_path.read_text(encoding="utf-8") != llms:
        docs_llms_path.write_text(llms, encoding="utf-8")

    for name in ("catalog.json", "recent.json", "stats.json"):
        shutil.copy2(data_dir / name, docs_data_dir / name)
    gzip_file(data_dir / "shahid.sqlite", data_dir / "shahid.sqlite.gz")
    write_feed(
        root / "docs" / "feed.xml",
        titles=titles,
        recent_items=recent_items,
        generated_at=generated_at,
    )
    for stale in ("state.json", "shahid.sqlite", "shahid.sqlite.gz"):
        stale_path = docs_data_dir / stale
        if stale_path.exists():
            stale_path.unlink()
    for path in titles_dir.glob("*.json"):
        dest = docs_titles_dir / path.name
        if dest.exists() and dest.read_bytes() == path.read_bytes():
            continue
        shutil.copy2(path, dest)

    schema_dir = root / "schema"
    docs_schema_dir = root / "docs" / "schema"
    if schema_dir.exists():
        docs_schema_dir.mkdir(parents=True, exist_ok=True)
        for path in schema_dir.glob("*.schema.json"):
            dest = docs_schema_dir / path.name
            if dest.exists() and dest.read_bytes() == path.read_bytes():
                continue
            shutil.copy2(path, dest)

    return {"stats": stats, "fingerprint": fingerprint, "generated_at": generated_at}

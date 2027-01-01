# Agent guide

This file tells AI coding agents, LLM tools, and developers working with assistants how to read, match, and modify this repository without corrupting generated data or misusing the dataset.

Human-oriented setup lives in [`README.md`](README.md). Compact schema notes for apps live in [`llms.txt`](llms.txt). Prefer this file when you need exact keys, tables, invariants, and edit rules.

## Purpose and scope

This repository is an open Arabic and English media **metadata and artwork URL index**. It publishes:

- Bilingual titles, descriptions, genres, people, dialects, and years
- Poster, transparent logo, and backdrop **reference URLs**
- Seasons and episodes for series and programs
- JSON snapshots plus a gzipped SQLite database

It is **not**:

- A video or audio host
- A playback, DRM, or streaming client
- A mirror of image binaries
- An official product of any streaming platform, media network, or TMDB

The indexer stores publicly accessible metadata and reference URLs only. It does not host, mirror, distribute, or provide access to video streams, audio files, DRM content, or image files.

`player_url` and episode `url` values are public catalog page URLs. They are not media streams. Do not scrape, reconstruct, or request playback endpoints.

## Repository map

| Path | Role |
| --- | --- |
| `data/` | Canonical generated dataset. Treat as indexer output. |
| `data/catalog.json` | Lightweight title index for search, browse, and matching. Compact JSON. |
| `data/recent.json` | Rolling list of recently detected titles, seasons, episodes, and removals. Pretty-printed JSON. Cap: 250 items. |
| `data/stats.json` | Counts, artwork coverage, TMDB status, and last update time. Pretty-printed JSON. |
| `data/state.json` | Compact crawl queue, sitemap ids, per-id sitemap `lastmod`, unavailable ids, unavailable-id `last_attempt` cooldown, and content fingerprint. Compact JSON. Indexer-internal. |
| `data/titles/<id>.json` | Full title record, including seasons and episodes. Compact JSON. Filename is the native numeric `id`. |
| `data/shahid.sqlite.gz` | Gzipped SQLite database after `VACUUM`. Generated locally and published as a GitHub Release asset. Gitignored; do not commit. |
| `data/shahid.sqlite` | Uncompressed database generated locally. Gitignored; do not commit. |
| `docs/` | Static GitHub Pages dashboard (`index.html`, `app.js`, `styles.css`). |
| `docs/feed.xml` | Generated Atom feed of new titles and episodes. |
| `docs/data/` | Pages mirror of `catalog.json`, `recent.json`, `stats.json`, and `titles/<id>.json`. Does **not** include `state.json`, uncompressed SQLite, or `shahid.sqlite.gz`. |
| `docs/llms.txt` | Copy of root `llms.txt` for the dashboard. |
| `schema/` | JSON Schema (draft 2020-12) for `catalog.json`, `stats.json`, `recent.json`, and `titles/<id>.json`. |
| `docs/schema/` | Pages mirror of `schema/`. |
| `src/shahid_index/` | Indexer source. Change behavior here. |
| `tests/` | Pytest suite and sitemap fixtures. |
| `.github/workflows/ci.yml` | Runs `pytest` and `--mode validate` on pushes and pull requests. |
| `.github/workflows/update-index.yml` | Daily indexer at `30 21 * * *` UTC (`00:30` Asia/Riyadh), with backup slots at `30 23 * * *` (`02:30` Asia/Riyadh) and `30 2 * * *` (`05:30` Asia/Riyadh). A lightweight `guard` job skips scheduled runs when a successful data update already happened for the current Asia/Riyadh day. The heavy `update` job uses the `update-index` concurrency group only when the guard does not skip. |
| `.github/workflows/watchdog.yml` | Every 6 hours, alerts on `index-health` if there has been no successful data update in 48 hours. Repeat stale comments wait 24 hours. |
| `llms.txt` | Generated schema and usage notes for apps and language models. |
| `AGENTS.md` | This guide. Not generated. |
| `README.md` | Human setup, secrets, Pages, and local commands. |

Public URLs:

- Repository: `https://github.com/hfip/Shahid-artwork-index`
- Dashboard: `https://hfip.github.io/Shahid-artwork-index/`
- Pages data: `https://hfip.github.io/Shahid-artwork-index/data/<file>`
- Raw canonical data: `https://raw.githubusercontent.com/hfip/Shahid-artwork-index/main/data/<file>`
- SQLite release asset: `https://github.com/hfip/Shahid-artwork-index/releases/download/data-latest/shahid.sqlite.gz`
- Atom feed: `https://hfip.github.io/Shahid-artwork-index/feed.xml`
- JSON Schema: `https://hfip.github.io/Shahid-artwork-index/schema/catalog.schema.json` (also `stats`, `recent`, and `title`)

`data/catalog.json`, `data/recent.json`, `data/stats.json`, and `data/titles/<id>.json` currently match the copies under `docs/data/`. That duplication exists so GitHub Pages can serve the dashboard without reading `data/` from the repository root. Prefer `data/` when working in a git checkout. Prefer `docs/data/` when consuming the published dashboard. Do not restructure that split unless asked.

## How to consume the dataset

### Decision matrix

| Need | Read |
| --- | --- |
| Detect whether the catalog changed | `data/stats.json` (`last_updated`, `total_titles`, `episodes`) |
| Daily or recent deltas | `data/recent.json` |
| Subscribe to new titles and episodes | `docs/feed.xml` or `https://hfip.github.io/Shahid-artwork-index/feed.xml` |
| Search, browse, filter, or build an index | `data/catalog.json` |
| Seasons, episodes, descriptions, people, or full artwork | `data/titles/<id>.json` |
| Bulk SQL analytics | Download `https://github.com/hfip/Shahid-artwork-index/releases/download/data-latest/shahid.sqlite.gz`, then `gunzip -k shahid.sqlite.gz` |
| Crawl progress or fingerprint | `data/state.json` (indexer only; not on GitHub Pages) |
| Validate a downloaded snapshot | `schema/*.schema.json` or the Pages URLs under `/schema/` |

Do not load every `titles/<id>.json` file to answer a catalog search. Start with `catalog.json`, then fetch a title record on demand.

`stats.episodes` is the sum of each title's `episode_count`. That number can differ from `SELECT COUNT(*) FROM episodes` because a few titles keep an upstream episode total even when no episode rows were stored.

### `catalog.json`

Top-level keys: `generated_at`, `count`, `titles`.

Each `titles[]` object has these keys, verified against `catalog_entry()` in `src/shahid_index/store.py` and the current snapshot:

| Key | Type | Notes |
| --- | --- | --- |
| `id` | integer | Native catalog id. Primary match key. |
| `type` | string | `SERIES`, `PROGRAM`, or `MOVIE`. |
| `type_ar` | string | `مسلسل`, `برنامج`, or `فيلم`. |
| `title_ar` | string | May be empty. Fall back to `title_en`. |
| `title_en` | string | Falls back to the Arabic title when English is missing. |
| `year` | integer or null | |
| `genres` | string[] | Arabic genre labels, not objects. |
| `genres_en` | string[] | English genre labels aligned with `genres`. Optional on older snapshots. |
| `dialect` | string or null | From `dialect_ar`. |
| `dialect_en` | string or null | From `dialect_en`. Optional on older snapshots. |
| `shahid_original` | boolean | |
| `explicit_content` | boolean | |
| `available` | boolean | `false` means the title is kept as history after disappearing from sitemaps. |
| `poster` | string or null | Direct artwork URL. |
| `logo` | string or null | Direct logo URL. |
| `logo_png` | string or null | Same logo with `?type=png`. |
| `backdrop` | string or null | Direct backdrop URL. |
| `has_poster` | boolean | |
| `has_logo` | boolean | |
| `has_backdrop` | boolean | |
| `artwork_complete` | boolean | True only when poster, logo, and backdrop are all present. |
| `season_count` | integer | `0` for movies. |
| `episode_count` | integer | `0` for movies. |
| `duration` | integer or null | Seconds. Usually set for movies; often `null` for series and programs. |
| `shahid_url` | string | Public detail page URL. |
| `tmdb_id` | integer or null | Null unless TMDB matching ran and succeeded. |
| `tmdb_matched` | boolean | |
| `tmdb_url` | string or null | |
| `missing_arabic_title` | boolean or null | True when a matched TMDB title has no Arabic script. Null when unmatched or TMDB is disabled. |
| `missing_arabic_poster` | boolean or null | True when a matched title has no TMDB poster with `iso_639_1` `ar`. TMDB details often return a default English poster even with `language=ar-SA`, so the flag is taken from the images list. |
| `missing_arabic_overview` | boolean or null | True when the `ar-SA` TMDB overview is empty. |
| `first_seen` | string | UTC ISO-8601. |
| `created_date` | string or null | Upstream catalog created timestamp. Optional on older snapshots. |
| `recent` | boolean | True when the title id appears as a `kind: "title"` item in `recent.json`. |

`catalog.json` does **not** include descriptions, people, seasons, or episodes.

### `recent.json`

Top-level keys: `generated_at`, `count`, `items`.

`items` is newest-first and capped at 250. `id` is always the **parent title id**, not the season or episode id.

| `kind` | Extra keys |
| --- | --- |
| `title` | `type`, `title_ar`, `title_en`, `detected_at`, `message_ar` |
| `season` | `season_id`, `title_ar`, `detected_at`, `message_ar` |
| `episode` | `episode_id`, `title_ar`, `episode_title`, `detected_at`, `message_ar` |
| `unavailable` | `title_ar`, `detected_at`, `message_ar` |

A snapshot may contain only one `kind` if that run indexed many new titles. Consumers must still accept all four kinds.

### `stats.json`

Keys: `generated_at`, `last_updated`, `total_titles`, `available_titles`, `unavailable_titles`, `movies`, `series`, `programs`, `episodes`, `shahid_originals`, `poster_coverage`, `logo_coverage`, `backdrop_coverage`, `poster_coverage_pct`, `logo_coverage_pct`, `backdrop_coverage_pct`, `tmdb_enabled`, `tmdb_matched`.

Use `last_updated` or the title counts for cheap change detection. Re-read `catalog.json` only when those values change.

### `titles/<id>.json`

Full records written by `parse_movie()` / `parse_show()` plus indexer timestamps.

Title keys: `id`, `type`, `title_ar`, `title_en`, `description_ar`, `description_en`, `year`, `dialect_ar`, `dialect_en`, `genres`, `people`, `shahid_original`, `explicit_content`, `available`, `duration`, `season_count`, `episode_count`, `seasons`, `artwork`, `shahid_url`, `player_url`, `created_date`, `modified_date`, `content_original_language`, `first_seen`, `last_seen`, `removed_at`.

When TMDB matching ran, records may also contain `tmdb` and `tmdb_id`. Matched `tmdb` objects store `poster_check: "images-v1"` after the Arabic poster flag has been computed from TMDB images.

`genres[]` objects: `id`, `title_ar`, `title_en`.

`people[]` objects: `id`, `name_ar`, `name_en`, `role`. Roles: `cast`, `director`, `writer`, `presenter`, `producer`.

`artwork` keys: `poster`, `logo`, `logo_png`, `backdrop`, `thumbnail`, `landscape_clean`, `poster_clean`, `has_poster`, `has_logo`, `has_backdrop`.

`seasons[]` keys: `id`, `season_number` (string), `title_ar`, `title_en`, `episode_count`, `playlist_id`, `episodes`.

`episodes[]` keys: `id`, `show_id`, `season_id`, `season_number`, `number`, `title_ar`, `title_en`, `description_ar`, `description_en`, `duration` (seconds), `thumbnail`, `available`, `created_date`, `release_date`, `url`. `first_seen` is set when the episode is first stored, including episodes of newly indexed titles.

Movies use `seasons: []`, `season_count: 0`, and `episode_count: 0`.

Removed episodes stay in the season list with `available: false`. Filter on `available` unless you need history.

### JSON Schema

Draft 2020-12 schemas live in `schema/` and are published from `docs/schema/`:

- `https://hfip.github.io/Shahid-artwork-index/schema/catalog.schema.json`
- `https://hfip.github.io/Shahid-artwork-index/schema/stats.schema.json`
- `https://hfip.github.io/Shahid-artwork-index/schema/recent.schema.json`
- `https://hfip.github.io/Shahid-artwork-index/schema/title.schema.json`

`title_ar` is required on catalog and title records. One published title currently stores an empty Arabic title and falls back to `title_en`. Artwork, thumbnail, and page URLs must be `http` or `https` when present. Indexer timestamps use `Z`; upstream catalog dates use `+0000`.

Validate a checkout with `python -m shahid_index --mode validate`. The command checks every exported JSON file, rejects duplicate ids, and confirms that catalog counts match `stats.json` and the per-title files.

### SQLite

Download the release asset, then decompress it. Keep the `.gz` file:

```bash
curl -L -o shahid.sqlite.gz https://github.com/hfip/Shahid-artwork-index/releases/download/data-latest/shahid.sqlite.gz
gunzip -k shahid.sqlite.gz
```

Local indexer runs still write `data/shahid.sqlite.gz`. Do not commit that file.

Schema source: `SCHEMA` in `src/shahid_index/store.py`. Boolean-like fields are integers `0` / `1`.

**`titles`**: `id`, `type`, `title_ar`, `title_en`, `description_ar`, `description_en`, `year`, `dialect_ar`, `dialect_en`, `shahid_original`, `explicit_content`, `available`, `duration`, `season_count`, `episode_count`, `shahid_url`, `player_url`, `first_seen`, `last_seen`, `removed_at`, `modified_date`, `tmdb_id`, `tmdb_confidence`

**`seasons`**: `id`, `title_id`, `season_number`, `title_ar`, `title_en`, `episode_count`, `playlist_id`

Season `id` is a global primary key. If two titles share a season id, SQLite export keeps one row, prefers the more complete record, and otherwise keeps the first title in stable id order. JSON title files are unchanged.

**`episodes`**: `id`, `title_id`, `season_id`, `season_number`, `episode_number`, `title_ar`, `title_en`, `description_ar`, `description_en`, `duration`, `thumbnail`, `available`, `url`, `created_date`, `release_date`, `first_seen`

Episode `id` is a global primary key. Duplicate episode ids are resolved the same way as season ids so a later title cannot silently replace another title's episode row.

JSON episode field `number` is stored as SQLite `episode_number`.

**`artwork`**: `title_id`, `kind`, `url`  
`kind` values: `poster`, `logo`, `logo_png`, `backdrop`, `thumbnail`, `landscape_clean`, `poster_clean`

**`genres`**: `title_id`, `genre_id`, `title_ar`, `title_en`

**`people`**: `title_id`, `person_id`, `name_ar`, `name_en`, `role`

**`tmdb_matches`**: `title_id`, `tmdb_id`, `media_type`, `confidence`, `matched`, `missing_arabic_poster`, `missing_arabic_overview`, `missing_arabic_title`, `tmdb_url`  
This table is empty until a run with `TMDB_API_KEY` writes match rows.

Indexes: `idx_titles_type` on `titles(type)`, `idx_episodes_title` on `episodes(title_id)`, `idx_seasons_title` on `seasons(title_id)`, `idx_genres_title` on `genres(title_id)`, `idx_people_title` on `people(title_id)`.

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

```sql
SELECT t.id, t.title_ar, t.title_en, g.title_en AS genre
FROM titles t
JOIN genres g ON g.title_id = t.id
WHERE t.available = 1 AND t.type = 'MOVIE'
ORDER BY t.year DESC;
```

## Critical domain rules

### IDs and matching order

Match in this order:

1. Native numeric `id`
2. `tmdb_id`, when it is not null
3. Normalized title plus `year`

`tmdb_id` is populated only when `TMDB_API_KEY` is configured and a match scores at least `0.64`. `SERIES` and `PROGRAM` both search TMDB TV. Do not treat a missing `tmdb_id` as a failed title.

Enable matching by creating a free TMDB v3 API key and adding the repository secret `TMDB_API_KEY`. Matching uses the `ar-SA` details request to record `missing_arabic_title` and `missing_arabic_overview`. `missing_arabic_poster` is true unless TMDB lists at least one poster with `iso_639_1` `ar`. The details request appends `images` with `include_image_language=ar,null` so matching usually stays at one details call; if that payload is missing, the indexer falls back to `/movie/{id}/images` or `/tv/{id}/images` with `include_image_language=ar`. If the images lookup fails, the previous `missing_arabic_poster` value is kept. Cached matches are reused: matched titles are rechecked after 30 days, unmatched titles after 14 days. Cached matches that lack `tmdb.poster_check: "images-v1"` get a one-time Arabic poster re-evaluation from the images endpoint only, without repeating search. That re-evaluation shares the normal time budget and resumes on later runs. About 2,246 currently matched titles need one extra images request each, with the default polite pause, so a quiet daily run can finish in one pass and a busy run may need one to three daily runs. A first keyed daily run uses the 75-minute budget for Shahid indexing first, then TMDB catch-up. Matching the full catalog of about 4,000 titles can finish in one quiet run, but a busy daily run may stop at the time budget and resume on later runs. Title records store `tmdb.checked_at` so catch-up stays incremental.

Episode ids and season ids are distinct from title ids. `recent.json` `id` is the parent title. Use `episode_id` or `season_id` for the child record, then open `data/titles/<id>.json`.

### Arabic text normalization

Search both `title_ar` and `title_en`. `title_ar` can be empty; display `title_ar || title_en`.

Canonical indexer normalization is `normalize_title()` in `src/shahid_index/textutil.py`:

1. Trim and collapse whitespace (`clean_text`)
2. Lowercase
3. Unicode NFKC
4. Strip Arabic diacritics matching `[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]`
5. Map `أ` / `إ` / `آ` to `ا`, `ة` to `ه`, `ى` to `ي`
6. Replace non-alphanumeric characters with spaces and collapse again

The current indexer does **not** strip tatweel (`U+0640`). For looser consumer matching, strip tatweel as well, then apply the same letter maps.

`titles_similar()` treats two normalized strings as similar when they are equal, or when the shorter string is at least 4 characters, is a substring of the longer one, and covers at least 72% of the longer length.

The dashboard search in `docs/app.js` folds Arabic letters for lookup: `أ` / `إ` / `آ` / `ٱ` to `ا`, `ة` to `ه`, `ى` to `ي`, `ؤ` to `و`, `ئ` to `ي`, and strips tashkeel and tatweel. It is still a substring search over a precomputed haystack, not `titles_similar()`.

### Artwork URL conventions

Use stored `poster`, `logo_png`, and `backdrop` values directly.

The indexer already removed `{height}`, `{width}`, and `{croppingPoint}` placeholders and dropped leftover query strings. Transparent logos are stored as `logo_png` with `?type=png`.

Do **not**:

- Re-insert template placeholders
- Download image binaries into this repository
- Commit posters, logos, backdrops, or thumbnails
- Rewrite hostnames or invent CDN variants

`artwork_complete` requires poster, logo, and backdrop. `logo_png` is derived from the logo URL.

### Episode titles

Many upstream episodes have no distinct title, or they reuse a season/show label. The indexer writes a usable `title_ar`:

- Keep the upstream Arabic title when present
- Otherwise use the sitemap title when available
- Otherwise synthesize `الحلقة {number}`, or `حلقة` when the number is missing

Published episode titles are often composite labels such as `{show} موسم {n} حلقة {n}`. Prefer `season_number` + `number` for identity, and treat `title_ar` as a display label.

`title_en` on episodes may be null.

### Content types

Exact `type` values:

| `type` | Meaning | Suggested app mapping |
| --- | --- | --- |
| `MOVIE` | Film | Stremio `movie`; Kodi/Plex movie |
| `SERIES` | Scripted or episodic series | Stremio `series`; Kodi/Plex show |
| `PROGRAM` | Unscripted, magazine, sports, or similar show | Treat as a series/show, not a movie |

Do not invent extra types. Clips discovered in sitemaps resolve to a parent `SERIES` or `PROGRAM`; they are not catalog titles of their own.

## Indexer CLI

Requires Python 3.12 or newer. Crawl and export use the standard library only. `--mode validate` needs the `jsonschema` package. `pytest` is a development extra.

```bash
python -m pip install -e ".[dev]"
python -m shahid_index --mode smoke
python -m shahid_index --mode backfill --max-titles 40 --with-episodes
python -m shahid_index --mode daily
python -m shahid_index --mode export
python -m shahid_index --mode validate
```

| Flag | Meaning |
| --- | --- |
| `--mode {smoke,backfill,daily,export,validate}` | Default: `backfill` |
| `--max-titles N` | Batch size. `0` means no title cap. |
| `--with-episodes` | Fetch seasons and episodes. Default. |
| `--no-episodes` | Skip episode fetch. |
| `--tmdb` | Request TMDB matching. Matching also turns on automatically when `TMDB_API_KEY` is set. |
| `--no-tmdb` | Disable TMDB matching even when `TMDB_API_KEY` is set. |
| `--json` | Print the run summary as JSON. |
| `--pause SECONDS` | Delay between HTTP requests. Default `0.22`. |
| `--workers N` | Parallel workers. Default `6`. |
| `--time-budget-minutes N` | Stop resolve/index loops after N minutes, save pending ids, and still export. `0` means no limit. The daily workflow uses `75`. |

Modes:

- `smoke`: sitemap index plus one `product/id?country=SA` request. Use this to detect geographic blocking.
- `backfill`: continue discovery and indexing in bounded batches.
- `daily`: after `discovery_complete: true`, collect new or changed items, retry sitemap ids that resolved to `0` unless they returned HTTP 400/404 within the last 7 days, reindex titles whose sitemap `lastmod` changed, fill episode/artwork gaps within `--max-titles` at most once every 7 days per title, and mark missing titles unavailable without deleting history. Default daily batch is 600 titles.
- `export`: rebuild JSON, SQLite, `llms.txt`, and `docs/feed.xml` from records already on disk.
- `validate`: check exported JSON against `schema/` and run catalog sanity checks.

Environment:

- `TMDB_API_KEY`: optional TMDB v3 key. Never commit it.
- `SHAHID_INDEX_ROOT`: optional repo root override.

Default politeness: `0.22` seconds between requests, batches of 30 ids, 6 workers, retries on HTTP 429 and 5xx. HTTP 400/404 product ids are treated as a permanent result for that run, recorded with a last-attempt timestamp, and retried only after about 7 days. Other 4xx responses except 429 are not retried in the same run. Each request has connect/read timeouts and a per-URL attempt cap. Do not lower `--pause` or raise `--workers` in CI without a clear reason.

## Rules for agents modifying this repository

1. **Do not hand-edit generated files** under `data/`, `docs/data/`, `docs/feed.xml`, `llms.txt`, or `docs/llms.txt`. Change `src/shahid_index/` and regenerate with `--mode export` or a crawl mode.
2. **Keep crawl and export stdlib-only** on Python 3.12. `jsonschema` is allowed only for `--mode validate`. Do not add other third-party runtime packages.
3. **Keep crawl traffic gentle.** Preserve retries, the default pause, and bounded `--max-titles` batches so GitHub Actions can finish.
4. **Respect the CI commit guard.** `update-index.yml` validates exported JSON after the indexer finishes, then checks catalog health. If validation fails, or if health fails because titles dropped more than 5% or the run saved 0 titles, the workflow does not commit, push, or upload the SQLite release asset, writes that publishing was skipped to the step summary, fails the job, and opens or comments on the `index-health` issue. The health step uses `continue-on-error: true`, so later gates must check `steps.health.outcome`, not `conclusion`. When validation and health pass, the workflow stages `data/`, `docs/data/`, `docs/feed.xml`, `llms.txt`, and `docs/llms.txt`, then skips the commit when `data/state.json` `fingerprint` is unchanged. The gzipped SQLite database is uploaded to the `data-latest` release instead of being committed. The upload retries `gh release create` when needed and `gh release upload --clobber` up to 3 times with backoff, then checks that the uploaded asset size matches the local file. Scheduled `update-index.yml` runs keep the primary `30 21 * * *` slot and add backup slots at `30 23 * * *` and `30 2 * * *`. A lightweight `guard` job with no concurrency group decides whether to skip. The heavy `update` job runs only when `needs.guard.outputs.skip` is not `true`, and only that job uses the `update-index` concurrency group with `cancel-in-progress: false`. Skipped scheduled runs therefore never enter the concurrency group and cannot replace a pending `workflow_dispatch` run. The guard skips when a successful data update already happened for the current Asia/Riyadh day, which starts at 00:00 Asia/Riyadh (21:00 UTC on the previous calendar day). The guard uses `last_updated` in `docs/data/stats.json` and the last successful indexer run from the GitHub API. `workflow_dispatch` always runs, and the `force` input is kept for explicit reruns. A skipped scheduled run concludes success and writes a short note to the step summary. `watchdog.yml` measures the 48-hour window from actual data updates: a successful run whose `Run indexer` step completed, or a newer `last_updated` in `docs/data/stats.json`. Skip-only scheduled runs leave the `update` job skipped, and smoke-only successes leave `Run indexer` skipped, so neither refreshes that clock. A successful daily run that skipped the commit because the fingerprint was unchanged still counts, because the indexer ran. While the data update stays stale, the watchdog comments on an open `index-health` issue at most once every 24 hours.
5. **Do not commit** `data/shahid.sqlite`, `data/shahid.sqlite.gz`, `docs/data/shahid.sqlite`, `docs/data/shahid.sqlite.gz`, `.env`, API keys, or image binaries.
6. **Keep documentation in neutral English** (`README.md`, `AGENTS.md`, `llms.txt`) with the non-affiliation and metadata-only disclaimers.
7. **Do not add playback, DRM, stream extraction, or image-mirroring code.**
8. After code changes, run:

```bash
pytest -q
python -m shahid_index --mode validate
python -m shahid_index --mode smoke
```

`smoke` needs network access to the public sitemap and metadata API. `pytest -q` and `--mode validate` do not.

When you change JSON or SQLite shape, update `store.py`, `schema/`, `docs/schema/`, this file, `README.md`, and `render_llms_txt()` together, then regenerate `llms.txt`.

## Disclaimer

This project is an independent, unofficial open-source metadata indexing tool and is not affiliated with, endorsed by, or sponsored by any streaming platform or media network.

It stores publicly accessible metadata and reference URLs only. It does not host, mirror, distribute, or provide access to any video streams, audio files, DRM content, or image binaries.

All titles, descriptions, trademarks, and artwork remain the exclusive property of their respective copyright and trademark owners.

Code is released under the MIT license. Any takedown or removal requests will be honored promptly.

Optional TMDB matching, when a key is present, uses the TMDB API. This product is not endorsed or certified by TMDB.

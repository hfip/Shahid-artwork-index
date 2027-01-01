# Arabic & English Media Metadata Index

An automated, open metadata and artwork URL index for Arabic and English movies, series, and programs. The repository publishes structured JSON and SQLite datasets for media apps, catalog tools, and research.

The indexer:

- Discovers the public catalog from published sitemaps
- Collects bilingual title details from the public metadata API (`country=SA`)
- Normalizes poster, transparent logo, and backdrop URLs without downloading image files
- Optionally matches titles to TMDB when `TMDB_API_KEY` is set

The dashboard works without a TMDB key. After the key is added, matching fills `tmdb_id` and the Arabic title, overview, and poster gap fields used by the dashboard filters.


## Outputs

| File | Contents |
| --- | --- |
| `data/catalog.json` | Lightweight title index for search and filters |
| `data/recent.json` | Recently added titles, seasons, episodes, and removals |
| `data/stats.json` | Counts by type, episode totals, artwork coverage, and last update time |
| `data/state.json` | Compact crawl queue and content fingerprint so only real changes are saved |
| `data/shahid.sqlite.gz` | Gzipped relational database after `VACUUM`, generated locally and published as a release asset. Not committed. Tables: `titles`, `seasons`, `episodes`, `artwork`, `genres`, `people`, `tmdb_matches` |
| `data/titles/<id>.json` | Full title record with seasons and episodes |
| `docs/feed.xml` | Atom feed of new titles and episodes |
| `docs/` | Static dashboard published on GitHub Pages |
| `llms.txt` | Schema notes and usage guidance for apps and language models |
| `schema/` | JSON Schema files for the published catalog, stats, recent updates, and title records |
| `AGENTS.md` | Guide for AI coding agents, LLM tools, and developers working with assistants |

The dashboard reads the lightweight catalog, stats, recent updates, and per-title JSON from `docs/data/`. Those JSON files are duplicated from `data/` so GitHub Pages can serve them. The gzipped SQLite database is published on the rolling [`data-latest` release](https://github.com/hfip/Shahid-artwork-index/releases/download/data-latest/shahid.sqlite.gz) and is not committed. The uncompressed SQLite file is generated locally and is not committed.

Download the feed at [https://hfip.github.io/Shahid-artwork-index/feed.xml](https://hfip.github.io/Shahid-artwork-index/feed.xml).

## SQLite schema

Download and decompress the release asset:

```bash
curl -L -o shahid.sqlite.gz https://github.com/hfip/Shahid-artwork-index/releases/download/data-latest/shahid.sqlite.gz
gunzip -k shahid.sqlite.gz
```

Local runs still write `data/shahid.sqlite.gz`. Decompress that copy with `gunzip -k data/shahid.sqlite.gz`.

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

Tables: `titles`, `seasons`, `episodes`, `artwork`, `genres`, `people`, and `tmdb_matches`. Season and episode ids are global primary keys. If two titles share a season or episode id, SQLite export keeps one row, prefers the more complete record, and otherwise keeps the first title in stable id order. JSON title files keep both records.

Artwork URLs are stored after removing `{height}`, `{width}`, and `{croppingPoint}` placeholders. Transparent logos are also stored as `logo_png` with `?type=png`.

## Local usage

Requires Python 3.12 or newer.

```bash
python -m pip install -e ".[dev]"
python -m shahid_index --mode smoke
python -m shahid_index --mode backfill --max-titles 40 --with-episodes
python -m shahid_index --mode backfill --max-titles 0 --workers 6 --with-episodes
python -m http.server 8080 --directory docs
```

Then open `http://localhost:8080`.

Modes:

- `smoke`: checks `sitemap.xml` and a `product/id?country=SA` request
- `backfill`: continues indexing in limited batches so GitHub Actions does not time out. `--max-titles 0` processes the full catalog
- `daily`: after discovery is complete, detects newly added titles, seasons, and episodes, retries unresolved sitemap ids, refreshes titles whose sitemap `lastmod` changed, fills episode and artwork gaps within the run budget at most once every 7 days per title, and marks removed items unavailable without deleting history. Product ids that return HTTP 400 or 404 are recorded as unavailable and retried only after about 7 days
- `export`: regenerates JSON, SQLite, `llms.txt`, and `docs/feed.xml` from the current records
- `validate`: checks exported JSON against `schema/` and confirms catalog, title-file, and stats counts agree

Additional options: `--max-titles`, `--with-episodes`, `--no-episodes`, `--tmdb`, `--no-tmdb`, `--workers`, and `--time-budget-minutes`. Matching turns on automatically when `TMDB_API_KEY` is set, unless `--no-tmdb` is passed.

Without a TMDB key, the index still works fully from the source catalog metadata:

```bash
python -m shahid_index --mode backfill --max-titles 40
```

With a key:

```bash
export TMDB_API_KEY=your_key_here
python -m shahid_index --mode backfill --max-titles 40 --tmdb
```

## Add `TMDB_API_KEY` to GitHub Secrets

Do not put the key in repository files or in public chat. Add it as a repository secret:

1. Open the repository on GitHub: `hfip/Shahid-artwork-index`
2. Go to **Settings → Secrets and variables → Actions**
3. Click **New repository secret**
4. Name: `TMDB_API_KEY`
5. Value: a TMDB v3 API key from [TMDB API settings](https://www.themoviedb.org/settings/api)
6. Save the secret

Then run the **Update Shahid Artwork Index** workflow manually from the Actions tab, or wait for the daily run.

Create the key from a free TMDB account at [TMDB API settings](https://www.themoviedb.org/settings/api). The dashboard TMDB gap filters stay hidden or disabled until a run with `TMDB_API_KEY` writes match data and `stats.tmdb_enabled` is true.

The first keyed run does not rematch the whole catalog in one guaranteed pass. Daily mode spends the 75-minute budget on Shahid discovery and indexing first, then matches titles that have never been checked or whose cached result is stale. About 4,000 titles usually need on the order of two to three TMDB requests each, with a polite pause between requests. A quiet run can finish the catalog inside 75 minutes, but a busy daily run may stop at the time budget. Catch-up is resumable: later runs continue with titles that still lack a fresh `tmdb.checked_at`. Matched titles are rechecked after 30 days; unmatched titles after 14 days.

`missing_arabic_poster` is true when TMDB has no poster tagged `ar`. TMDB details often return a default English poster even for `language=ar-SA`, so matching reads posters from the images list. New matches request details with `append_to_response=images` and `include_image_language=ar,null`. Cached matches that were stored before this check carry no `tmdb.poster_check: "images-v1"` marker; later runs recompute only that flag from `/{movie|tv}/{id}/images?include_image_language=ar`, without repeating search. About 2,246 matched titles need one extra images request each. With the default pause, a quiet daily run can finish that pass, and a busy run may spread it across one to three daily runs inside the 75-minute budget. If an images request fails, the previous flag is left unchanged and the title is retried later.

## Enable GitHub Pages

1. In the repository, open **Settings → Pages**
2. Source: **Deploy from a branch**
3. Branch: `main` and folder `/docs`
4. Save and wait for the dashboard URL to appear

The dashboard is static and does not need a build step on visit.

Published JSON Schema URLs:

- [catalog.schema.json](https://hfip.github.io/Shahid-artwork-index/schema/catalog.schema.json)
- [stats.schema.json](https://hfip.github.io/Shahid-artwork-index/schema/stats.schema.json)
- [recent.schema.json](https://hfip.github.io/Shahid-artwork-index/schema/recent.schema.json)
- [title.schema.json](https://hfip.github.io/Shahid-artwork-index/schema/title.schema.json)

## GitHub Actions

- `update-index.yml`: daily run at `00:30 Asia/Riyadh` (`21:30 UTC`, cron `30 21 * * *`), with backup slots at `02:30 Asia/Riyadh` (`23:30 UTC`, cron `30 23 * * *`) and `05:30 Asia/Riyadh` (`02:30 UTC`, cron `30 2 * * *`). GitHub can delay or drop a cron slot, so the later times retry the same KSA day. Manual runs accept `mode`, `max_titles`, and optional `force`. A lightweight `guard` job runs first and has no concurrency group. It skips only `schedule` events when a successful data update already happened for the current Asia/Riyadh day, which starts at `00:00 Asia/Riyadh` (`21:00 UTC` on the previous calendar day). The guard reads `last_updated` from the committed `docs/data/stats.json` and the last successful indexer run from the GitHub API. A skipped scheduled run finishes successfully and writes a short note to the step summary. Because the skipped run never enters the `update-index` concurrency group, it cannot replace a pending manual `workflow_dispatch` run. `workflow_dispatch` always runs. The heavy `update` job starts only when the guard does not skip, then uses the non-overlapping `update-index` concurrency group. That job starts with a quick sitemap check and a `product/id?country=SA` request so geographic blocking is visible. After `discovery_complete: true`, daily mode is enough to collect new items only. The job uses a 75-minute indexer budget and a 120-minute timeout. Before push it rebases onto the latest `main` with retries. The workflow passes `secrets.TMDB_API_KEY` when present and pushes `data/`, `docs/data/`, `docs/feed.xml`, `llms.txt`, and `docs/llms.txt` only when content actually changes. After export it runs `--mode validate`. If validation fails, the job writes the first errors to the step summary, skips the data commit and the SQLite release upload, and opens or comments on an `index-health` issue with those errors. After a successful validation it checks catalog health. If total titles fell by more than 5%, or the run saved 0 titles after a catalog already existed, the job writes that publishing was skipped to the step summary, skips the data commit and the SQLite release upload, fails the workflow, and opens or comments on an `index-health` issue. After successful validation and health checks it uploads `shahid.sqlite.gz` to the rolling `data-latest` GitHub Release, retrying release create and upload up to 3 times with backoff and checking that the uploaded asset size matches the local file. If the workflow fails for another reason, it still opens or comments on an `index-health` issue. The next healthy run comments on that issue and closes it.
- `watchdog.yml`: every 6 hours (`17 */6 * * *`) and on manual dispatch, checks the last successful data update. It inspects recent successful `update-index.yml` runs through the GitHub API and keeps only runs whose indexer step completed, then compares that time with `last_updated` in `docs/data/stats.json`. Skip-only scheduled successes and smoke-only runs do not refresh the clock. A successful daily run that skipped the commit because the catalog fingerprint was unchanged still counts, because the indexer ran. If that data update is more than 48 hours old, or none exists, the watchdog opens or comments on the existing `index-health` issue with the age in hours and a link to the Actions page. While the update stays stale, it adds another comment only when the latest watchdog comment, or the issue creation time if there is no watchdog comment, is at least 24 hours old. A later fresh check closes only an issue the watchdog itself opened. `--dry-run` still looks up the last data update and skips opening, commenting on, or closing issues.
- `ci.yml`: runs `pytest` and `--mode validate` against the committed data on pushes and pull requests.

## Tests

```bash
pytest -q
python -m shahid_index --mode validate
```

The tests cover sitemap parsing, artwork URL normalization, reconciliation of identifiers removed from batches, SQLite / JSON / `llms.txt` / Atom feed generation, duplicate season and episode ids in SQLite export, catalog health checks, the Asia/Riyadh day guard, watchdog freshness checks, JSON Schema validation, and incremental state diffs.

## Use in media apps

See [`llms.txt`](llms.txt) for the schema and for JSON or SQLite lookup notes. Match a library by source catalog id first, then by `tmdb_id` when present, then by normalized title and year. Use `poster`, `logo_png`, and `backdrop` as stored; they are direct high-resolution reference URLs. Apps can validate downloaded files against the published JSON Schema URLs.

AI coding agents and LLM tools should read [`AGENTS.md`](AGENTS.md) for exact schemas, matching rules, and repository edit guardrails.

## Disclaimer & Licensing

This project is an independent, unofficial open-source metadata indexing tool and is not affiliated with, endorsed by, or sponsored by any streaming platform or media network.

It stores publicly accessible metadata and reference URLs only. It does not host, mirror, distribute, or provide access to any video streams, audio files, DRM content, or image binaries.

All titles, descriptions, trademarks, and artwork remain the exclusive property of their respective copyright and trademark owners.

Code is released under the MIT license. Any takedown or removal requests will be honored promptly.

Optional TMDB matching, when a key is present, uses the TMDB API. This product is not endorsed or certified by TMDB.

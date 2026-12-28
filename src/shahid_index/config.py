from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
SITEMAP_INDEX_URL = "https://shahid.mbc.net/sitemap.xml"
API_BASE = "https://api3.shahid.net/proxy/v2.1/"
COUNTRY = "SA"
BATCH_SIZE = 30
PLAYLIST_PAGE_SIZE = 30
SMOKE_MOVIE_ID = 1020654
DEFAULT_PAUSE = 0.22
DEFAULT_BACKFILL_TITLES = 180
DEFAULT_DAILY_TITLES = 600
DEFAULT_WORKERS = 6
RECENT_LIMIT = 250
FEED_LIMIT = 100
CHECKPOINT_EVERY = 25
GITHUB_REPO = "hfip/Shahid-artwork-index"
SQLITE_RELEASE_TAG = "data-latest"
SQLITE_RELEASE_ASSET = "shahid.sqlite.gz"
SQLITE_RELEASE_URL = (
    f"https://github.com/{GITHUB_REPO}/releases/download/{SQLITE_RELEASE_TAG}/{SQLITE_RELEASE_ASSET}"
)
DASHBOARD_URL = "https://hfip.github.io/Shahid-artwork-index/"
FEED_URL = "https://hfip.github.io/Shahid-artwork-index/feed.xml"
MAX_RESOLVE_ATTEMPTS = 3
GAP_RETRY_DAYS = 7
UNAVAILABLE_RETRY_DAYS = 7
DEFAULT_TIME_BUDGET_MINUTES = 0
DEFAULT_CONNECT_TIMEOUT = 10.0
DEFAULT_READ_TIMEOUT = 30.0
DEFAULT_HTTP_RETRIES = 5
MAX_ATTEMPTS_PER_URL = 12
PERMANENT_HTTP_STATUSES = frozenset({400, 404})

ARABIC_SITEMAP_MARKERS = (
    "sitemap-movies.xml",
    "sitemap-series-episodes",
    "sitemap-shows-episodes",
    "sitemap-series-clips.xml",
    "sitemap-shows-clips.xml",
)


def repo_root() -> Path:
    env = os.environ.get("SHAHID_INDEX_ROOT")
    if env:
        return Path(env).resolve()
    here = Path(__file__).resolve()
    # src/shahid_index/config.py -> repo root
    return here.parents[2]


@dataclass
class Settings:
    root: Path
    data_dir: Path
    docs_data_dir: Path
    mode: str = "backfill"
    max_titles: int | None = None
    with_episodes: bool = True
    tmdb: bool = True
    tmdb_api_key: str | None = None
    pause: float = DEFAULT_PAUSE
    country: str = COUNTRY
    workers: int = DEFAULT_WORKERS
    time_budget_minutes: float = DEFAULT_TIME_BUDGET_MINUTES

    @property
    def tmdb_enabled(self) -> bool:
        # Matching runs when a key is present and the CLI flag did not disable it.
        return bool(self.tmdb_api_key) and bool(self.tmdb)


def load_settings(
    *,
    mode: str = "backfill",
    max_titles: int | None = None,
    with_episodes: bool = True,
    tmdb: bool | None = None,
    pause: float | None = None,
    workers: int | None = None,
    time_budget_minutes: float | None = None,
    root: Path | None = None,
) -> Settings:
    base = (root or repo_root()).resolve()
    key = os.environ.get("TMDB_API_KEY") or None
    if key:
        key = key.strip() or None
    # Default on when a key exists; --tmdb requests matching; --no-tmdb disables it.
    tmdb_allowed = True if tmdb is None else bool(tmdb)
    return Settings(
        root=base,
        data_dir=base / "data",
        docs_data_dir=base / "docs" / "data",
        mode=mode,
        max_titles=max_titles,
        with_episodes=with_episodes,
        tmdb=tmdb_allowed,
        tmdb_api_key=key,
        pause=DEFAULT_PAUSE if pause is None else pause,
        workers=DEFAULT_WORKERS if workers is None else max(1, int(workers)),
        time_budget_minutes=(
            DEFAULT_TIME_BUDGET_MINUTES
            if time_budget_minutes is None
            else max(0.0, float(time_budget_minutes))
        ),
    )

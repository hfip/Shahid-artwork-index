import time
from pathlib import Path

from shahid_index.api import ShahidAPI
from shahid_index.config import load_settings
from shahid_index.config import MAX_RESOLVE_ATTEMPTS
from shahid_index.http_client import HttpError
from shahid_index.pipeline import (
    Indexer,
    preserve_previous_episodes,
    preserve_previous_tmdb,
    queue_catalog_gaps,
)
from shahid_index.state import empty_state, load_state


def test_preserve_previous_episodes_when_playlist_fetch_fails():
    previous = {
        "id": 1,
        "type": "SERIES",
        "episode_count": 2,
        "seasons": [
            {
                "id": 10,
                "episode_count": 2,
                "playlist_id": "old",
                "episodes": [
                    {"id": 100, "available": True},
                    {"id": 101, "available": True},
                ],
            }
        ],
    }
    record = {
        "id": 1,
        "type": "SERIES",
        "episode_count": 2,
        "seasons": [
            {
                "id": 10,
                "episode_count": 2,
                "playlist_id": "missing",
                "episodes": [],
                "episodes_fetched": False,
            }
        ],
    }
    kept = preserve_previous_episodes(previous, record)
    assert [ep["id"] for ep in kept["seasons"][0]["episodes"]] == [100, 101]
    assert kept["episode_count"] == 2
    assert kept["seasons"][0]["episodes_fetched"] is False


def test_queue_catalog_gaps_flags_missing_episodes_and_artwork():
    state = empty_state()
    existing = {
        7: {
            "id": 7,
            "type": "SERIES",
            "title_ar": "عمل",
            "episode_count": 4,
            "artwork": {"poster": "p", "logo": "l"},
            "seasons": [{"id": 1, "episodes": [{"id": 1}]}],
        }
    }
    queued = queue_catalog_gaps(state, existing, now="2026-12-01T00:00:00Z")
    assert queued == [7]
    assert 7 in state["pending_index_ids"]
    assert state["gap_attempts"]["7"] == "2026-12-01T00:00:00Z"


def test_queue_catalog_gaps_respects_seven_day_cooldown():
    state = empty_state()
    existing = {
        7: {
            "id": 7,
            "type": "SERIES",
            "title_ar": "عمل",
            "episode_count": 4,
            "artwork": {"poster": "p", "logo": "l"},
            "seasons": [{"id": 1, "episodes": [{"id": 1}]}],
        }
    }
    first = queue_catalog_gaps(state, existing, now="2026-12-01T00:00:00Z")
    assert first == [7]
    state["pending_index_ids"] = []
    state["titles"] = {"7": {"id": 7, "indexed": True}}
    skipped = queue_catalog_gaps(state, existing, now="2026-12-05T00:00:00Z")
    assert skipped == []
    assert 7 not in state["pending_index_ids"]
    retried = queue_catalog_gaps(state, existing, now="2026-12-08T00:00:00Z")
    assert retried == [7]
    filled = {
        7: {
            "id": 7,
            "type": "MOVIE",
            "title_ar": "عمل",
            "artwork": {"poster": "p", "logo": "l"},
        }
    }
    cleared = queue_catalog_gaps(state, filled, now="2026-12-20T00:00:00Z")
    assert cleared == []
    assert "7" not in state["gap_attempts"]


def test_preserve_previous_tmdb_when_reindexing_without_client():
    previous = {
        "id": 9,
        "tmdb_id": 550,
        "tmdb": {"tmdb_id": 550, "matched": True, "tmdb_url": "https://www.themoviedb.org/movie/550"},
    }
    record = {"id": 9, "title_ar": "فيلم"}
    kept = preserve_previous_tmdb(previous, record)
    assert kept["tmdb_id"] == 550
    assert kept["tmdb"]["matched"] is True


def test_resolve_pending_stops_after_attempt_limit(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = load_settings(mode="backfill", max_titles=10, root=tmp_path, workers=1, pause=0)
    indexer = Indexer(settings, client=DailyFakeClient())
    calls = {"n": 0}

    class FailingAPI:
        def resolve_ids(self, batch, language="AR"):
            calls["n"] += 1
            raise RuntimeError("upstream blocked")

    indexer.api = FailingAPI()
    state = empty_state()
    state["pending_resolve_ids"] = [11, 12]
    resolved = indexer.resolve_pending(state, budget=None)
    assert resolved == 0
    assert calls["n"] == MAX_RESOLVE_ATTEMPTS
    assert state["pending_resolve_ids"] == [11, 12]
    assert state["discovery_complete"] is False


def test_resolve_pending_marks_400_ids_unavailable_and_keeps_good_ids(tmp_path: Path):
    from test_resolve import Batch400Client

    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = load_settings(mode="daily", max_titles=10, root=tmp_path, workers=1, pause=0)
    indexer = Indexer(settings, client=DailyFakeClient())
    indexer.api = ShahidAPI(Batch400Client({234985}))
    state = empty_state()
    state["pending_resolve_ids"] = [20, 234985, 22]
    resolved = indexer.resolve_pending(state, budget=None)
    assert resolved == 3
    assert state["resolved_ids"]["20"] == 955713
    assert state["resolved_ids"]["22"] == 955713
    assert state["resolved_ids"]["234985"] == 0
    assert "234985" in state["unavailable_attempts"]
    assert 234985 not in state["pending_resolve_ids"]
    assert state["discovery_complete"] is True
    saved = load_state(data_dir / "state.json")
    assert saved["unavailable_attempts"]["234985"]
    assert 234985 in indexer.marked_unavailable_ids


def test_resolve_pending_does_not_retry_http_403_in_same_run(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = load_settings(mode="backfill", max_titles=10, root=tmp_path, workers=1, pause=0)
    indexer = Indexer(settings, client=DailyFakeClient())
    calls = {"n": 0}

    class ForbiddenAPI:
        def resolve_ids_with_status(self, batch, language="AR"):
            calls["n"] += 1
            raise HttpError("https://example.test/ids", 403, "forbidden")

    indexer.api = ForbiddenAPI()
    state = empty_state()
    state["pending_resolve_ids"] = [11, 12]
    resolved = indexer.resolve_pending(state, budget=None)
    assert resolved == 0
    assert calls["n"] == 1
    assert state["pending_resolve_ids"] == [11, 12]
    assert state["discovery_complete"] is False


def test_time_budget_stop_saves_pending_state(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    settings = load_settings(
        mode="backfill",
        max_titles=10,
        root=tmp_path,
        workers=1,
        pause=0,
        time_budget_minutes=75,
    )
    indexer = Indexer(settings, client=DailyFakeClient())
    indexer._deadline = time.monotonic() - 1
    state = empty_state()
    state["pending_resolve_ids"] = [11, 12, 13]
    resolved = indexer.resolve_pending(state, budget=None)
    assert resolved == 0
    saved = load_state(data_dir / "state.json")
    assert saved["pending_resolve_ids"] == [11, 12, 13]
    assert saved["discovery_complete"] is False
    assert indexer.time_budget_hit is True

    state["pending_index_ids"] = [1020654]
    state["titles"] = {
        "1020654": {
            "id": 1020654,
            "type": "MOVIE",
            "title": "Spider-Man: Homecoming",
            "source_ids": [1020654],
            "indexed": False,
        }
    }
    indexed = indexer.index_pending(state, {}, limit=10)
    assert indexed == []
    saved = load_state(data_dir / "state.json")
    assert saved["pending_index_ids"] == [1020654]


def test_index_pending_preserves_tmdb_without_client(tmp_path: Path):
    data_dir = tmp_path / "data"
    titles_dir = data_dir / "titles"
    titles_dir.mkdir(parents=True)
    previous = {
        "id": 1020654,
        "type": "MOVIE",
        "title_ar": "Spider-Man: Homecoming",
        "title_en": "Spider-Man: Homecoming",
        "available": True,
        "artwork": {"poster": "p", "logo": "l", "backdrop": "b"},
        "seasons": [],
        "tmdb_id": 315635,
        "tmdb": {
            "tmdb_id": 315635,
            "matched": True,
            "tmdb_url": "https://www.themoviedb.org/movie/315635",
        },
        "first_seen": "2026-12-01T00:00:00Z",
    }
    (titles_dir / "1020654.json").write_text(
        __import__("json").dumps(previous, ensure_ascii=False),
        encoding="utf-8",
    )
    settings = load_settings(mode="backfill", max_titles=1, root=tmp_path, workers=1, pause=0, tmdb=False)
    indexer = Indexer(settings, client=DailyFakeClient())
    assert indexer.tmdb is None
    state = empty_state()
    state["pending_index_ids"] = [1020654]
    state["titles"] = {
        "1020654": {
            "id": 1020654,
            "type": "MOVIE",
            "title": "Spider-Man: Homecoming",
            "source_ids": [1020654],
            "indexed": False,
        }
    }
    existing = {1020654: previous}
    indexer.index_pending(state, existing, limit=1)
    updated = __import__("json").loads((titles_dir / "1020654.json").read_text(encoding="utf-8"))
    assert updated["tmdb_id"] == 315635
    assert updated["tmdb"]["matched"] is True


class DailyFakeClient:
    def __init__(self):
        self.playlist_calls = []

    def get_text(self, url, headers=None):
        if url.endswith("sitemap.xml"):
            return """<?xml version="1.0" encoding="UTF-8"?>
            <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
              <sitemap><loc>https://shahid.mbc.net/sitemap-movies.xml</loc></sitemap>
              <sitemap><loc>https://shahid.mbc.net/sitemap-series-episodes-0.xml</loc></sitemap>
              <sitemap><loc>https://shahid.mbc.net/sitemap-shows-episodes-0.xml</loc></sitemap>
              <sitemap><loc>https://shahid.mbc.net/sitemap-series-clips.xml</loc></sitemap>
              <sitemap><loc>https://shahid.mbc.net/sitemap-shows-clips.xml</loc></sitemap>
              <sitemap><loc>https://shahid.mbc.net/sitemap-en-movies.xml</loc></sitemap>
              <sitemap><loc>https://shahid.mbc.net/sitemap-livestream.xml</loc></sitemap>
              <sitemap><loc>https://shahid.mbc.net/sitemap-series-episodes-1.xml</loc></sitemap>
            </sitemapindex>"""
        if "movies" in url:
            return """<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
              <url><loc>https://shahid.mbc.net/ar/movies/x/id-1020654</loc><lastmod>2026-12-01</lastmod></url>
            </urlset>"""
        if "series-episodes" in url:
            return """<?xml version="1.0" encoding="UTF-8"?>
            <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
              <url><loc>https://shahid.mbc.net/ar/player/episodes/x/id-20</loc><lastmod>2026-12-01</lastmod></url>
              <url><loc>https://shahid.mbc.net/ar/player/episodes/x/id-22</loc><lastmod>2026-12-27</lastmod></url>
            </urlset>"""
        return """<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"></urlset>"""

    def get_json(self, url, headers=None):
        if "product/id" in url and "1020654" in url:
            return {
                "productModel": {
                    "id": 1020654,
                    "productType": "MOVIE",
                    "title": "Spider-Man: Homecoming",
                    "available": True,
                }
            }
        if "product/ids" in url:
            return {
                "productList": {
                    "products": [
                        {
                            "id": 22,
                            "productType": "ASSET",
                            "show": {
                                "id": 955713,
                                "title": "بنات الثانوي",
                                "productSubType": "SERIES",
                            },
                        }
                    ]
                }
            }
        if "playableAsset" in url and "showId" in url:
            return {
                "productModel": {
                    "show": {
                        "id": 955713,
                        "title": "بنات الثانوي",
                        "productSubType": "SERIES",
                        "available": True,
                        "seasons": [{"id": 955715, "seasonNumber": "1", "title": "الموسم 1"}],
                    }
                }
            }
        if "playableAsset" in url and "seasonId" in url:
            return {
                "productModel": {
                    "show": {
                        "id": 955713,
                        "season": {
                            "id": 955715,
                            "numberOfEpisodes": 2,
                            "playlists": [{"id": "pl-1", "type": "EPISODE", "count": 2}],
                        },
                    }
                }
            }
        if "product/playlist" in url:
            self.playlist_calls.append(url)
            return {
                "productList": {
                    "products": [
                        {"id": 20, "title": "الحلقة 1", "number": 1, "available": True},
                        {"id": 22, "title": "الحلقة 2", "number": 2, "available": True},
                    ],
                    "hasMore": False,
                }
            }
        return {}


def test_daily_mode_indexes_new_episode_for_existing_series(tmp_path: Path):
    data_dir = tmp_path / "data"
    docs_dir = tmp_path / "docs" / "data"
    titles_dir = data_dir / "titles"
    titles_dir.mkdir(parents=True)
    (tmp_path / "docs").mkdir()
    previous = {
        "id": 955713,
        "type": "SERIES",
        "title_ar": "بنات الثانوي",
        "title_en": "Banat Al Thanawi",
        "available": True,
        "season_count": 1,
        "episode_count": 1,
        "artwork": {"poster": "p", "logo": "l", "backdrop": "b"},
        "seasons": [
            {
                "id": 955715,
                "season_number": "1",
                "episode_count": 1,
                "playlist_id": "pl-1",
                "episodes": [{"id": 20, "number": 1, "title_ar": "الحلقة 1", "available": True}],
            }
        ],
        "first_seen": "2026-12-01T00:00:00Z",
    }
    (titles_dir / "955713.json").write_text(
        __import__("json").dumps(previous, ensure_ascii=False),
        encoding="utf-8",
    )
    state = empty_state()
    state["discovery_complete"] = True
    state["sitemap_movie_ids"] = [1020654]
    state["sitemap_episode_ids"] = [20]
    state["sitemap_clip_ids"] = []
    state["resolved_ids"] = {"1020654": 1020654, "20": 955713}
    state["titles"] = {
        "955713": {
            "id": 955713,
            "type": "SERIES",
            "title": "بنات الثانوي",
            "source_ids": [20],
            "indexed": True,
        },
        "1020654": {
            "id": 1020654,
            "type": "MOVIE",
            "title": "Spider-Man: Homecoming",
            "source_ids": [1020654],
            "indexed": True,
        },
    }
    (data_dir / "state.json").write_text(__import__("json").dumps(state), encoding="utf-8")
    settings = load_settings(mode="daily", max_titles=10, root=tmp_path, workers=1, pause=0)
    indexer = Indexer(settings, client=DailyFakeClient())
    result = indexer.run()
    updated = __import__("json").loads((titles_dir / "955713.json").read_text(encoding="utf-8"))
    episode_ids = [ep["id"] for season in updated["seasons"] for ep in season["episodes"]]
    assert 22 in episode_ids
    assert result["indexed_titles"] >= 1
    recent = __import__("json").loads((data_dir / "recent.json").read_text(encoding="utf-8"))
    assert any(item.get("kind") == "episode" and item.get("episode_id") == 22 for item in recent["items"])


def test_match_catalog_tmdb_skips_fresh_cache_and_matches_pending(tmp_path: Path):
    data_dir = tmp_path / "data"
    titles_dir = data_dir / "titles"
    titles_dir.mkdir(parents=True)
    settings = load_settings(mode="daily", max_titles=10, root=tmp_path, workers=1, pause=0, tmdb=False)
    indexer = Indexer(settings, client=DailyFakeClient())

    class CountingTmdb:
        def __init__(self):
            self.searches = 0

        def search(self, media_type, query, year, language):
            self.searches += 1
            return [
                {
                    "id": 315635,
                    "title": "Spider-Man: Homecoming",
                    "original_title": "Spider-Man: Homecoming",
                    "release_date": "2017-07-05",
                    "poster_path": "/poster.jpg",
                }
            ]

        def details(self, media_type, tmdb_id, language="ar-SA", append_images=False):
            payload = {"id": tmdb_id, "overview": "وصف", "poster_path": "/ar.jpg", "title": "سبايدرمان"}
            if append_images:
                payload["images"] = {"posters": [{"iso_639_1": "ar", "file_path": "/ar.jpg"}]}
            return payload

        def images(self, media_type, tmdb_id):
            return {"posters": [{"iso_639_1": "ar", "file_path": "/ar.jpg"}]}

    fake = CountingTmdb()
    indexer.tmdb = fake
    fresh = {
        "id": 1,
        "type": "MOVIE",
        "title_ar": "سبايدرمان: العودة للوطن",
        "title_en": "Spider-Man: Homecoming",
        "year": 2017,
        "available": True,
        "tmdb_id": 315635,
        "tmdb": {
            "tmdb_id": 315635,
            "matched": True,
            "missing_arabic_title": False,
            "poster_check": "images-v1",
            "checked_at": "2099-01-01T00:00:00Z",
        },
    }
    pending = {
        "id": 2,
        "type": "MOVIE",
        "title_ar": "سبايدرمان: العودة للوطن",
        "title_en": "Spider-Man: Homecoming",
        "year": 2017,
        "available": True,
    }
    existing = {1: fresh, 2: pending}
    checked = indexer.match_catalog_tmdb(empty_state(), existing)
    assert checked == 1
    assert fake.searches >= 1
    saved = __import__("json").loads((titles_dir / "2.json").read_text(encoding="utf-8"))
    assert saved["tmdb"]["matched"] is True
    assert saved["tmdb"]["missing_arabic_title"] is False
    assert saved["tmdb"]["missing_arabic_poster"] is False
    assert saved["tmdb"]["poster_check"] == "images-v1"
    assert saved["tmdb"]["checked_at"]
    assert existing[1]["tmdb"]["checked_at"] == "2099-01-01T00:00:00Z"


def test_match_catalog_tmdb_rechecks_stale_arabic_poster_without_search(tmp_path: Path):
    data_dir = tmp_path / "data"
    titles_dir = data_dir / "titles"
    titles_dir.mkdir(parents=True)
    settings = load_settings(mode="daily", max_titles=10, root=tmp_path, workers=1, pause=0, tmdb=False)
    indexer = Indexer(settings, client=DailyFakeClient())

    class PosterOnlyTmdb:
        def __init__(self):
            self.searches = 0
            self.images_calls = 0

        def search(self, media_type, query, year, language):
            self.searches += 1
            return []

        def details(self, media_type, tmdb_id, language="ar-SA", append_images=False):
            raise AssertionError("poster recheck should not fetch details")

        def images(self, media_type, tmdb_id):
            self.images_calls += 1
            return {"posters": [{"iso_639_1": "en", "file_path": "/en.jpg"}]}

    fake = PosterOnlyTmdb()
    indexer.tmdb = fake
    stale = {
        "id": 3,
        "type": "MOVIE",
        "title_ar": "سبايدرمان: العودة للوطن",
        "title_en": "Spider-Man: Homecoming",
        "year": 2017,
        "available": True,
        "tmdb_id": 315635,
        "tmdb": {
            "tmdb_id": 315635,
            "media_type": "movie",
            "matched": True,
            "missing_arabic_title": False,
            "missing_arabic_poster": False,
            "checked_at": "2099-01-01T00:00:00Z",
        },
    }
    existing = {3: stale}
    checked = indexer.match_catalog_tmdb(empty_state(), existing)
    assert checked == 1
    assert fake.searches == 0
    assert fake.images_calls == 1
    saved = __import__("json").loads((titles_dir / "3.json").read_text(encoding="utf-8"))
    assert saved["tmdb"]["missing_arabic_poster"] is True
    assert saved["tmdb"]["poster_check"] == "images-v1"
    assert saved["tmdb"]["checked_at"] == "2099-01-01T00:00:00Z"

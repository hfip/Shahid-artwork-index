from pathlib import Path

from shahid_index.config import load_settings
from shahid_index.pipeline import Indexer, preserve_previous_episodes, queue_catalog_gaps
from shahid_index.state import empty_state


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
    queued = queue_catalog_gaps(state, existing)
    assert queued == [7]
    assert 7 in state["pending_index_ids"]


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

from shahid_index.api import ShahidAPI, episode_playlist_candidates, episode_playlist_id, parent_from_product
from shahid_index.http_client import HttpError
from shahid_index.metadata import fetch_show


class FakeClient:
    def __init__(self):
        self.calls = []

    def get_json(self, url, headers=None):
        self.calls.append(url)
        if "product/ids" in url:
            return {
                "productList": {
                    "products": [
                        {
                            "id": 959736,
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
        if "product/id" in url and "959536" in url:
            return {
                "productModel": {
                    "id": 959536,
                    "productType": "ASSET",
                    "show": {
                        "id": 955713,
                        "title": "بنات الثانوي",
                        "productSubType": "SERIES",
                    },
                }
            }
        if "product/id" in url and "1020654" in url:
            return {
                "productModel": {
                    "id": 1020654,
                    "productType": "MOVIE",
                    "title": "Spider-Man: Homecoming",
                    "available": True,
                }
            }
        return {}


def test_batch_resolve_retries_dropped_ids_individually():
    api = ShahidAPI(FakeClient())
    found = api.resolve_ids([959736, 959536], language="AR")
    assert set(found) == {959736, 959536}
    parent = parent_from_product(found[959536])
    assert parent["id"] == 955713
    assert parent["type"] == "SERIES"


def test_playlist_404_returns_empty_list():
    class MissingPlaylistClient:
        def get_json(self, url, headers=None):
            raise HttpError(url, 404, "Product not found")

    api = ShahidAPI(MissingPlaylistClient())
    assert api.playlist_page("missing", language="AR") == {}
    assert api.iter_playlist("missing", language="AR") == []


def test_parent_from_movie_product():
    parent = parent_from_product(
        {"id": 1020654, "productType": "MOVIE", "title": "Spider-Man: Homecoming"}
    )
    assert parent["type"] == "MOVIE"
    assert parent["id"] == 1020654
    assert parent_from_product({"productType": "MOVIE", "title": "بدون رقم"}) is None


def test_episode_playlist_prefers_nonzero_count_and_falls_back():
    payload = {
        "show": {
            "season": {
                "playlists": [
                    {"id": "empty", "type": "EPISODE", "count": 0},
                    {"id": "full", "type": "EPISODE", "count": 78},
                    {"id": "clips", "type": "CLIP", "count": 4},
                ]
            }
        }
    }
    assert episode_playlist_candidates(payload) == ["full", "empty"]
    assert episode_playlist_id(payload) == "full"


def test_parent_from_episode_season_fields():
    parent = parent_from_product(
        {
            "id": 49924016651708,
            "productType": "ASSET",
            "productSubType": "EPISODE",
            "show": None,
            "season": {"id": 55, "showId": 49924016628216, "title": "Galaxy Unpacked"},
        }
    )
    assert parent["id"] == 49924016628216
    assert parent["type"] == "SERIES"


class PlaylistFallbackAPI:
    def playable_show(self, show_id, language="AR"):
        return {
            "show": {
                "id": show_id,
                "title": "عائلة مش-مش" if language == "AR" else "Orange Moo-Cow",
                "productSubType": "SERIES",
                "available": True,
                "seasons": [{"id": 1, "seasonNumber": "1", "title": "الموسم 1"}],
            }
        }

    def playable_season(self, season_id, language="AR"):
        return {
            "show": {
                "id": 49922653565297,
                "season": {
                    "id": season_id,
                    "numberOfEpisodes": 2,
                    "playlists": [
                        {"id": "empty-list", "type": "EPISODE", "count": 0},
                        {"id": "full-list", "type": "EPISODE", "count": 2},
                    ],
                },
            }
        }

    def iter_playlist(self, playlist_id, language="AR"):
        if playlist_id == "empty-list":
            return []
        if playlist_id == "full-list":
            return [
                {"id": 11, "title": "الحلقة 1", "number": 1, "available": True},
                {"id": 12, "title": "الحلقة 2", "number": 2, "available": True},
            ]
        raise HttpError("playlist", 404, "missing")


def test_fetch_show_falls_back_when_first_playlist_is_empty():
    record = fetch_show(PlaylistFallbackAPI(), 49922653565297, with_episodes=True)
    assert record["episode_count"] == 2
    assert len(record["seasons"][0]["episodes"]) == 2
    assert record["seasons"][0]["playlist_id"] == "full-list"


class EmptyPlaylistAPI(PlaylistFallbackAPI):
    def playable_season(self, season_id, language="AR"):
        payload = super().playable_season(season_id, language=language)
        payload["show"]["season"]["playlists"] = [
            {"id": "missing", "type": "EPISODE", "count": 0},
        ]
        payload["show"]["season"]["numberOfEpisodes"] = 6
        return payload

    def iter_playlist(self, playlist_id, language="AR"):
        return []


def test_fetch_show_keeps_declared_count_when_playlists_404():
    record = fetch_show(EmptyPlaylistAPI(), 49922553010801, with_episodes=True)
    assert record["seasons"][0]["episodes"] == []
    assert record["seasons"][0]["episode_count"] == 6
    assert record["episode_count"] == 6

from shahid_index.api import ShahidAPI, parent_from_product
from shahid_index.http_client import HttpError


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

from __future__ import annotations

import json
import urllib.parse
from typing import Any

from shahid_index.config import API_BASE, BATCH_SIZE, COUNTRY, PERMANENT_HTTP_STATUSES, PLAYLIST_PAGE_SIZE
from shahid_index.http_client import HttpClient, HttpError


def encode_request(payload: dict[str, Any]) -> str:
    return urllib.parse.quote(json.dumps(payload, separators=(",", ":"), ensure_ascii=False))


def api_url(path: str, payload: dict[str, Any], country: str = COUNTRY) -> str:
    return f"{API_BASE}{path}?request={encode_request(payload)}&country={country}"


class ShahidAPI:
    def __init__(self, client: HttpClient, country: str = COUNTRY):
        self.client = client
        self.country = country

    def _headers(self, language: str) -> dict[str, str]:
        return {"language": language.upper(), "Accept": "application/json"}

    def get(self, path: str, payload: dict[str, Any], language: str = "AR") -> dict[str, Any]:
        data = self.client.get_json(api_url(path, payload, self.country), headers=self._headers(language))
        if not isinstance(data, dict):
            return {}
        return data

    def product_id(self, product_id: int, language: str = "AR") -> dict[str, Any] | None:
        model, _unavailable = self.lookup_product_id(product_id, language=language)
        return model

    def lookup_product_id(
        self, product_id: int, language: str = "AR"
    ) -> tuple[dict[str, Any] | None, bool]:
        """Return `(model, permanently_unavailable)` for a single product id."""
        try:
            data = self.get("product/id", {"id": int(product_id)}, language=language)
        except HttpError as exc:
            if exc.status in PERMANENT_HTTP_STATUSES:
                return None, True
            raise
        model = data.get("productModel")
        return (model if isinstance(model, dict) else None), False

    def product_ids(self, ids: list[int], language: str = "AR") -> list[dict[str, Any]]:
        if not ids:
            return []
        payload = {"ids": {"ids": [int(i) for i in ids]}, "pageSize": BATCH_SIZE}
        data = self.get("product/ids", payload, language=language)
        product_list = data.get("productList") if isinstance(data.get("productList"), dict) else {}
        products = product_list.get("products") or []
        return [item for item in products if isinstance(item, dict)]

    def resolve_ids(self, ids: list[int], language: str = "AR") -> dict[int, dict[str, Any]]:
        """Resolve a batch and individually retry silently dropped ids."""
        found, _unavailable = self.resolve_ids_with_status(ids, language=language)
        return found

    def resolve_ids_with_status(
        self, ids: list[int], language: str = "AR"
    ) -> tuple[dict[int, dict[str, Any]], list[int]]:
        """Resolve ids, bisecting HTTP 400/404 batches so good ids still succeed."""
        wanted = [int(i) for i in ids][:BATCH_SIZE]
        return self._resolve_batch(wanted, language=language)

    def _resolve_batch(
        self, wanted: list[int], language: str = "AR"
    ) -> tuple[dict[int, dict[str, Any]], list[int]]:
        if not wanted:
            return {}, []
        try:
            products = self.product_ids(wanted, language=language)
        except HttpError as exc:
            if exc.status not in PERMANENT_HTTP_STATUSES:
                raise
            if len(wanted) == 1:
                return {}, [wanted[0]]
            mid = max(1, len(wanted) // 2)
            left_found, left_bad = self._resolve_batch(wanted[:mid], language=language)
            right_found, right_bad = self._resolve_batch(wanted[mid:], language=language)
            found = dict(left_found)
            found.update(right_found)
            return found, left_bad + right_bad

        found: dict[int, dict[str, Any]] = {}
        for product in products:
            pid = product.get("id")
            if pid is not None:
                found[int(pid)] = product
        unavailable: list[int] = []
        for pid in wanted:
            if pid in found:
                continue
            product, permanent = self.lookup_product_id(pid, language=language)
            if product:
                found[pid] = product
            elif permanent:
                unavailable.append(pid)
        return found, unavailable

    def parent_for_product(self, product: dict[str, Any], language: str = "AR") -> dict[str, Any] | None:
        """Resolve a catalog title, including episode payloads that omit `show`."""
        parent = parent_from_product(product)
        if parent:
            return parent
        season_id = season_id_from_product(product)
        if season_id is None:
            return None
        season_model = self.playable_season(season_id, language=language)
        if not season_model:
            return None
        show = season_model.get("show") if isinstance(season_model.get("show"), dict) else season_model
        if not isinstance(show, dict) or show.get("id") is None:
            season = show.get("season") if isinstance(show.get("season"), dict) else {}
            show_item = season.get("showItem") if isinstance(season.get("showItem"), dict) else None
            if show_item and show_item.get("id") is not None:
                return _parent_stub(
                    int(show_item["id"]),
                    _media_type_from_show(show_item),
                    show_item.get("title"),
                    show_item.get("available", product.get("available", True)),
                )
            return None
        return _parent_stub(
            int(show["id"]),
            _media_type_from_show(show),
            show.get("title"),
            show.get("available", product.get("available", True)),
        )

    def playable_show(self, show_id: int, language: str = "AR") -> dict[str, Any] | None:
        try:
            data = self.get("playableAsset", {"showId": int(show_id)}, language=language)
        except HttpError as exc:
            if exc.status in {400, 404}:
                return None
            raise
        model = data.get("productModel")
        return model if isinstance(model, dict) else None

    def playable_season(self, season_id: int, language: str = "AR") -> dict[str, Any] | None:
        try:
            data = self.get("playableAsset", {"seasonId": int(season_id)}, language=language)
        except HttpError as exc:
            if exc.status in {400, 404}:
                return None
            raise
        model = data.get("productModel")
        return model if isinstance(model, dict) else None

    def playlist_page(
        self, playlist_id: str, page_number: int = 0, language: str = "AR"
    ) -> dict[str, Any]:
        payload = {
            "pageNumber": int(page_number),
            "pageSize": PLAYLIST_PAGE_SIZE,
            "playListId": str(playlist_id),
        }
        try:
            data = self.get("product/playlist", payload, language=language)
        except HttpError as exc:
            if exc.status in {400, 404}:
                return {}
            raise
        product_list = data.get("productList")
        return product_list if isinstance(product_list, dict) else {}

    def iter_playlist(self, playlist_id: str, language: str = "AR") -> list[dict[str, Any]]:
        episodes: list[dict[str, Any]] = []
        page = 0
        seen: set[int] = set()
        while True:
            product_list = self.playlist_page(playlist_id, page_number=page, language=language)
            products = product_list.get("products") or []
            new_count = 0
            for item in products:
                if not isinstance(item, dict):
                    continue
                eid = item.get("id")
                if eid is None:
                    continue
                eid = int(eid)
                if eid in seen:
                    continue
                seen.add(eid)
                episodes.append(item)
                new_count += 1
            has_more = bool(product_list.get("hasMore"))
            if not has_more or new_count == 0:
                break
            page += 1
            if page > 400:
                break
        return episodes


def _playlist_count(item: dict[str, Any]) -> int:
    try:
        return int(item.get("count") or 0)
    except (TypeError, ValueError):
        return 0


def episode_playlist_candidates(season_payload: dict[str, Any] | None) -> list[str]:
    """Return EPISODE playlist ids, preferring lists that report episodes."""
    if not season_payload:
        return []
    show = season_payload.get("show") if isinstance(season_payload.get("show"), dict) else {}
    season = show.get("season") if isinstance(show.get("season"), dict) else {}
    playlists = season.get("playlists") or season_payload.get("playlists") or []
    ranked: list[tuple[int, int, int, str]] = []
    seen: set[str] = set()
    for index, item in enumerate(playlists):
        if not isinstance(item, dict):
            continue
        if item.get("type") != "EPISODE":
            continue
        pid = item.get("id")
        if not pid:
            continue
        key = str(pid)
        if key in seen:
            continue
        seen.add(key)
        count = _playlist_count(item)
        typed = 1 if item.get("playlistType") else 0
        # Higher count first, then untyped lists, then original order.
        ranked.append((-count, typed, index, key))
    ranked.sort()
    return [item[3] for item in ranked]


def episode_playlist_id(season_payload: dict[str, Any] | None) -> str | None:
    candidates = episode_playlist_candidates(season_payload)
    return candidates[0] if candidates else None


def _media_type_from_show(show: dict[str, Any], fallback: str = "SERIES") -> str:
    subtype = str(show.get("productSubType") or show.get("showType") or fallback).upper()
    return "PROGRAM" if subtype == "PROGRAM" else "SERIES"


def _parent_stub(show_id: int, media_type: str, title: Any, available: Any) -> dict[str, Any]:
    return {
        "id": int(show_id),
        "type": media_type,
        "title": title,
        "available": available,
    }


def parent_from_product(product: dict[str, Any]) -> dict[str, Any] | None:
    """Return a discovered title stub from a product/ids or product/id payload."""
    if not product:
        return None
    product_type = str(product.get("productType") or "").upper()
    product_id = product.get("id")
    if product_id is not None and (
        product_type == "MOVIE"
        or (not product.get("show") and product_type in {"", "MOVIE"} and product.get("duration") is not None)
    ):
        return {
            "id": int(product_id),
            "type": "MOVIE",
            "title": product.get("title"),
            "available": product.get("available", True),
        }
    show = product.get("show") if isinstance(product.get("show"), dict) else None
    if show and show.get("id") is not None:
        return _parent_stub(
            int(show["id"]),
            _media_type_from_show(show),
            show.get("title"),
            show.get("available", product.get("available", True)),
        )
    season = product.get("season") if isinstance(product.get("season"), dict) else None
    if season:
        nested_show = season.get("show") if isinstance(season.get("show"), dict) else None
        if nested_show is None and isinstance(season.get("showItem"), dict):
            nested_show = season.get("showItem")
        show_id = None
        if nested_show and nested_show.get("id") is not None:
            show_id = nested_show.get("id")
            return _parent_stub(
                int(show_id),
                _media_type_from_show(nested_show),
                nested_show.get("title") or season.get("title"),
                nested_show.get("available", product.get("available", True)),
            )
        for key in ("showId", "seriesId", "programId"):
            if season.get(key) is not None:
                media_type = "PROGRAM" if key == "programId" else "SERIES"
                return _parent_stub(
                    int(season[key]),
                    media_type,
                    season.get("title") or product.get("title"),
                    product.get("available", True),
                )
    for key, media_type in (("showId", "SERIES"), ("seriesId", "SERIES"), ("programId", "PROGRAM")):
        if product.get(key) is not None:
            return _parent_stub(
                int(product[key]),
                media_type,
                product.get("title"),
                product.get("available", True),
            )
    return None


def season_id_from_product(product: dict[str, Any] | None) -> int | None:
    if not product:
        return None
    season = product.get("season") if isinstance(product.get("season"), dict) else None
    if season and season.get("id") is not None:
        try:
            return int(season["id"])
        except (TypeError, ValueError):
            return None
    if product.get("seasonId") is not None:
        try:
            return int(product["seasonId"])
        except (TypeError, ValueError):
            return None
    return None

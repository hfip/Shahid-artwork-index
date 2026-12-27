from __future__ import annotations

import json
import urllib.parse
from typing import Any

from shahid_index.config import API_BASE, BATCH_SIZE, COUNTRY, PLAYLIST_PAGE_SIZE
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
        try:
            data = self.get("product/id", {"id": int(product_id)}, language=language)
        except HttpError as exc:
            if exc.status in {400, 404}:
                return None
            raise
        model = data.get("productModel")
        return model if isinstance(model, dict) else None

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
        wanted = [int(i) for i in ids]
        found: dict[int, dict[str, Any]] = {}
        if wanted:
            for product in self.product_ids(wanted[:BATCH_SIZE], language=language):
                pid = product.get("id")
                if pid is not None:
                    found[int(pid)] = product
        missing = [pid for pid in wanted if pid not in found]
        for pid in missing:
            product = self.product_id(pid, language=language)
            if product:
                found[pid] = product
        return found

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


def episode_playlist_id(season_payload: dict[str, Any] | None) -> str | None:
    if not season_payload:
        return None
    show = season_payload.get("show") if isinstance(season_payload.get("show"), dict) else {}
    season = show.get("season") if isinstance(show.get("season"), dict) else {}
    playlists = season.get("playlists") or season_payload.get("playlists") or []
    fallback = None
    for item in playlists:
        if not isinstance(item, dict):
            continue
        if item.get("type") != "EPISODE":
            continue
        playlist_type = item.get("playlistType")
        pid = item.get("id")
        if not pid:
            continue
        if not playlist_type:
            return str(pid)
        if fallback is None:
            fallback = str(pid)
    return fallback


def parent_from_product(product: dict[str, Any]) -> dict[str, Any] | None:
    """Return a discovered title stub from a product/ids or product/id payload."""
    if not product:
        return None
    product_type = str(product.get("productType") or "").upper()
    if product_type == "MOVIE" or (not product.get("show") and product.get("id") and product_type in {"", "MOVIE"}):
        if product_type == "MOVIE" or product.get("duration") is not None:
            return {
                "id": int(product["id"]),
                "type": "MOVIE",
                "title": product.get("title"),
                "available": product.get("available", True),
            }
    show = product.get("show") if isinstance(product.get("show"), dict) else None
    if show and show.get("id") is not None:
        subtype = str(show.get("productSubType") or show.get("showType") or "SERIES").upper()
        media_type = "PROGRAM" if subtype == "PROGRAM" else "SERIES"
        return {
            "id": int(show["id"]),
            "type": media_type,
            "title": show.get("title"),
            "available": show.get("available", product.get("available", True)),
        }
    if product_type == "MOVIE" and product.get("id") is not None:
        return {
            "id": int(product["id"]),
            "type": "MOVIE",
            "title": product.get("title"),
            "available": product.get("available", True),
        }
    return None

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit, urlunsplit


def normalize_image_url(url: str | None, *, png: bool = False) -> str | None:
    """أزل قوالب {height}/{width}/{croppingPoint} وأعد رابطاً مباشراً عالي الدقة."""
    if not url or not isinstance(url, str):
        return None
    raw = url.strip()
    if not raw:
        return None
    parts = urlsplit(raw)
    if not parts.scheme or not parts.netloc:
        return None
    clean = urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))
    if png:
        return f"{clean}?type=png"
    return clean


def logo_png_url(url: str | None) -> str | None:
    return normalize_image_url(url, png=True)


def _first_url(*candidates: Any) -> str | None:
    for value in candidates:
        if isinstance(value, str) and value.strip():
            return value
        if isinstance(value, dict):
            nested = value.get("url") or value.get("thumbnailImage")
            if isinstance(nested, str) and nested.strip():
                return nested
    return None


def extract_artwork(payload: dict[str, Any] | None, *, is_movie: bool = False) -> dict[str, str | None]:
    """استخرج البوستر والشعار والخلفية من حمولة فيلم أو عمل."""
    payload = payload or {}
    image = payload.get("image") if isinstance(payload.get("image"), dict) else {}
    season = payload.get("season") if isinstance(payload.get("season"), dict) else {}
    season_image = season.get("image") if isinstance(season.get("image"), dict) else {}

    poster_raw = _first_url(
        payload.get("posterImage"),
        image.get("posterImage"),
        season.get("posterImage"),
        season_image.get("posterImage"),
    )
    logo_raw = _first_url(
        payload.get("logoTitleImage"),
        season.get("logoTitleImage"),
    )
    backdrop_raw = _first_url(
        image.get("heroSliderImage"),
        season_image.get("heroSliderImage"),
        payload.get("heroSliderImage"),
        image.get("thumbnailImage"),
        payload.get("thumbnailImage"),
        payload.get("mainImage"),
        season_image.get("thumbnailImage"),
        image.get("landscapeClean"),
    )
    thumbnail_raw = _first_url(
        image.get("thumbnailImage"),
        payload.get("thumbnailImage"),
        season_image.get("thumbnailImage"),
    )
    landscape_raw = _first_url(image.get("landscapeClean"), season_image.get("landscapeClean"))
    poster_clean_raw = _first_url(image.get("posterClean"), season_image.get("posterClean"))

    poster = normalize_image_url(poster_raw)
    logo = normalize_image_url(logo_raw)
    backdrop = normalize_image_url(backdrop_raw)
    return {
        "poster": poster,
        "logo": logo,
        "logo_png": logo_png_url(logo_raw),
        "backdrop": backdrop,
        "thumbnail": normalize_image_url(thumbnail_raw),
        "landscape_clean": normalize_image_url(landscape_raw),
        "poster_clean": normalize_image_url(poster_clean_raw),
        "has_poster": bool(poster),
        "has_logo": bool(logo),
        "has_backdrop": bool(backdrop),
    }


def artwork_complete(art: dict[str, Any]) -> bool:
    return bool(art.get("poster") and art.get("logo") and art.get("backdrop"))

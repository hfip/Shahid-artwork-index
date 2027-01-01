from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from typing import Any
from urllib.parse import urlencode

from shahid_index.http_client import HttpClient, HttpError
from shahid_index.textutil import titles_similar, year_from_date

TMDB_BASE = "https://api.themoviedb.org/3"
ARABIC_SCRIPT_RE = re.compile(r"[\u0600-\u06FF]")
TMDB_MATCHED_RECHECK_DAYS = 30
TMDB_UNMATCHED_RECHECK_DAYS = 14
POSTER_CHECK_VERSION = "images-v1"
IMAGE_LANGUAGE_QUERY = "ar,null"


def _year_ok(expected: int | None, candidate: int | None) -> bool:
    if expected is None or candidate is None:
        return expected is None
    return abs(int(expected) - int(candidate)) <= 1


def has_arabic_script(value: Any) -> bool:
    return bool(ARABIC_SCRIPT_RE.search(str(value or "")))


def parse_utc(value: Any) -> datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00").replace("+0000", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def tmdb_needs_refresh(
    title: dict[str, Any],
    *,
    now: str | datetime | None = None,
    matched_days: int = TMDB_MATCHED_RECHECK_DAYS,
    unmatched_days: int = TMDB_UNMATCHED_RECHECK_DAYS,
) -> bool:
    """Return True when a title has never been matched or the cached match is stale."""
    tmdb = title.get("tmdb") if isinstance(title.get("tmdb"), dict) else {}
    if not tmdb and title.get("tmdb_id") is None:
        return True
    if tmdb.get("matched") and "missing_arabic_title" not in tmdb:
        return True
    checked = parse_utc(tmdb.get("checked_at"))
    if checked is None:
        return True
    stamp = now if isinstance(now, datetime) else parse_utc(now) or datetime.now(timezone.utc)
    age = stamp - checked
    limit_days = matched_days if tmdb.get("matched") or title.get("tmdb_id") else unmatched_days
    return age >= timedelta(days=max(1, int(limit_days)))


def tmdb_needs_poster_recheck(title: dict[str, Any]) -> bool:
    """Return True when a matched title still has a stale Arabic poster flag."""
    tmdb = title.get("tmdb") if isinstance(title.get("tmdb"), dict) else {}
    if not tmdb.get("matched"):
        return False
    tmdb_id = tmdb.get("tmdb_id") or title.get("tmdb_id")
    if not tmdb_id:
        return False
    return tmdb.get("poster_check") != POSTER_CHECK_VERSION


def images_payload(data: Any) -> dict[str, Any] | None:
    """Return a TMDB images object when posters are present as a list."""
    if not isinstance(data, dict):
        return None
    nested = data.get("images")
    if isinstance(nested, dict) and isinstance(nested.get("posters"), list):
        return nested
    if isinstance(data.get("posters"), list):
        return data
    return None


def has_arabic_poster(images: dict[str, Any] | None) -> bool:
    posters = (images or {}).get("posters") or []
    return any(isinstance(item, dict) and item.get("iso_639_1") == "ar" for item in posters)


def _media_path(media_type: str, tmdb_id: int) -> str:
    return f"/movie/{tmdb_id}" if media_type == "movie" else f"/tv/{tmdb_id}"


def _score(title: dict[str, Any], hit: dict[str, Any], media_type: str) -> float:
    names = [
        hit.get("title"),
        hit.get("name"),
        hit.get("original_title"),
        hit.get("original_name"),
    ]
    query_names = [title.get("title_en"), title.get("title_ar")]
    similar = any(titles_similar(q, n) for q in query_names for n in names if q and n)
    year = title.get("year")
    hit_year = year_from_date(
        hit.get("release_date") if media_type == "movie" else hit.get("first_air_date")
    )
    year_match = _year_ok(year, hit_year)
    if similar and year_match and year is not None and hit_year is not None:
        return 0.95
    if similar and year_match:
        return 0.82
    if similar:
        return 0.64
    if year_match and year is not None:
        return 0.4
    return 0.0


class TmdbClient:
    def __init__(self, http: HttpClient, api_key: str):
        self.http = http
        self.api_key = api_key

    def _get(self, path: str, params: dict[str, Any], *, required: bool = False) -> dict[str, Any] | None:
        query = dict(params)
        query["api_key"] = self.api_key
        url = f"{TMDB_BASE}{path}?{urlencode(query)}"
        try:
            data = self.http.get_json(url, headers={"Accept": "application/json"})
        except HttpError:
            return None if required else {}
        if isinstance(data, dict):
            return data
        return None if required else {}

    def search(self, media_type: str, query: str, year: int | None, language: str) -> list[dict[str, Any]]:
        if not query:
            return []
        params: dict[str, Any] = {"query": query, "language": language, "include_adult": "false"}
        if year:
            if media_type == "movie":
                params["year"] = year
            else:
                params["first_air_date_year"] = year
        path = "/search/movie" if media_type == "movie" else "/search/tv"
        data = self._get(path, params) or {}
        results = data.get("results") or []
        return [item for item in results if isinstance(item, dict)]

    def details(
        self,
        media_type: str,
        tmdb_id: int,
        language: str = "ar-SA",
        *,
        append_images: bool = False,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"language": language}
        if append_images:
            params["append_to_response"] = "images"
            params["include_image_language"] = IMAGE_LANGUAGE_QUERY
        data = self._get(_media_path(media_type, tmdb_id), params)
        return data if isinstance(data, dict) else {}

    def images(self, media_type: str, tmdb_id: int) -> dict[str, Any] | None:
        """Fetch posters tagged Arabic. None means the request failed."""
        data = self._get(
            f"{_media_path(media_type, tmdb_id)}/images",
            {"include_image_language": "ar"},
            required=True,
        )
        return images_payload(data)


def _previous_missing_poster(title: dict[str, Any], previous: dict[str, Any] | None) -> Any:
    for source in (previous, title.get("tmdb") if isinstance(title.get("tmdb"), dict) else None):
        if isinstance(source, dict) and "missing_arabic_poster" in source:
            return source.get("missing_arabic_poster")
    return None


def resolve_arabic_poster_flag(
    client: TmdbClient | Any,
    media_type: str,
    tmdb_id: int,
    details: dict[str, Any] | None = None,
    *,
    previous: Any = None,
) -> tuple[Any, bool]:
    """Return (missing_arabic_poster, checked). On error, keep previous and checked=False."""
    payload = images_payload(details)
    if payload is None:
        images_fn = getattr(client, "images", None)
        if not callable(images_fn):
            return previous, False
        raw = images_fn(media_type, tmdb_id)
        if raw is None:
            return previous, False
        payload = images_payload(raw)
        if payload is None:
            return previous, False
    return (not has_arabic_poster(payload), True)


def match_title(
    client: TmdbClient | None,
    title: dict[str, Any],
    previous: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    if client is None:
        return None
    media = "movie" if title.get("type") == "MOVIE" else "tv"
    if title.get("type") == "PROGRAM":
        media = "tv"
    queries = []
    if title.get("title_en"):
        queries.append((title["title_en"], "en-US"))
    if title.get("title_ar") and title.get("title_ar") != title.get("title_en"):
        queries.append((title["title_ar"], "ar-SA"))
    best: dict[str, Any] | None = None
    best_score = 0.0
    year = title.get("year")
    for query, language in queries:
        hits = client.search(media, query, year, language)
        if not hits and year:
            hits = client.search(media, query, None, language)
        for hit in hits[:8]:
            score = _score(title, hit, media)
            if score > best_score:
                best_score = score
                best = hit
        if best_score >= 0.95:
            break
    previous_missing = _previous_missing_poster(title, previous)
    if not best or best_score < 0.64:
        return {
            "tmdb_id": None,
            "media_type": media,
            "confidence": best_score,
            "matched": False,
            "missing_arabic_poster": None,
            "missing_arabic_overview": None,
            "missing_arabic_title": None,
            "tmdb_url": None,
        }
    tmdb_id = int(best["id"])
    try:
        details = client.details(media, tmdb_id, language="ar-SA", append_images=True)
    except TypeError:
        details = client.details(media, tmdb_id, language="ar-SA")
    overview = (details.get("overview") or "").strip()
    tmdb_title = details.get("title") or details.get("name") or best.get("title") or best.get("name")
    tmdb_url = (
        f"https://www.themoviedb.org/movie/{tmdb_id}"
        if media == "movie"
        else f"https://www.themoviedb.org/tv/{tmdb_id}"
    )
    missing_poster, checked = resolve_arabic_poster_flag(
        client,
        media,
        tmdb_id,
        details,
        previous=previous_missing,
    )
    result = {
        "tmdb_id": tmdb_id,
        "media_type": media,
        "confidence": round(best_score, 3),
        "matched": True,
        "missing_arabic_poster": missing_poster,
        "missing_arabic_overview": not bool(overview),
        "missing_arabic_title": not has_arabic_script(tmdb_title),
        "tmdb_url": tmdb_url,
        "tmdb_title": tmdb_title,
    }
    if checked:
        result["poster_check"] = POSTER_CHECK_VERSION
    return result


def recheck_arabic_poster(
    client: TmdbClient | Any,
    title: dict[str, Any],
) -> dict[str, Any] | None:
    """Recompute missing_arabic_poster from the images endpoint only.

    Returns an updated tmdb dict, or None when the images request failed and the
    previous flag should be kept.
    """
    tmdb = dict(title.get("tmdb") or {})
    tmdb_id = tmdb.get("tmdb_id") or title.get("tmdb_id")
    if not tmdb.get("matched") or not tmdb_id:
        return None
    media = tmdb.get("media_type") or ("movie" if title.get("type") == "MOVIE" else "tv")
    previous = tmdb.get("missing_arabic_poster")
    missing, checked = resolve_arabic_poster_flag(
        client,
        str(media),
        int(tmdb_id),
        previous=previous,
    )
    if not checked:
        return None
    tmdb["missing_arabic_poster"] = missing
    tmdb["poster_check"] = POSTER_CHECK_VERSION
    return tmdb

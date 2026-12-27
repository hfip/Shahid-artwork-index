from __future__ import annotations

from typing import Any

from shahid_index.api import ShahidAPI, episode_playlist_candidates
from shahid_index.artwork import extract_artwork, normalize_image_url
from shahid_index.textutil import (
    clean_person_name,
    clean_text,
    pick_ar_url,
    shahid_detail_url,
    year_from_date,
)


def _people(items: Any, role: str) -> list[dict[str, Any]]:
    people: list[dict[str, Any]] = []
    if not isinstance(items, list):
        return people
    for item in items:
        if not isinstance(item, dict):
            name = clean_person_name(item)
            if name:
                people.append({"id": None, "name": name, "role": role})
            continue
        name = clean_person_name(item.get("fullName") or item.get("firstName") or item.get("title"))
        if not name:
            continue
        people.append({"id": item.get("id"), "name": name, "role": role})
    return people


def _genres(items: Any) -> list[dict[str, Any]]:
    genres: list[dict[str, Any]] = []
    if not isinstance(items, list):
        return genres
    for item in items:
        if isinstance(item, dict):
            title = clean_text(item.get("title"))
            if title:
                genres.append({"id": item.get("id"), "title": title})
        else:
            title = clean_text(item)
            if title:
                genres.append({"id": None, "title": title})
    return genres


def _dialect(value: Any) -> str:
    if isinstance(value, dict):
        return clean_text(value.get("title"))
    return clean_text(value)


def _channels_have_original(channels: Any) -> bool:
    if not isinstance(channels, list):
        return False
    for item in channels:
        title = ""
        if isinstance(item, dict):
            title = clean_text(item.get("title"))
        else:
            title = clean_text(item)
        if "shahid original" in title.lower():
            return True
    return False


def _merge_people(ar_people: list[dict[str, Any]], en_people: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id: dict[Any, dict[str, Any]] = {}
    merged: list[dict[str, Any]] = []
    for person in ar_people:
        row = {
            "id": person.get("id"),
            "name_ar": person.get("name"),
            "name_en": None,
            "role": person.get("role"),
        }
        merged.append(row)
        if person.get("id") is not None:
            by_id[person.get("id")] = row
    for person in en_people:
        pid = person.get("id")
        if pid is not None and pid in by_id:
            by_id[pid]["name_en"] = person.get("name")
            continue
        merged.append(
            {
                "id": pid,
                "name_ar": None,
                "name_en": person.get("name"),
                "role": person.get("role"),
            }
        )
    return merged


def _merge_genres(ar_genres: list[dict[str, Any]], en_genres: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_id = {g.get("id"): g for g in en_genres if g.get("id") is not None}
    merged = []
    for genre in ar_genres:
        en = by_id.get(genre.get("id")) if genre.get("id") is not None else None
        merged.append(
            {
                "id": genre.get("id"),
                "title_ar": genre.get("title"),
                "title_en": (en or {}).get("title"),
            }
        )
    return merged


def parse_movie(ar_model: dict[str, Any], en_model: dict[str, Any] | None = None) -> dict[str, Any]:
    en_model = en_model or {}
    art = extract_artwork(ar_model, is_movie=True)
    product_url = None
    if isinstance(ar_model.get("productUrl"), dict):
        product_url = ar_model["productUrl"].get("url")
    title_id = int(ar_model["id"])
    people = _merge_people(
        _people(ar_model.get("persons"), "cast")
        + _people(ar_model.get("directors"), "director")
        + _people(ar_model.get("writers"), "writer")
        + _people(ar_model.get("presenters"), "presenter")
        + _people(ar_model.get("producers"), "producer"),
        _people(en_model.get("persons"), "cast")
        + _people(en_model.get("directors"), "director")
        + _people(en_model.get("writers"), "writer")
        + _people(en_model.get("presenters"), "presenter")
        + _people(en_model.get("producers"), "producer"),
    )
    return {
        "id": title_id,
        "type": "MOVIE",
        "title_ar": clean_text(ar_model.get("title")),
        "title_en": clean_text(en_model.get("title")) or clean_text(ar_model.get("title")),
        "description_ar": clean_text(ar_model.get("description")),
        "description_en": clean_text(en_model.get("description")),
        "year": year_from_date(ar_model.get("productionDate") or ar_model.get("releaseDate")),
        "dialect_ar": _dialect(ar_model.get("dialect")),
        "dialect_en": _dialect(en_model.get("dialect")),
        "genres": _merge_genres(_genres(ar_model.get("genres")), _genres(en_model.get("genres"))),
        "people": people,
        "shahid_original": bool(ar_model.get("originalContent"))
        or _channels_have_original(ar_model.get("channels")),
        "explicit_content": bool(ar_model.get("explicitContent")),
        "available": bool(ar_model.get("available", True)),
        "duration": ar_model.get("duration"),
        "season_count": 0,
        "episode_count": 0,
        "seasons": [],
        "artwork": art,
        "shahid_url": shahid_detail_url(
            title_id, "MOVIE", product_url, ar_model.get("productUrls")
        ),
        "player_url": product_url,
        "created_date": ar_model.get("createdDate"),
        "modified_date": ar_model.get("modifiedDate"),
        "content_original_language": ar_model.get("contentOriginalLanguage"),
    }


def parse_show(
    ar_model: dict[str, Any],
    en_model: dict[str, Any] | None = None,
    media_type: str | None = None,
) -> dict[str, Any]:
    en_model = en_model or {}
    show = ar_model.get("show") if isinstance(ar_model.get("show"), dict) else ar_model
    show_en = en_model.get("show") if isinstance(en_model.get("show"), dict) else en_model
    subtype = str(show.get("productSubType") or show.get("showType") or media_type or "SERIES").upper()
    resolved_type = "PROGRAM" if subtype == "PROGRAM" or media_type == "PROGRAM" else "SERIES"
    title_id = int(show["id"])
    season = show.get("season") if isinstance(show.get("season"), dict) else {}
    art = extract_artwork(show)
    product_url = None
    if isinstance(show.get("productUrl"), dict):
        product_url = show["productUrl"].get("url")
    seasons = []
    for item in show.get("seasons") or []:
        if not isinstance(item, dict) or item.get("id") is None:
            continue
        seasons.append(
            {
                "id": int(item["id"]),
                "season_number": str(item.get("seasonNumber") or ""),
                "title_ar": clean_text(item.get("title")),
                "title_en": None,
                "episode_count": item.get("numberOfEpisodes") or item.get("numberOfAssets"),
                "playlist_id": None,
                "episodes": [],
            }
        )
    people = _merge_people(
        _people(show.get("persons"), "cast")
        + _people(show.get("directors"), "director")
        + _people(show.get("writers"), "writer")
        + _people(show.get("presenters"), "presenter")
        + _people(show.get("producers"), "producer"),
        _people(show_en.get("persons"), "cast")
        + _people(show_en.get("directors"), "director")
        + _people(show_en.get("writers"), "writer")
        + _people(show_en.get("presenters"), "presenter")
        + _people(show_en.get("producers"), "producer"),
    )
    original = bool(season.get("originalContent")) or _channels_have_original(show.get("channels"))
    return {
        "id": title_id,
        "type": resolved_type,
        "title_ar": clean_text(show.get("title")),
        "title_en": clean_text(show_en.get("title")) or clean_text(show.get("title")),
        "description_ar": clean_text(show.get("description")),
        "description_en": clean_text(show_en.get("description")),
        "year": year_from_date(show.get("productionDate") or show.get("releaseDate")),
        "dialect_ar": _dialect(show.get("dialect")),
        "dialect_en": _dialect(show_en.get("dialect")),
        "genres": _merge_genres(_genres(show.get("genres")), _genres(show_en.get("genres"))),
        "people": people,
        "shahid_original": original,
        "explicit_content": bool(season.get("explicitContent") or show.get("explicitContent")),
        "available": bool(show.get("available", True)),
        "duration": None,
        "season_count": int(show.get("numberOfSeasons") or len(seasons) or 0),
        "episode_count": int(show.get("totalNumberOfEpisodes") or 0),
        "seasons": seasons,
        "artwork": art,
        "shahid_url": shahid_detail_url(
            title_id, resolved_type, product_url, show.get("productUrls")
        ),
        "player_url": product_url,
        "created_date": show.get("createdDate"),
        "modified_date": show.get("modifiedDate"),
        "content_original_language": season.get("contentOriginalLanguage")
        or show.get("contentOriginalLanguage"),
    }


def parse_episode(
    ar_item: dict[str, Any],
    en_item: dict[str, Any] | None = None,
    *,
    show_id: int,
    season_id: int,
    season_number: str,
    sitemap_title: str | None = None,
) -> dict[str, Any]:
    en_item = en_item or {}
    number = ar_item.get("number")
    title_ar = clean_text(ar_item.get("title"))
    title_en = clean_text(en_item.get("title"))
    if not title_ar:
        title_ar = sitemap_title or (f"الحلقة {number}" if number is not None else "حلقة")
    product_url = None
    if isinstance(ar_item.get("productUrl"), dict):
        product_url = ar_item["productUrl"].get("url")
    thumb = normalize_image_url(
        ar_item.get("thumbnailImage")
        or ((ar_item.get("image") or {}) if isinstance(ar_item.get("image"), dict) else {}).get(
            "thumbnailImage"
        )
    )
    return {
        "id": int(ar_item["id"]),
        "show_id": int(show_id),
        "season_id": int(season_id),
        "season_number": str(season_number or ""),
        "number": number,
        "title_ar": title_ar,
        "title_en": title_en or None,
        "description_ar": clean_text(ar_item.get("longDescription") or ar_item.get("description")),
        "description_en": clean_text(en_item.get("longDescription") or en_item.get("description")) or None,
        "duration": ar_item.get("duration"),
        "thumbnail": thumb,
        "available": bool(ar_item.get("available", True)),
        "created_date": ar_item.get("createdDate"),
        "release_date": ar_item.get("releaseDate"),
        "url": pick_ar_url(ar_item.get("productUrls"), product_url),
    }


def fetch_movie(api: ShahidAPI, movie_id: int) -> dict[str, Any] | None:
    ar_model = api.product_id(movie_id, language="AR")
    if not ar_model:
        return None
    en_model = api.product_id(movie_id, language="EN") or {}
    return parse_movie(ar_model, en_model)


def fetch_show(
    api: ShahidAPI,
    show_id: int,
    *,
    media_type: str | None = None,
    with_episodes: bool = True,
    sitemap_titles: dict[int, str] | None = None,
) -> dict[str, Any] | None:
    ar_model = api.playable_show(show_id, language="AR")
    if not ar_model:
        return None
    en_model = api.playable_show(show_id, language="EN") or {}
    record = parse_show(ar_model, en_model, media_type=media_type)
    en_seasons = {
        int(item["id"]): item
        for item in ((en_model.get("show") or {}).get("seasons") or [])
        if isinstance(item, dict) and item.get("id") is not None
    }
    total_episodes = 0
    detailed_seasons = []
    for season in record["seasons"]:
        season_id = int(season["id"])
        en_season = en_seasons.get(season_id) or {}
        season["title_en"] = clean_text(en_season.get("title")) or None
        ar_season_model = api.playable_season(season_id, language="AR")
        candidates = episode_playlist_candidates(ar_season_model)
        declared_count = season.get("episode_count")
        season_show = ((ar_season_model or {}).get("show") or {}) if ar_season_model else {}
        season_obj = season_show.get("season") if isinstance(season_show.get("season"), dict) else {}
        if season_obj.get("numberOfEpisodes") is not None:
            declared_count = season_obj.get("numberOfEpisodes")
            season["episode_count"] = declared_count
        episodes: list[dict[str, Any]] = []
        playlist_id = candidates[0] if candidates else None
        fetched_ok = False
        if with_episodes:
            for candidate in candidates:
                ar_eps = api.iter_playlist(candidate, language="AR")
                if not ar_eps:
                    continue
                playlist_id = candidate
                en_eps = {
                    int(item["id"]): item
                    for item in api.iter_playlist(candidate, language="EN")
                    if isinstance(item, dict) and item.get("id") is not None
                }
                for item in ar_eps:
                    eid = int(item["id"])
                    episodes.append(
                        parse_episode(
                            item,
                            en_eps.get(eid),
                            show_id=show_id,
                            season_id=season_id,
                            season_number=season.get("season_number") or "",
                            sitemap_title=(sitemap_titles or {}).get(eid),
                        )
                    )
                fetched_ok = True
                break
        season["playlist_id"] = playlist_id
        if fetched_ok:
            season["episode_count"] = len(episodes)
        elif declared_count is not None:
            # Keep the API-declared count when every candidate playlist is empty or 404.
            season["episode_count"] = declared_count
        season["episodes"] = episodes
        season["episodes_fetched"] = fetched_ok or not with_episodes
        total_episodes += int(season.get("episode_count") or len(episodes) or 0)
        detailed_seasons.append(season)
    record["seasons"] = detailed_seasons
    if total_episodes:
        record["episode_count"] = total_episodes
    elif not with_episodes:
        record["episode_count"] = int(record.get("episode_count") or 0)
    record["season_count"] = len(detailed_seasons) or record.get("season_count") or 0
    return record

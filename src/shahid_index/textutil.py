from __future__ import annotations

import re
import unicodedata
from typing import Any

ARABIC_DIACRITICS = re.compile(r"[\u0610-\u061A\u064B-\u065F\u0670\u06D6-\u06ED]")
ARABIC_TATWEEL = "\u0640"
NON_ALNUM = re.compile(r"[^\w\s]+", re.UNICODE)
SPACES = re.compile(r"\s+")
YEAR_RE = re.compile(r"(19|20)\d{2}")
ID_RE = re.compile(r"/id-(\d+)(?:/|$|\?)")


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r", " ").replace("\n", " ")
    return SPACES.sub(" ", text).strip()


def clean_person_name(value: Any) -> str:
    text = clean_text(value)
    if text.lower().endswith(" null"):
        text = text[: -len(" null")].strip()
    if text.lower() == "null":
        return ""
    return text


def year_from_date(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, int) and 1800 <= value <= 2100:
        return value
    text = str(value)
    match = YEAR_RE.search(text)
    if not match:
        return None
    year = int(match.group(0))
    if 1800 <= year <= 2100:
        return year
    return None


def extract_id_from_loc(loc: str | None) -> int | None:
    if not loc:
        return None
    match = ID_RE.search(loc)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def normalize_title(value: str | None) -> str:
    text = clean_text(value).lower()
    text = unicodedata.normalize("NFKC", text)
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا").replace("ة", "ه").replace("ى", "ي")
    text = NON_ALNUM.sub(" ", text)
    return SPACES.sub(" ", text).strip()


def normalize_search_text(value: str | None) -> str:
    """Looser Arabic/Latin folding for catalog search."""
    text = clean_text(value).lower()
    text = unicodedata.normalize("NFKC", text)
    text = ARABIC_DIACRITICS.sub("", text)
    text = text.replace(ARABIC_TATWEEL, "")
    replacements = {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ة": "ه",
        "ى": "ي",
        "ؤ": "و",
        "ئ": "ي",
    }
    for source, target in replacements.items():
        text = text.replace(source, target)
    return SPACES.sub(" ", text).strip()


def titles_similar(left: str | None, right: str | None) -> bool:
    a = normalize_title(left)
    b = normalize_title(right)
    if not a or not b:
        return False
    if a == b:
        return True
    if a in b or b in a:
        shorter, longer = (a, b) if len(a) <= len(b) else (b, a)
        return len(shorter) >= 4 and len(shorter) / max(len(longer), 1) >= 0.72
    return False


def pick_ar_url(product_urls: Any, fallback: str | None = None) -> str | None:
    if isinstance(product_urls, list):
        for item in product_urls:
            url = item.get("url") if isinstance(item, dict) else None
            if isinstance(url, str) and "/ar/" in url:
                return url
    return fallback


def shahid_detail_url(title_id: int, media_type: str, product_url: str | None = None, product_urls: Any = None) -> str:
    ar = pick_ar_url(product_urls, product_url)
    if ar and "/player/" not in ar:
        return ar
    if media_type == "MOVIE":
        slug = "movie"
        if ar and "/movies/" in ar:
            try:
                slug = ar.split("/movies/", 1)[1].split("/id-", 1)[0]
            except Exception:
                slug = "movie"
        return f"https://shahid.mbc.net/ar/movies/{slug}/movie-{title_id}"
    kind = "shows" if media_type == "PROGRAM" else "series"
    marker = "show" if media_type == "PROGRAM" else "series"
    return f"https://shahid.mbc.net/ar/{kind}/x/{marker}-{title_id}"

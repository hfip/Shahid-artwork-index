from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Iterable
from urllib.parse import urlparse

from shahid_index.config import ARABIC_SITEMAP_MARKERS
from shahid_index.textutil import clean_person_name, clean_text, extract_id_from_loc

SITEMAP_NS = {
    "sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
    "video": "http://www.google.com/schemas/sitemap-video/1.1",
}


@dataclass
class SitemapEntry:
    product_id: int
    loc: str
    kind: str
    lastmod: str | None = None
    title: str | None = None
    description: str | None = None
    thumbnail: str | None = None
    duration: int | None = None
    family_friendly: str | None = None
    categories: list[str] = field(default_factory=list)
    tags: list[str] = field(default_factory=list)


def is_arabic_catalog_sitemap(url: str) -> bool:
    name = urlparse(url).path.rsplit("/", 1)[-1].lower()
    if "livestream" in name:
        return False
    if name.startswith("sitemap-en-"):
        return False
    return any(marker in name for marker in ARABIC_SITEMAP_MARKERS)


def sitemap_kind(url: str) -> str:
    name = urlparse(url).path.rsplit("/", 1)[-1].lower()
    if "movies" in name:
        return "movie"
    if "clips" in name:
        return "clip"
    if "episodes" in name:
        return "episode"
    return "other"


def parse_sitemap_index(xml_text: str) -> list[str]:
    root = ET.fromstring(xml_text)
    locs: list[str] = []
    for loc in root.findall(".//sm:loc", SITEMAP_NS):
        if loc.text:
            locs.append(loc.text.strip())
    if not locs:
        for loc in root.findall(".//{http://www.sitemaps.org/schemas/sitemap/0.9}loc"):
            if loc.text:
                locs.append(loc.text.strip())
    return locs


def arabic_child_sitemaps(index_urls: Iterable[str]) -> list[str]:
    return [url for url in index_urls if is_arabic_catalog_sitemap(url)]


def _child_text(node: ET.Element, path: str) -> str | None:
    found = node.find(path, SITEMAP_NS)
    if found is None or found.text is None:
        return None
    text = found.text.strip()
    return text or None


def parse_urlset(xml_text: str, *, kind: str) -> list[SitemapEntry]:
    root = ET.fromstring(xml_text)
    entries: list[SitemapEntry] = []
    seen: set[int] = set()
    urls = root.findall("sm:url", SITEMAP_NS)
    if not urls:
        urls = root.findall("{http://www.sitemaps.org/schemas/sitemap/0.9}url")
    for url_node in urls:
        loc = _child_text(url_node, "sm:loc") or _child_text(
            url_node, "{http://www.sitemaps.org/schemas/sitemap/0.9}loc"
        )
        product_id = extract_id_from_loc(loc)
        if not product_id or product_id in seen:
            continue
        seen.add(product_id)
        video = url_node.find("video:video", SITEMAP_NS)
        title = description = thumbnail = family = None
        duration = None
        categories: list[str] = []
        tags: list[str] = []
        if video is not None:
            title = clean_text(_child_text(video, "video:title")) or None
            description = clean_text(_child_text(video, "video:description")) or None
            thumbnail = _child_text(video, "video:thumbnail_loc")
            family = _child_text(video, "video:family_friendly")
            duration_text = _child_text(video, "video:duration")
            if duration_text and duration_text.isdigit():
                duration = int(duration_text)
            for cat in video.findall("video:category", SITEMAP_NS):
                if cat.text and cat.text.strip():
                    categories.append(cat.text.strip())
            for tag in video.findall("video:tag", SITEMAP_NS):
                name = clean_person_name(tag.text)
                if name:
                    tags.append(name)
        entries.append(
            SitemapEntry(
                product_id=product_id,
                loc=loc or "",
                kind=kind,
                lastmod=_child_text(url_node, "sm:lastmod"),
                title=title,
                description=description,
                thumbnail=thumbnail,
                duration=duration,
                family_friendly=family,
                categories=categories,
                tags=tags,
            )
        )
    return entries

from __future__ import annotations

from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from shahid_index.config import DASHBOARD_URL, FEED_LIMIT, FEED_URL

ATOM_NS = "http://www.w3.org/2005/Atom"


def _text(value: Any) -> str:
    return str(value or "").strip()


def display_title(*candidates: Any) -> str:
    for candidate in candidates:
        text = _text(candidate)
        if text:
            return text
    return "Untitled"


def image_type(url: str) -> str:
    lowered = url.lower()
    if lowered.endswith(".png") or "type=png" in lowered:
        return "image/png"
    if lowered.endswith(".webp"):
        return "image/webp"
    if lowered.endswith(".gif"):
        return "image/gif"
    return "image/jpeg"


def _title_image(title: dict[str, Any]) -> str | None:
    artwork = title.get("artwork") or {}
    for key in ("poster", "thumbnail", "backdrop", "logo_png", "logo"):
        url = _text(artwork.get(key) or title.get(key))
        if url.startswith("http"):
            return url
    return None


def _episode_lookup(title: dict[str, Any]) -> dict[int, dict[str, Any]]:
    found: dict[int, dict[str, Any]] = {}
    for season in title.get("seasons") or []:
        for episode in season.get("episodes") or []:
            episode_id = episode.get("id")
            if episode_id:
                found[int(episode_id)] = episode
    return found


def _entry(
    *,
    entry_id: str,
    title: str,
    updated: str,
    link: str,
    summary: str,
    image: str | None,
) -> dict[str, Any]:
    return {
        "id": entry_id,
        "title": title,
        "updated": updated,
        "link": link,
        "summary": summary,
        "image": image,
    }


def title_feed_entry(title: dict[str, Any], *, updated: str | None = None) -> dict[str, Any] | None:
    title_id = title.get("id")
    link = _text(title.get("shahid_url"))
    if not title_id or not link.startswith("http"):
        return None
    when = _text(updated or title.get("first_seen") or title.get("last_seen"))
    name = display_title(title.get("title_ar"), title.get("title_en"), title_id)
    return _entry(
        entry_id=f"{DASHBOARD_URL}#title-{int(title_id)}",
        title=name,
        updated=when,
        link=link,
        summary=f"عنوان جديد: {name}",
        image=_title_image(title),
    )


def episode_feed_entry(
    title: dict[str, Any],
    episode: dict[str, Any],
    *,
    updated: str | None = None,
    show_title: str | None = None,
) -> dict[str, Any] | None:
    episode_id = episode.get("id")
    link = _text(episode.get("url") or title.get("shahid_url"))
    if not episode_id or not link.startswith("http"):
        return None
    parent = display_title(show_title, title.get("title_ar"), title.get("title_en"), title.get("id"))
    episode_name = display_title(episode.get("title_ar"), episode.get("title_en"), episode_id)
    heading = episode_name if parent in episode_name else f"{parent} — {episode_name}"
    when = _text(updated or episode.get("first_seen") or title.get("first_seen"))
    image = _text(episode.get("thumbnail"))
    if not image.startswith("http"):
        image = _title_image(title)
    return _entry(
        entry_id=f"{DASHBOARD_URL}#episode-{int(episode_id)}",
        title=heading,
        updated=when,
        link=link,
        summary=f"حلقة جديدة: {heading}",
        image=image,
    )


def collect_feed_entries(
    titles: list[dict[str, Any]],
    recent_items: list[dict[str, Any]] | None = None,
    *,
    limit: int = FEED_LIMIT,
) -> list[dict[str, Any]]:
    titles_by_id = {int(title["id"]): title for title in titles if title.get("id") is not None}
    entries: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(entry: dict[str, Any] | None) -> None:
        if not entry or entry["id"] in seen:
            return
        seen.add(entry["id"])
        entries.append(entry)

    for item in recent_items or []:
        kind = item.get("kind")
        title_id = int(item.get("id") or 0)
        title = titles_by_id.get(title_id) or {
            "id": title_id,
            "title_ar": item.get("title_ar"),
            "title_en": item.get("title_en"),
            "shahid_url": item.get("shahid_url"),
        }
        detected = _text(item.get("detected_at"))
        if kind == "title":
            add(title_feed_entry(title, updated=detected or None))
        elif kind == "episode":
            episode_id = int(item.get("episode_id") or 0)
            episode = _episode_lookup(title).get(episode_id) or {
                "id": episode_id,
                "title_ar": item.get("episode_title"),
                "url": title.get("shahid_url"),
            }
            add(
                episode_feed_entry(
                    title,
                    episode,
                    updated=detected or None,
                    show_title=item.get("title_ar"),
                )
            )

    title_fill: list[dict[str, Any]] = []
    episode_fill: list[dict[str, Any]] = []
    for title in titles:
        title_seen = _text(title.get("first_seen"))
        if title_seen:
            title_fill.append(title_feed_entry(title) or {})
        for season in title.get("seasons") or []:
            for episode in season.get("episodes") or []:
                episode_seen = _text(episode.get("first_seen"))
                # Episodes stored with a newly indexed title inherit the title timestamp.
                # Keep those off the fill list so a new series does not flood the feed.
                if episode_seen and episode_seen != title_seen:
                    episode_fill.append(episode_feed_entry(title, episode) or {})

    title_fill = [entry for entry in title_fill if entry]
    episode_fill = [entry for entry in episode_fill if entry]
    title_fill.sort(key=lambda item: item.get("updated") or "", reverse=True)
    episode_fill.sort(key=lambda item: item.get("updated") or "", reverse=True)
    for entry in title_fill + episode_fill:
        if len(entries) >= limit:
            break
        add(entry)

    entries.sort(key=lambda item: item.get("updated") or "", reverse=True)
    return entries[: max(0, int(limit))]


def render_atom_feed(
    entries: list[dict[str, Any]],
    *,
    updated: str,
    feed_url: str = FEED_URL,
    dashboard_url: str = DASHBOARD_URL,
) -> str:
    ET.register_namespace("", ATOM_NS)
    feed = ET.Element(f"{{{ATOM_NS}}}feed")
    ET.SubElement(feed, f"{{{ATOM_NS}}}title").text = "Shahid Artwork Index updates"
    ET.SubElement(feed, f"{{{ATOM_NS}}}subtitle").text = (
        "New titles and episodes detected by the Shahid metadata index."
    )
    ET.SubElement(feed, f"{{{ATOM_NS}}}id").text = feed_url
    ET.SubElement(feed, f"{{{ATOM_NS}}}updated").text = updated
    self_link = ET.SubElement(feed, f"{{{ATOM_NS}}}link")
    self_link.set("rel", "self")
    self_link.set("type", "application/atom+xml")
    self_link.set("href", feed_url)
    alt_link = ET.SubElement(feed, f"{{{ATOM_NS}}}link")
    alt_link.set("rel", "alternate")
    alt_link.set("type", "text/html")
    alt_link.set("href", dashboard_url)
    author = ET.SubElement(feed, f"{{{ATOM_NS}}}author")
    ET.SubElement(author, f"{{{ATOM_NS}}}name").text = "Shahid Artwork Index"

    for item in entries:
        entry = ET.SubElement(feed, f"{{{ATOM_NS}}}entry")
        ET.SubElement(entry, f"{{{ATOM_NS}}}title").text = item["title"]
        ET.SubElement(entry, f"{{{ATOM_NS}}}id").text = item["id"]
        ET.SubElement(entry, f"{{{ATOM_NS}}}updated").text = item.get("updated") or updated
        link = ET.SubElement(entry, f"{{{ATOM_NS}}}link")
        link.set("rel", "alternate")
        link.set("type", "text/html")
        link.set("href", item["link"])
        summary = ET.SubElement(entry, f"{{{ATOM_NS}}}summary")
        summary.set("type", "text")
        summary.text = item.get("summary") or item["title"]
        image = _text(item.get("image"))
        if image.startswith("http"):
            enclosure = ET.SubElement(entry, f"{{{ATOM_NS}}}link")
            enclosure.set("rel", "enclosure")
            enclosure.set("type", image_type(image))
            enclosure.set("href", image)

    body = ET.tostring(feed, encoding="unicode")
    return '<?xml version="1.0" encoding="utf-8"?>\n' + body + "\n"


def write_feed(
    path: Path,
    *,
    titles: list[dict[str, Any]],
    recent_items: list[dict[str, Any]] | None,
    generated_at: str,
    limit: int = FEED_LIMIT,
) -> str:
    entries = collect_feed_entries(titles, recent_items, limit=limit)
    xml = render_atom_feed(entries, updated=generated_at)
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_text(encoding="utf-8") != xml:
        path.write_text(xml, encoding="utf-8")
    return xml

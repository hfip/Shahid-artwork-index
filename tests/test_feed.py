from xml.etree import ElementTree as ET

from shahid_index.feed import ATOM_NS, collect_feed_entries, render_atom_feed, write_feed


def _series():
    return {
        "id": 955713,
        "type": "SERIES",
        "title_ar": "بنات الثانوي",
        "title_en": "Banat Al Thanawi",
        "first_seen": "2026-12-20T00:00:00Z",
        "shahid_url": "https://shahid.mbc.net/ar/series/x/series-955713",
        "artwork": {
            "poster": "https://shahid.mbc.net/mediaObject/poster.jpg",
            "thumbnail": "https://shahid.mbc.net/mediaObject/thumb.jpg",
        },
        "seasons": [
            {
                "id": 955715,
                "episodes": [
                    {
                        "id": 959536,
                        "title_ar": "الحلقة 1",
                        "thumbnail": "https://shahid.mbc.net/mediaObject/ep.jpg",
                        "url": "https://shahid.mbc.net/ar/player/episodes/x/id-959536",
                        "first_seen": "2026-12-20T00:00:00Z",
                    },
                    {
                        "id": 959537,
                        "title_ar": "الحلقة 2",
                        "thumbnail": "https://shahid.mbc.net/mediaObject/ep2.jpg",
                        "url": "https://shahid.mbc.net/ar/player/episodes/x/id-959537",
                        "first_seen": "2026-12-27T12:00:00Z",
                    },
                ],
            }
        ],
    }


def test_feed_prefers_recent_titles_and_episodes():
    recent = [
        {
            "id": 955713,
            "kind": "episode",
            "episode_id": 959537,
            "title_ar": "بنات الثانوي",
            "episode_title": "الحلقة 2",
            "detected_at": "2026-12-27T12:00:00Z",
        },
        {
            "id": 955713,
            "kind": "title",
            "title_ar": "بنات الثانوي",
            "detected_at": "2026-12-20T00:00:00Z",
        },
        {"id": 955713, "kind": "season", "season_id": 1, "detected_at": "2026-12-21T00:00:00Z"},
    ]
    entries = collect_feed_entries([_series()], recent, limit=100)
    ids = [entry["id"] for entry in entries]
    assert any(item.endswith("#episode-959537") for item in ids)
    assert any(item.endswith("#title-955713") for item in ids)
    episode = next(entry for entry in entries if entry["id"].endswith("#episode-959537"))
    assert episode["title"].startswith("بنات الثانوي")
    assert episode["link"].startswith("https://shahid.mbc.net/")
    assert episode["image"].endswith("ep2.jpg")


def test_feed_fills_from_first_seen_without_flooding_inherited_episodes():
    entries = collect_feed_entries([_series()], [], limit=100)
    ids = [entry["id"] for entry in entries]
    assert any(item.endswith("#title-955713") for item in ids)
    assert any(item.endswith("#episode-959537") for item in ids)
    assert not any(item.endswith("#episode-959536") for item in ids)


def test_atom_feed_is_valid_xml_with_required_fields():
    entries = collect_feed_entries([_series()], [], limit=10)
    xml = render_atom_feed(entries, updated="2026-12-28T00:00:00Z")
    root = ET.fromstring(xml)
    assert root.tag == f"{{{ATOM_NS}}}feed"
    assert root.find(f"{{{ATOM_NS}}}id") is not None
    assert root.find(f"{{{ATOM_NS}}}title") is not None
    assert root.find(f"{{{ATOM_NS}}}updated") is not None
    entry = root.find(f"{{{ATOM_NS}}}entry")
    assert entry is not None
    assert entry.find(f"{{{ATOM_NS}}}title").text
    assert entry.find(f"{{{ATOM_NS}}}id").text
    assert entry.find(f"{{{ATOM_NS}}}updated").text
    hrefs = [link.get("href") for link in entry.findall(f"{{{ATOM_NS}}}link")]
    assert any(href and href.startswith("https://shahid.mbc.net/") for href in hrefs)
    assert any(link.get("rel") == "enclosure" for link in entry.findall(f"{{{ATOM_NS}}}link"))


def test_write_feed_caps_entries(tmp_path):
    titles = []
    for index in range(120):
        titles.append(
            {
                "id": index + 1,
                "title_ar": f"عنوان {index + 1}",
                "first_seen": f"2026-12-{(index % 28) + 1:02d}T00:00:00Z",
                "shahid_url": f"https://shahid.mbc.net/ar/series/x/series-{index + 1}",
                "artwork": {"poster": "https://shahid.mbc.net/mediaObject/poster.jpg"},
                "seasons": [],
            }
        )
    path = tmp_path / "feed.xml"
    xml = write_feed(path, titles=titles, recent_items=[], generated_at="2026-12-28T00:00:00Z")
    root = ET.fromstring(xml)
    assert path.exists()
    assert len(root.findall(f"{{{ATOM_NS}}}entry")) == 100

import json
import sqlite3
from copy import deepcopy
from pathlib import Path

from shahid_index.state import empty_state
from shahid_index.store import export_outputs, render_llms_txt, write_sqlite


def _title():
    return {
        "id": 955713,
        "type": "SERIES",
        "title_ar": "بنات الثانوي",
        "title_en": "Banat Al Thanawi",
        "description_ar": "وصف",
        "description_en": "Desc",
        "year": 2022,
        "dialect_ar": "السعودية",
        "dialect_en": "Saudi",
        "genres": [{"id": 1, "title_ar": "دراما", "title_en": "Drama"}],
        "people": [{"id": 2, "name_ar": "ممثل", "name_en": "Actor", "role": "cast"}],
        "shahid_original": False,
        "explicit_content": False,
        "available": True,
        "duration": None,
        "season_count": 1,
        "episode_count": 1,
        "shahid_url": "https://shahid.mbc.net/ar/series/x/series-955713",
        "player_url": None,
        "first_seen": "2026-12-27T00:00:00Z",
        "last_seen": "2026-12-27T00:00:00Z",
        "removed_at": None,
        "modified_date": "2026-12-16T07:38:33+0000",
        "artwork": {
            "poster": "https://shahid.mbc.net/mediaObject/poster",
            "logo": "https://shahid.mbc.net/mediaObject/logo",
            "logo_png": "https://shahid.mbc.net/mediaObject/logo?type=png",
            "backdrop": "https://shahid.mbc.net/mediaObject/hero",
        },
        "seasons": [
            {
                "id": 955715,
                "season_number": "1",
                "title_ar": "بنات الثانوي",
                "title_en": "Banat Al Thanawi",
                "episode_count": 1,
                "playlist_id": "955715000051222",
                "episodes": [
                    {
                        "id": 959536,
                        "show_id": 955713,
                        "season_id": 955715,
                        "season_number": "1",
                        "number": 1,
                        "title_ar": "الحلقة 1",
                        "title_en": None,
                        "description_ar": "وصف الحلقة",
                        "description_en": None,
                        "duration": 2336,
                        "thumbnail": "https://shahid.mbc.net/mediaObject/ep",
                        "available": True,
                        "url": "https://shahid.mbc.net/ar/player/episodes/x/id-959536",
                        "created_date": None,
                        "release_date": None,
                    }
                ],
            }
        ],
        "tmdb": {
            "tmdb_id": None,
            "matched": False,
            "confidence": 0,
            "media_type": "tv",
        },
    }


def test_export_writes_json_sqlite_and_llms(tmp_path: Path):
    data_dir = tmp_path / "data"
    docs_data = tmp_path / "docs" / "data"
    (tmp_path / "docs").mkdir()
    state = empty_state()
    result = export_outputs(
        data_dir=data_dir,
        docs_data_dir=docs_data,
        root=tmp_path,
        titles=[_title()],
        state=state,
        tmdb_enabled=False,
    )
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))
    assert catalog["count"] == 1
    assert catalog["titles"][0]["logo_png"].endswith("?type=png")
    assert "description_ar" not in catalog["titles"][0]
    assert "seasons" not in catalog["titles"][0]
    assert catalog["titles"][0]["genres_en"] == ["Drama"]
    assert catalog["titles"][0]["dialect_en"] == "Saudi"
    assert catalog["titles"][0]["created_date"] is None
    assert catalog["titles"][0]["missing_arabic_title"] is None
    assert (docs_data / "catalog.json").exists()
    assert (data_dir / "shahid.sqlite.gz").exists()
    assert not (docs_data / "shahid.sqlite.gz").exists()
    assert not (docs_data / "shahid.sqlite").exists()
    assert not (docs_data / "state.json").exists()
    assert (tmp_path / "llms.txt").exists()
    assert (tmp_path / "docs" / "llms.txt").exists()
    llms = (tmp_path / "llms.txt").read_text(encoding="utf-8")
    assert "shahid.sqlite" in llms
    assert "releases/download/data-latest/shahid.sqlite.gz" in llms
    feed_path = tmp_path / "docs" / "feed.xml"
    assert feed_path.exists()
    assert "بنات الثانوي" in feed_path.read_text(encoding="utf-8")
    assert result["stats"]["series"] == 1
    assert result["stats"]["episodes"] == 1

    conn = sqlite3.connect(data_dir / "shahid.sqlite")
    try:
        tables = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        }
        indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type='index'").fetchall()
        }
        assert {"titles", "seasons", "episodes", "artwork", "genres", "people", "tmdb_matches"} <= tables
        assert {"idx_genres_title", "idx_people_title"} <= indexes
        assert conn.execute("SELECT title_ar FROM titles WHERE id=955713").fetchone()[0] == "بنات الثانوي"
        assert conn.execute("SELECT COUNT(*) FROM episodes").fetchone()[0] == 1
        kinds = {row[0] for row in conn.execute("SELECT kind FROM artwork").fetchall()}
        assert {"poster", "logo", "logo_png", "backdrop"} <= kinds
        columns = {row[1] for row in conn.execute("PRAGMA table_info(tmdb_matches)").fetchall()}
        assert "missing_arabic_title" in columns
    finally:
        conn.close()


def _clone_title(title_id: int, *, season_id: int, episode_id: int, complete: bool = True) -> dict:
    title = deepcopy(_title())
    title["id"] = title_id
    title["title_ar"] = f"عنوان {title_id}"
    title["title_en"] = f"Title {title_id}"
    title["shahid_url"] = f"https://shahid.mbc.net/ar/series/x/series-{title_id}"
    season = title["seasons"][0]
    season["id"] = season_id
    season["title_ar"] = title["title_ar"]
    season["title_en"] = title["title_en"]
    episode = season["episodes"][0]
    episode["id"] = episode_id
    episode["show_id"] = title_id
    episode["season_id"] = season_id
    if not complete:
        season["title_en"] = None
        season["playlist_id"] = None
        season["episode_count"] = 0
        episode["title_en"] = None
        episode["description_ar"] = None
        episode["duration"] = None
        episode["thumbnail"] = None
        episode["url"] = None
    return title


def test_sqlite_export_dedupes_duplicate_season_and_episode_ids(tmp_path: Path, capsys):
    first = _clone_title(100, season_id=500, episode_id=900, complete=False)
    second = _clone_title(200, season_id=500, episode_id=900, complete=True)
    sqlite_path = tmp_path / "shahid.sqlite"
    write_sqlite(sqlite_path, [second, first])
    captured = capsys.readouterr()
    assert "duplicate season ids" in captured.err
    assert "500 (title_ids 100 and 200)" in captured.err
    assert "duplicate episode ids" in captured.err
    assert "900 (title_ids 100 and 200)" in captured.err

    conn = sqlite3.connect(sqlite_path)
    try:
        seasons = conn.execute("SELECT id, title_id, title_en, playlist_id FROM seasons").fetchall()
        episodes = conn.execute("SELECT id, title_id, duration, url FROM episodes").fetchall()
        assert seasons == [(500, 200, "Title 200", "955715000051222")]
        assert episodes == [(900, 200, 2336, "https://shahid.mbc.net/ar/player/episodes/x/id-959536")]
        assert conn.execute("SELECT COUNT(*) FROM titles").fetchone()[0] == 2
    finally:
        conn.close()

    data_dir = tmp_path / "data"
    docs_data = tmp_path / "docs" / "data"
    (tmp_path / "docs").mkdir()
    export_outputs(
        data_dir=data_dir,
        docs_data_dir=docs_data,
        root=tmp_path,
        titles=[first, second],
        state=empty_state(),
        tmdb_enabled=False,
    )
    first_json = json.loads((data_dir / "titles" / "100.json").read_text(encoding="utf-8"))
    second_json = json.loads((data_dir / "titles" / "200.json").read_text(encoding="utf-8"))
    assert first_json["seasons"][0]["id"] == 500
    assert second_json["seasons"][0]["id"] == 500
    assert first_json["seasons"][0]["episodes"][0]["id"] == 900
    assert first_json["seasons"][0]["episodes"][0]["duration"] is None
    assert second_json["seasons"][0]["episodes"][0]["id"] == 900


def test_sqlite_export_keeps_first_duplicate_when_records_are_equally_complete(tmp_path: Path, capsys):
    first = _clone_title(100, season_id=500, episode_id=900, complete=True)
    second = _clone_title(200, season_id=500, episode_id=900, complete=True)
    sqlite_path = tmp_path / "shahid.sqlite"
    write_sqlite(sqlite_path, [second, first])
    captured = capsys.readouterr()
    assert "title_ids 100 and 200" in captured.err

    conn = sqlite3.connect(sqlite_path)
    try:
        assert conn.execute("SELECT title_id FROM seasons WHERE id=500").fetchone()[0] == 100
        assert conn.execute("SELECT title_id FROM episodes WHERE id=900").fetchone()[0] == 100
    finally:
        conn.close()


def test_llms_txt_documents_schema_without_tmdb_key():
    text = render_llms_txt({"total_titles": 3, "episodes": 9, "last_updated": "now"})
    assert "TMDB_API_KEY" in text
    assert "catalog.json" in text
    assert "logo_png" in text
    assert "AGENTS.md" in text
    assert "seasons, episodes, and removals" in text
    assert "available = 1" in text
    assert "releases/download/data-latest/shahid.sqlite.gz" in text
    assert "docs/feed.xml" in text
    assert "schema/catalog.schema.json" in text
    assert "--mode validate" in text

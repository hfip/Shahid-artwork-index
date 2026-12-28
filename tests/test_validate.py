import json
from pathlib import Path

from shahid_index.cli import main as cli_main
from shahid_index.store import catalog_entry, build_stats
from shahid_index.validate import validate_dataset


def _title(**overrides):
    record = {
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
        "player_url": "https://shahid.mbc.net/ar/series/x/series-955713",
        "created_date": "2022-10-05T21:00:00+0000",
        "modified_date": "2026-12-16T07:38:33+0000",
        "content_original_language": "ar",
        "first_seen": "2026-12-27T00:00:00Z",
        "last_seen": "2026-12-27T00:00:00Z",
        "removed_at": None,
        "artwork": {
            "poster": "https://shahid.mbc.net/mediaObject/poster",
            "logo": "https://shahid.mbc.net/mediaObject/logo",
            "logo_png": "https://shahid.mbc.net/mediaObject/logo?type=png",
            "backdrop": "https://shahid.mbc.net/mediaObject/hero",
            "thumbnail": "https://shahid.mbc.net/mediaObject/thumb",
            "landscape_clean": None,
            "poster_clean": None,
            "has_poster": True,
            "has_logo": True,
            "has_backdrop": True,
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
                        "created_date": "2022-10-05T21:00:00+0000",
                        "release_date": None,
                    }
                ],
            }
        ],
    }
    record.update(overrides)
    return record


def _write_dataset(root: Path, title: dict | None = None) -> Path:
    title = title or _title()
    data_dir = root / "data"
    titles_dir = data_dir / "titles"
    titles_dir.mkdir(parents=True)
    generated_at = "2026-12-28T01:28:18Z"
    catalog_titles = [catalog_entry(title)]
    catalog = {"generated_at": generated_at, "count": 1, "titles": catalog_titles}
    stats = build_stats([title], tmdb_enabled=False, generated_at=generated_at)
    recent = {
        "generated_at": generated_at,
        "count": 1,
        "items": [
            {
                "id": title["id"],
                "kind": "episode",
                "episode_id": 959536,
                "title_ar": title["title_ar"],
                "episode_title": "الحلقة 1",
                "detected_at": generated_at,
                "message_ar": "حلقة جديدة",
            }
        ],
    }
    (data_dir / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    (data_dir / "stats.json").write_text(json.dumps(stats), encoding="utf-8")
    (data_dir / "recent.json").write_text(json.dumps(recent), encoding="utf-8")
    (titles_dir / f"{title['id']}.json").write_text(json.dumps(title), encoding="utf-8")
    schema_src = Path(__file__).resolve().parents[1] / "schema"
    schema_dst = root / "schema"
    schema_dst.mkdir()
    for path in schema_src.glob("*.schema.json"):
        (schema_dst / path.name).write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
    return data_dir


def test_valid_dataset_passes(tmp_path: Path):
    _write_dataset(tmp_path)
    result = validate_dataset(tmp_path)
    assert result["ok"] is True
    assert result["errors"] == []
    assert result["titles"] == 1


def test_missing_title_ar_fails(tmp_path: Path):
    data_dir = _write_dataset(tmp_path)
    path = data_dir / "titles" / "955713.json"
    title = json.loads(path.read_text(encoding="utf-8"))
    del title["title_ar"]
    path.write_text(json.dumps(title), encoding="utf-8")
    result = validate_dataset(tmp_path)
    assert result["ok"] is False
    assert any("title_ar" in error for error in result["errors"])


def test_non_http_artwork_url_fails(tmp_path: Path):
    data_dir = _write_dataset(tmp_path)
    path = data_dir / "titles" / "955713.json"
    title = json.loads(path.read_text(encoding="utf-8"))
    title["artwork"]["poster"] = "ftp://example.invalid/poster.jpg"
    path.write_text(json.dumps(title), encoding="utf-8")
    result = validate_dataset(tmp_path)
    assert result["ok"] is False
    assert any("poster" in error or "https?://" in error for error in result["errors"])


def test_duplicate_catalog_ids_fail_sanity_check(tmp_path: Path):
    data_dir = _write_dataset(tmp_path)
    catalog = json.loads((data_dir / "catalog.json").read_text(encoding="utf-8"))
    catalog["titles"].append(catalog["titles"][0])
    catalog["count"] = 2
    (data_dir / "catalog.json").write_text(json.dumps(catalog), encoding="utf-8")
    result = validate_dataset(tmp_path)
    assert result["ok"] is False
    assert any("duplicate" in error for error in result["errors"])


def test_validate_cli_and_main(tmp_path: Path, monkeypatch, capsys):
    _write_dataset(tmp_path)
    monkeypatch.setenv("SHAHID_INDEX_ROOT", str(tmp_path))
    assert cli_main(["--mode", "validate", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True


def test_committed_dataset_matches_schema():
    root = Path(__file__).resolve().parents[1]
    result = validate_dataset(root)
    assert result["ok"] is True, result["errors"]

from pathlib import Path

import pytest

from shahid_index.state import (
    StateError,
    apply_sitemap_diff,
    compact_resolved_ids,
    content_fingerprint,
    diff_sitemap_ids,
    empty_state,
    load_state,
    resolved_title_id,
    mark_product_unavailable,
    retry_unresolved_ids,
    unavailable_retry_due,
)


def test_diff_sitemap_ids_detects_added_and_removed():
    diff = diff_sitemap_ids([1, 2, 3], [2, 3, 4])
    assert diff["added"] == [4]
    assert diff["removed"] == [1]
    assert diff["unchanged"] == [2, 3]


def test_apply_sitemap_diff_queues_new_ids_and_keeps_history():
    state = empty_state()
    first = apply_sitemap_diff(state, movie_ids=[10], episode_ids=[20, 21], clip_ids=[30])
    assert first["added"] == [10, 20, 21, 30]
    assert state["pending_resolve_ids"] == [10, 20, 21, 30]

    state["resolved_ids"] = {"10": {"status": "ok", "title_id": 10}}
    state["pending_resolve_ids"] = []
    second = apply_sitemap_diff(state, movie_ids=[10, 11], episode_ids=[21], clip_ids=[30])
    assert second["added"] == [11]
    assert second["removed"] == [20]
    assert 11 in state["pending_resolve_ids"]
    assert 20 not in state["sitemap_episode_ids"]


def test_compact_resolved_ids_and_refresh_indexed_titles_on_new_episode():
    assert resolved_title_id({"title_id": 955713}) == 955713
    assert compact_resolved_ids({"20": {"title_id": 955713, "type": "SERIES"}, "21": 0}) == {
        "20": 955713,
        "21": 0,
    }

    state = empty_state()
    apply_sitemap_diff(state, movie_ids=[10], episode_ids=[20], clip_ids=[])
    state["resolved_ids"] = {"10": 10, "20": 955713}
    state["pending_resolve_ids"] = []
    state["titles"] = {
        "955713": {
            "id": 955713,
            "type": "SERIES",
            "title": "بنات الثانوي",
            "source_ids": [20],
            "indexed": True,
        }
    }
    state["discovery_complete"] = True
    diff = apply_sitemap_diff(state, movie_ids=[10], episode_ids=[20, 22], clip_ids=[])
    assert diff["added"] == [22]
    assert 22 in state["pending_resolve_ids"]
    assert state["discovery_complete"] is False

    state["pending_resolve_ids"] = []
    state["resolved_ids"]["22"] = 955713
    state["titles"]["955713"]["source_ids"] = [20, 22]
    state["titles"]["955713"]["indexed"] = True
    refresh = apply_sitemap_diff(state, movie_ids=[10], episode_ids=[20], clip_ids=[])
    assert refresh["removed"] == [22]
    assert 955713 in refresh["refresh_ids"]
    assert 955713 in state["pending_index_ids"]
    assert state["titles"]["955713"]["indexed"] is False


def test_fingerprint_ignores_unrelated_timestamp_fields():
    titles = [
        {
            "id": 1,
            "type": "MOVIE",
            "title_ar": "فيلم",
            "title_en": "Film",
            "year": 2020,
            "available": True,
            "artwork": {"poster": "p", "logo": "l", "backdrop": "b"},
            "season_count": 0,
            "episode_count": 0,
            "first_seen": "2026-01-01T00:00:00Z",
        }
    ]
    other = [dict(titles[0], first_seen="2026-12-27T00:00:00Z")]
    assert content_fingerprint(titles) == content_fingerprint(other)
    changed = [dict(titles[0], title_ar="فيلم آخر")]
    assert content_fingerprint(titles) != content_fingerprint(changed)
    described = [dict(titles[0], description_ar="وصف جديد")]
    assert content_fingerprint(titles) != content_fingerprint(described)


def test_fingerprint_includes_episode_details_and_ignores_episode_timestamps():
    title = {
        "id": 2,
        "type": "SERIES",
        "title_ar": "مسلسل",
        "available": True,
        "artwork": {"poster": "p", "logo": "l", "backdrop": "b"},
        "season_count": 1,
        "episode_count": 1,
        "last_seen": "2026-12-01T00:00:00Z",
        "seasons": [
            {
                "id": 20,
                "season_number": "1",
                "episodes": [
                    {
                        "id": 200,
                        "number": 1,
                        "title_ar": "الحلقة 1",
                        "title_en": "Episode 1",
                        "thumbnail": "https://example.test/thumb.jpg",
                        "available": True,
                        "first_seen": "2026-12-01T00:00:00Z",
                    }
                ],
            }
        ],
    }
    same = dict(title, last_seen="2026-12-27T00:00:00Z")
    same["seasons"] = [
        {
            "id": 20,
            "season_number": "1",
            "episodes": [
                dict(title["seasons"][0]["episodes"][0], first_seen="2026-12-27T00:00:00Z")
            ],
        }
    ]
    assert content_fingerprint([title]) == content_fingerprint([same])
    renamed = dict(title)
    renamed["seasons"] = [
        {
            "id": 20,
            "season_number": "1",
            "episodes": [dict(title["seasons"][0]["episodes"][0], title_ar="عنوان جديد")],
        }
    ]
    assert content_fingerprint([title]) != content_fingerprint([renamed])


def test_load_state_fails_loudly_on_corrupt_json(tmp_path: Path):
    path = tmp_path / "state.json"
    path.write_text("{not-json", encoding="utf-8")
    with pytest.raises(StateError, match="Corrupt crawl state"):
        load_state(path)


def test_daily_retries_ids_resolved_to_zero():
    state = empty_state()
    apply_sitemap_diff(state, movie_ids=[234985, 10], episode_ids=[], clip_ids=[])
    state["resolved_ids"] = {"234985": 0, "10": 10}
    state["pending_resolve_ids"] = []
    state["discovery_complete"] = True
    retried = retry_unresolved_ids(state, {234985, 10})
    assert retried == [234985]
    assert 234985 in state["pending_resolve_ids"]
    assert state["discovery_complete"] is False

    state["pending_resolve_ids"] = []
    state["discovery_complete"] = True
    diff = apply_sitemap_diff(
        state,
        movie_ids=[234985, 10],
        episode_ids=[],
        clip_ids=[],
        retry_unresolved=True,
    )
    assert 234985 in diff["retried_unresolved"]
    assert 234985 in state["pending_resolve_ids"]


def test_unavailable_ids_wait_for_seven_day_cooldown():
    state = empty_state()
    apply_sitemap_diff(state, movie_ids=[234985, 10], episode_ids=[], clip_ids=[])
    state["resolved_ids"] = {"234985": 0, "10": 10}
    state["pending_resolve_ids"] = []
    state["discovery_complete"] = True
    mark_product_unavailable(state, 234985, "2026-12-01T00:00:00Z")
    assert unavailable_retry_due(state, 234985, now="2026-12-05T00:00:00Z") is False
    retried = retry_unresolved_ids(state, {234985, 10}, now="2026-12-05T00:00:00Z")
    assert retried == []
    assert 234985 not in state["pending_resolve_ids"]
    later = retry_unresolved_ids(state, {234985, 10}, now="2026-12-08T00:00:00Z")
    assert later == [234985]
    assert 234985 in state["pending_resolve_ids"]


def test_lastmod_change_requeues_indexed_title():
    state = empty_state()
    apply_sitemap_diff(
        state,
        movie_ids=[10],
        episode_ids=[20],
        clip_ids=[],
        lastmods={10: "2026-12-01", 20: "2026-12-01"},
    )
    state["resolved_ids"] = {"10": 10, "20": 955713}
    state["pending_resolve_ids"] = []
    state["titles"] = {
        "955713": {
            "id": 955713,
            "type": "SERIES",
            "title": "بنات الثانوي",
            "source_ids": [20],
            "indexed": True,
        }
    }
    state["discovery_complete"] = True
    diff = apply_sitemap_diff(
        state,
        movie_ids=[10],
        episode_ids=[20],
        clip_ids=[],
        lastmods={10: "2026-12-01", 20: "2026-12-27"},
    )
    assert diff["lastmod_changed"] == [20]
    assert 955713 in diff["refresh_ids"]
    assert 955713 in state["pending_index_ids"]

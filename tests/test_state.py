from shahid_index.state import apply_sitemap_diff, content_fingerprint, diff_sitemap_ids, empty_state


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

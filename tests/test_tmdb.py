from shahid_index.tmdb import (
    POSTER_CHECK_VERSION,
    match_title,
    recheck_arabic_poster,
    tmdb_needs_poster_recheck,
    tmdb_needs_refresh,
)


class FakeTmdb:
    def __init__(self, posters=None, images_error=False):
        self.posters = posters if posters is not None else [{"iso_639_1": "en", "file_path": "/en.jpg"}]
        self.images_error = images_error
        self.image_calls = 0
        self.detail_calls = 0

    def search(self, media_type, query, year, language):
        if "Homecoming" in query or "سبايدر" in query:
            return [
                {
                    "id": 315635,
                    "title": "Spider-Man: Homecoming",
                    "original_title": "Spider-Man: Homecoming",
                    "release_date": "2017-07-05",
                    "poster_path": "/poster.jpg",
                }
            ]
        return []

    def details(self, media_type, tmdb_id, language="ar-SA", append_images=False):
        self.detail_calls += 1
        payload = {"id": tmdb_id, "overview": "", "poster_path": "/default-en.jpg", "title": "سبايدرمان"}
        if append_images and not self.images_error:
            payload["images"] = {"posters": list(self.posters)}
        return payload

    def images(self, media_type, tmdb_id):
        self.image_calls += 1
        if self.images_error:
            return None
        return {"posters": list(self.posters)}


HOMECOMING = {
    "type": "MOVIE",
    "title_ar": "سبايدرمان: العودة للوطن",
    "title_en": "Spider-Man: Homecoming",
    "year": 2017,
}


def test_tmdb_match_uses_english_title_and_year():
    result = match_title(FakeTmdb(), HOMECOMING)
    assert result["matched"] is True
    assert result["tmdb_id"] == 315635
    assert result["missing_arabic_overview"] is True
    assert result["missing_arabic_title"] is False
    assert result["confidence"] >= 0.82
    assert result["poster_check"] == POSTER_CHECK_VERSION


def test_tmdb_match_flags_missing_arabic_title_when_details_stay_latin():
    class LatinTitleTmdb(FakeTmdb):
        def details(self, media_type, tmdb_id, language="ar-SA", append_images=False):
            payload = {
                "id": tmdb_id,
                "overview": "",
                "poster_path": "/default-en.jpg",
                "title": "Spider-Man: Homecoming",
            }
            if append_images:
                payload["images"] = {"posters": list(self.posters)}
            return payload

    result = match_title(LatinTitleTmdb(), HOMECOMING)
    assert result["matched"] is True
    assert result["missing_arabic_title"] is True
    assert result["missing_arabic_overview"] is True


def test_tmdb_unmatched_result_includes_gap_fields():
    result = match_title(FakeTmdb(), {"type": "MOVIE", "title_en": "Unknown Film", "year": 1999})
    assert result["matched"] is False
    assert result["missing_arabic_title"] is None
    assert result["tmdb_id"] is None


def test_tmdb_needs_refresh_for_missing_or_stale_matches():
    assert tmdb_needs_refresh({"id": 1}) is True
    fresh = {
        "tmdb_id": 10,
        "tmdb": {
            "matched": True,
            "missing_arabic_title": False,
            "checked_at": "2026-12-20T00:00:00Z",
        },
    }
    assert tmdb_needs_refresh(fresh, now="2026-12-25T00:00:00Z") is False
    assert tmdb_needs_refresh(fresh, now="2027-01-25T00:00:00Z") is True
    unmatched = {
        "tmdb": {
            "matched": False,
            "checked_at": "2026-12-20T00:00:00Z",
        }
    }
    assert tmdb_needs_refresh(unmatched, now="2026-12-25T00:00:00Z") is False
    assert tmdb_needs_refresh(unmatched, now="2027-01-10T00:00:00Z") is True


def test_tmdb_match_without_client_is_skipped():
    assert match_title(None, {"type": "MOVIE", "title_en": "X"}) is None


def test_arabic_poster_missing_when_only_english_poster_exists():
    client = FakeTmdb(posters=[{"iso_639_1": "en", "file_path": "/en.jpg"}])
    result = match_title(client, HOMECOMING)
    assert result["missing_arabic_poster"] is True
    assert client.detail_calls == 1
    assert client.image_calls == 0


def test_arabic_poster_present_when_images_include_ar():
    client = FakeTmdb(
        posters=[
            {"iso_639_1": "en", "file_path": "/en.jpg"},
            {"iso_639_1": "ar", "file_path": "/ar.jpg"},
        ]
    )
    result = match_title(client, HOMECOMING)
    assert result["missing_arabic_poster"] is False


def test_arabic_poster_missing_when_no_posters():
    result = match_title(FakeTmdb(posters=[]), HOMECOMING)
    assert result["missing_arabic_poster"] is True


def test_arabic_poster_check_falls_back_to_images_endpoint():
    class DetailsWithoutImages(FakeTmdb):
        def details(self, media_type, tmdb_id, language="ar-SA", append_images=False):
            self.detail_calls += 1
            return {"id": tmdb_id, "overview": "وصف", "poster_path": "/default-en.jpg", "title": "سبايدرمان"}

    client = DetailsWithoutImages(posters=[{"iso_639_1": "ar", "file_path": "/ar.jpg"}])
    result = match_title(client, HOMECOMING)
    assert result["missing_arabic_poster"] is False
    assert client.image_calls == 1


def test_arabic_poster_error_keeps_previous_flag():
    client = FakeTmdb(images_error=True)
    previous = {"missing_arabic_poster": False, "matched": True, "tmdb_id": 315635}
    result = match_title(client, HOMECOMING, previous=previous)
    assert result["matched"] is True
    assert result["missing_arabic_poster"] is False
    assert "poster_check" not in result


def test_recheck_arabic_poster_uses_images_only():
    client = FakeTmdb(posters=[{"iso_639_1": "en", "file_path": "/en.jpg"}])
    title = {
        "type": "MOVIE",
        "tmdb_id": 315635,
        "tmdb": {
            "tmdb_id": 315635,
            "media_type": "movie",
            "matched": True,
            "missing_arabic_poster": False,
            "checked_at": "2026-12-20T00:00:00Z",
        },
    }
    assert tmdb_needs_poster_recheck(title) is True
    updated = recheck_arabic_poster(client, title)
    assert updated["missing_arabic_poster"] is True
    assert updated["poster_check"] == POSTER_CHECK_VERSION
    assert updated["checked_at"] == "2026-12-20T00:00:00Z"
    assert client.image_calls == 1
    assert client.detail_calls == 0
    title["tmdb"] = updated
    assert tmdb_needs_poster_recheck(title) is False


def test_recheck_arabic_poster_error_leaves_previous_value():
    client = FakeTmdb(images_error=True)
    title = {
        "type": "MOVIE",
        "tmdb_id": 315635,
        "tmdb": {
            "tmdb_id": 315635,
            "media_type": "movie",
            "matched": True,
            "missing_arabic_poster": False,
        },
    }
    assert recheck_arabic_poster(client, title) is None
    assert title["tmdb"]["missing_arabic_poster"] is False
    assert tmdb_needs_poster_recheck(title) is True

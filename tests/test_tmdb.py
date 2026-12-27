from shahid_index.tmdb import match_title


class FakeTmdb:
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

    def details(self, media_type, tmdb_id, language="ar-SA"):
        return {"id": tmdb_id, "overview": "", "poster_path": None, "title": "سبايدرمان"}


def test_tmdb_match_uses_english_title_and_year():
    result = match_title(
        FakeTmdb(),
        {
            "type": "MOVIE",
            "title_ar": "سبايدرمان: العودة للوطن",
            "title_en": "Spider-Man: Homecoming",
            "year": 2017,
        },
    )
    assert result["matched"] is True
    assert result["tmdb_id"] == 315635
    assert result["missing_arabic_overview"] is True
    assert result["confidence"] >= 0.82


def test_tmdb_match_without_client_is_skipped():
    assert match_title(None, {"type": "MOVIE", "title_en": "X"}) is None

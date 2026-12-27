from pathlib import Path

from shahid_index.sitemap import (
    arabic_child_sitemaps,
    is_arabic_catalog_sitemap,
    parse_sitemap_index,
    parse_urlset,
)
from shahid_index.textutil import extract_id_from_loc

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_sitemap_index_and_skip_livestream_and_english():
    xml_text = (FIXTURES / "sitemap_index.xml").read_text(encoding="utf-8")
    urls = parse_sitemap_index(xml_text)
    assert "https://shahid.mbc.net/sitemap-movies.xml" in urls
    arabic = arabic_child_sitemaps(urls)
    assert arabic == [
        "https://shahid.mbc.net/sitemap-movies.xml",
        "https://shahid.mbc.net/sitemap-series-episodes-0.xml",
        "https://shahid.mbc.net/sitemap-shows-episodes-0.xml",
        "https://shahid.mbc.net/sitemap-series-clips.xml",
        "https://shahid.mbc.net/sitemap-shows-clips.xml",
    ]
    assert not is_arabic_catalog_sitemap("https://shahid.mbc.net/sitemap-livestream.xml")
    assert not is_arabic_catalog_sitemap("https://shahid.mbc.net/sitemap-en-movies.xml")


def test_parse_movie_and_episode_ids_and_strip_null_tags():
    movies = parse_urlset((FIXTURES / "sitemap_movies.xml").read_text(encoding="utf-8"), kind="movie")
    assert len(movies) == 1
    assert movies[0].product_id == 1020654
    assert movies[0].title == "Spider-Man: Homecoming"
    assert movies[0].tags == ["توم هولاند"]
    assert movies[0].duration == 7680

    episodes = parse_urlset(
        (FIXTURES / "sitemap_episodes.xml").read_text(encoding="utf-8"), kind="episode"
    )
    assert [item.product_id for item in episodes] == [959736, 959536]
    assert extract_id_from_loc(episodes[0].loc) == 959736

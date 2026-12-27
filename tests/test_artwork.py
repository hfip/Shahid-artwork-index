from shahid_index.artwork import extract_artwork, logo_png_url, normalize_image_url


TEMPLATE = (
    "https://shahid.mbc.net/mediaObject/82e1f217-3abd-44d4-8b03-1e3b3002a36c"
    "?height={height}&width={width}&croppingPoint={croppingPoint}&version=1"
)


def test_strip_template_placeholders():
    clean = normalize_image_url(TEMPLATE)
    assert clean == "https://shahid.mbc.net/mediaObject/82e1f217-3abd-44d4-8b03-1e3b3002a36c"
    assert "{height}" not in clean
    assert "width=" not in clean


def test_logo_png_query():
    png = logo_png_url(TEMPLATE)
    assert png == "https://shahid.mbc.net/mediaObject/82e1f217-3abd-44d4-8b03-1e3b3002a36c?type=png"
    assert normalize_image_url(png, png=True) == png


def test_extract_artwork_uses_hero_then_thumbnail_fallback():
    show = {
        "logoTitleImage": TEMPLATE,
        "image": {
            "posterImage": TEMPLATE,
            "thumbnailImage": "https://shahid.mbc.net/mediaObject/thumb?height={height}&width={width}&croppingPoint={croppingPoint}&version=1",
        },
    }
    art = extract_artwork(show)
    assert art["poster"].endswith("82e1f217-3abd-44d4-8b03-1e3b3002a36c")
    assert art["logo_png"].endswith("?type=png")
    assert art["backdrop"] == "https://shahid.mbc.net/mediaObject/thumb"
    assert art["has_poster"] and art["has_logo"] and art["has_backdrop"]

    movie = {
        "posterImage": TEMPLATE,
        "logoTitleImage": "https://shahid.mbc.net/mediaObject/logo",
        "image": {
            "heroSliderImage": "https://shahid.mbc.net/mediaObject/hero.jpg?height={height}&width={width}&croppingPoint={croppingPoint}&version=1"
        },
    }
    movie_art = extract_artwork(movie, is_movie=True)
    assert movie_art["backdrop"] == "https://shahid.mbc.net/mediaObject/hero.jpg"

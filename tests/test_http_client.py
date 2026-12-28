import io
import urllib.error

from shahid_index.http_client import HttpClient, HttpError


class FakeResponse:
    def __init__(self, body: bytes, status: int = 200):
        self._body = body
        self.status = status
        self.headers = {}

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_get_json_retries_html_challenge_then_parses_object():
    bodies = [
        b"<html><body>challenge</body></html>",
        b'{"ok": true, "id": 7}',
    ]
    calls = {"n": 0}

    def opener(request, timeout=None):
        index = min(calls["n"], len(bodies) - 1)
        calls["n"] += 1
        return FakeResponse(bodies[index])

    client = HttpClient(max_retries=3, pause=0, opener=opener, sleeper=lambda _delay: None)
    payload = client.get_json("https://example.test/product")
    assert payload == {"ok": True, "id": 7}
    assert calls["n"] == 2


def test_get_json_raises_after_repeated_invalid_json():
    def opener(request, timeout=None):
        return FakeResponse(b"<html>blocked</html>")

    client = HttpClient(max_retries=3, pause=0, opener=opener, sleeper=lambda _delay: None)
    try:
        client.get_json("https://example.test/product")
    except HttpError as exc:
        assert exc.status == 0
        assert "exhausted retries" in str(exc)
    else:
        raise AssertionError("expected HttpError")


def test_get_json_does_not_retry_http_400():
    calls = {"n": 0}

    def opener(request, timeout=None):
        calls["n"] += 1
        raise urllib.error.HTTPError(
            request.full_url,
            400,
            "Bad Request",
            hdrs=None,
            fp=io.BytesIO(b'{"faults":[{"responseCode":400}]}'),
        )

    client = HttpClient(max_retries=5, pause=0, opener=opener, sleeper=lambda _delay: None)
    try:
        client.get_json("https://example.test/product/ids")
    except HttpError as exc:
        assert exc.status == 400
        assert exc.permanent_client_error is True
    else:
        raise AssertionError("expected HttpError")
    assert calls["n"] == 1


def test_get_json_does_not_retry_http_404():
    calls = {"n": 0}

    def opener(request, timeout=None):
        calls["n"] += 1
        raise urllib.error.HTTPError(
            request.full_url,
            404,
            "Not Found",
            hdrs=None,
            fp=io.BytesIO(b"missing"),
        )

    client = HttpClient(max_retries=4, pause=0, opener=opener, sleeper=lambda _delay: None)
    try:
        client.get("https://example.test/missing")
    except HttpError as exc:
        assert exc.status == 404
    else:
        raise AssertionError("expected HttpError")
    assert calls["n"] == 1


def test_get_json_retries_http_429():
    calls = {"n": 0}

    def opener(request, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            raise urllib.error.HTTPError(
                request.full_url,
                429,
                "Too Many Requests",
                hdrs=None,
                fp=io.BytesIO(b"slow down"),
            )
        return FakeResponse(b'{"ok": true}')

    client = HttpClient(max_retries=3, pause=0, opener=opener, sleeper=lambda _delay: None)
    assert client.get_json("https://example.test/product") == {"ok": True}
    assert calls["n"] == 2


def test_per_url_attempt_cap_stops_retries():
    calls = {"n": 0}

    def opener(request, timeout=None):
        calls["n"] += 1
        raise urllib.error.URLError("timed out")

    client = HttpClient(
        max_retries=5,
        max_attempts_per_url=2,
        pause=0,
        opener=opener,
        sleeper=lambda _delay: None,
    )
    try:
        client.get("https://example.test/slow")
    except HttpError as exc:
        assert exc.status == 0
    else:
        raise AssertionError("expected HttpError")
    assert calls["n"] == 2
    try:
        client.get("https://example.test/slow")
    except HttpError as exc:
        assert "per-URL attempt cap" in str(exc)
    else:
        raise AssertionError("expected HttpError")
    assert calls["n"] == 2

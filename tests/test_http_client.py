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

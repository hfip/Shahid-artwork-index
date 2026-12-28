from __future__ import annotations

import http.client
import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from shahid_index.config import (
    DEFAULT_CONNECT_TIMEOUT,
    DEFAULT_HTTP_RETRIES,
    DEFAULT_READ_TIMEOUT,
    MAX_ATTEMPTS_PER_URL,
    USER_AGENT,
)


class HttpError(RuntimeError):
    def __init__(self, url: str, status: int, message: str):
        super().__init__(f"{status} for {url}: {message}")
        self.url = url
        self.status = status

    @property
    def retryable(self) -> bool:
        if self.status == 0:
            return True
        if self.status == 429 or self.status >= 500:
            return True
        return False

    @property
    def permanent_client_error(self) -> bool:
        return 400 <= self.status < 500 and self.status != 429


def _timed_connection(base: type, connect_timeout: float, read_timeout: float) -> type:
    class TimedConnection(base):  # type: ignore[valid-type,misc]
        def connect(self) -> None:
            self.timeout = connect_timeout
            super().connect()
            if self.sock is not None:
                self.sock.settimeout(read_timeout)

    TimedConnection.__name__ = f"Timed{base.__name__}"
    return TimedConnection


def build_timeout_opener(
    connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
    read_timeout: float = DEFAULT_READ_TIMEOUT,
):
    """Return an opener that applies separate connect and read socket timeouts."""

    class TimedHTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req):  # noqa: ANN001
            return self.do_open(
                _timed_connection(http.client.HTTPConnection, connect_timeout, read_timeout),
                req,
            )

    class TimedHTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):  # noqa: ANN001
            return self.do_open(
                _timed_connection(http.client.HTTPSConnection, connect_timeout, read_timeout),
                req,
            )

    opener = urllib.request.build_opener(TimedHTTPHandler, TimedHTTPSHandler)
    hard_timeout = max(connect_timeout, 0) + max(read_timeout, 0)

    def open_url(request, timeout=None):  # noqa: ANN001
        return opener.open(request, timeout=hard_timeout if timeout is None else timeout)

    return open_url


class HttpClient:
    """Stdlib HTTP client with retries, polite rate limiting, and hard timeouts."""

    def __init__(
        self,
        timeout: float | None = None,
        max_retries: int = DEFAULT_HTTP_RETRIES,
        pause: float = 0.22,
        opener: Any | None = None,
        sleeper=time.sleep,
        connect_timeout: float = DEFAULT_CONNECT_TIMEOUT,
        read_timeout: float = DEFAULT_READ_TIMEOUT,
        max_attempts_per_url: int = MAX_ATTEMPTS_PER_URL,
    ):
        self.connect_timeout = float(connect_timeout)
        self.read_timeout = float(timeout if timeout is not None else read_timeout)
        self.timeout = self.connect_timeout + self.read_timeout
        self.max_retries = max(1, int(max_retries))
        self.max_attempts_per_url = max(1, int(max_attempts_per_url))
        self.pause = pause
        self.opener = opener or build_timeout_opener(self.connect_timeout, self.read_timeout)
        self.sleeper = sleeper
        self._last_request_at = 0.0
        self._throttle_lock = threading.Lock()
        self._url_attempts: dict[str, int] = {}
        self._url_lock = threading.Lock()

    def get_json(self, url: str, headers: dict[str, str] | None = None) -> Any:
        return self._request(url, headers=headers, parse_json=True)

    def get_text(self, url: str, headers: dict[str, str] | None = None) -> str:
        body, _ = self.get(url, headers=headers)
        return body.decode("utf-8", "replace")

    def get(
        self, url: str, headers: dict[str, str] | None = None
    ) -> tuple[bytes, dict[str, str]]:
        return self._request(url, headers=headers, parse_json=False)

    def _request(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        *,
        parse_json: bool,
    ) -> Any:
        merged = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json, text/javascript, text/xml, text/html;q=0.9, */*;q=0.8",
            "Accept-Language": "ar-SA,ar;q=0.9,en;q=0.6",
        }
        if headers:
            merged.update(headers)

        last_error: Exception | None = None
        attempts = min(self.max_retries, self._remaining_url_attempts(url))
        if attempts <= 0:
            raise HttpError(url, 0, "exhausted retries: per-URL attempt cap reached")

        for attempt in range(attempts):
            self._throttle()
            self._count_url_attempt(url)
            request = urllib.request.Request(url, headers=merged)
            try:
                with self.opener(request, timeout=self.timeout) as response:
                    status = getattr(response, "status", 200)
                    raw_headers = {
                        k.lower(): v for k, v in getattr(response, "headers", {}).items()
                    }
                    body = response.read()
                    if status == 429:
                        last_error = HttpError(url, 429, "rate limited")
                        self._sleep_retry(raw_headers, attempt)
                        continue
                    if status >= 400:
                        raise HttpError(url, status, body[:200].decode("utf-8", "replace"))
                    if parse_json:
                        try:
                            return self._parse_json_body(body)
                        except json.JSONDecodeError as exc:
                            last_error = exc
                            self.sleeper(min(2**attempt, 16))
                            continue
                    return body, raw_headers
            except urllib.error.HTTPError as exc:
                raw_headers = {k.lower(): v for k, v in (exc.headers or {}).items()}
                body = b""
                try:
                    body = exc.read() or b""
                except Exception:
                    body = b""
                if exc.code == 429 or exc.code >= 500:
                    last_error = exc
                    self._sleep_retry(raw_headers, attempt)
                    continue
                raise HttpError(
                    url, exc.code, body[:200].decode("utf-8", "replace") or str(exc.reason)
                ) from exc
            except HttpError:
                raise
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                self.sleeper(min(2**attempt, 16))
        raise HttpError(url, 0, f"exhausted retries: {last_error}")

    def _parse_json_body(self, body: bytes) -> Any:
        text = body.decode("utf-8", "replace").strip()
        if not text:
            return {}
        return json.loads(text)

    def _remaining_url_attempts(self, url: str) -> int:
        with self._url_lock:
            used = self._url_attempts.get(url, 0)
        return self.max_attempts_per_url - used

    def _count_url_attempt(self, url: str) -> None:
        with self._url_lock:
            self._url_attempts[url] = self._url_attempts.get(url, 0) + 1

    def _throttle(self) -> None:
        wait = 0.0
        with self._throttle_lock:
            now = time.monotonic()
            if self.pause <= 0:
                self._last_request_at = now
            else:
                elapsed = now - self._last_request_at
                if elapsed < self.pause:
                    wait = self.pause - elapsed
                    self._last_request_at = now + wait
                else:
                    self._last_request_at = now
        if wait > 0:
            self.sleeper(wait)

    def _sleep_retry(self, headers: dict[str, str], attempt: int) -> None:
        retry_after = headers.get("retry-after")
        delay = None
        if retry_after:
            try:
                delay = float(retry_after)
            except ValueError:
                delay = None
        if delay is None:
            delay = min(2**attempt, 30)
        self.sleeper(max(delay, 0.5))


def encode_query(url: str, params: dict[str, Any]) -> str:
    filtered = {k: v for k, v in params.items() if v is not None and v != ""}
    return f"{url}?{urllib.parse.urlencode(filtered, doseq=True)}"

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx
import pytest

from fpl.application.ports.http import (
    HttpConnectionError,
    HttpRequest,
    HttpRequestError,
    HttpResponseTooLargeError,
    HttpTimeoutError,
)
from fpl.infrastructure.http import HttpxTransport, RetryPolicy, TimeoutPolicy

URL = "https://fantasy.premierleague.com/api/bootstrap-static/"


class RecordingSleep:
    def __init__(self) -> None:
        self.calls: list[float] = []

    def __call__(self, seconds: float) -> None:
        self.calls.append(seconds)


class FixedJitter:
    def __init__(self, value: float) -> None:
        self.value = value

    def uniform(self, low: float, high: float) -> float:
        return self.value


class ChunkStream(httpx.SyncByteStream):
    def __iter__(self) -> Any:
        yield b"x" * 60
        yield b"x" * 60


def request(max_response_bytes: int = 1024) -> HttpRequest:
    return HttpRequest(url=URL, max_response_bytes=max_response_bytes)


def retry_policy(
    *,
    max_attempts: int = 3,
    base_delay: float = 0.01,
    max_delay: float = 0.5,
    jitter: float = 0.0,
) -> RetryPolicy:
    return RetryPolicy(
        max_attempts=max_attempts,
        base_delay_seconds=base_delay,
        max_delay_seconds=max_delay,
        jitter_fraction=jitter,
    )


def build_transport(
    handler: Callable[[httpx.Request], httpx.Response],
    *,
    retry: RetryPolicy | None = None,
    sleep: RecordingSleep | None = None,
    jitter: FixedJitter | None = None,
    clock: Callable[[], datetime] | None = None,
) -> tuple[HttpxTransport, RecordingSleep]:
    recorder = sleep or RecordingSleep()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    transport = HttpxTransport(
        client=client,
        timeout=TimeoutPolicy(),
        retry=retry or retry_policy(),
        sleep=recorder,
        random_source=jitter or FixedJitter(0.0),
        clock=clock,
    )
    return transport, recorder


def test_a_successful_response_is_returned_with_its_body_and_headers() -> None:
    transport, sleeps = build_transport(
        lambda _: httpx.Response(
            200,
            content=b'{"ok": true}',
            headers={"content-type": "application/json"},
        )
    )

    response = transport.get(request())

    assert response.status_code == 200
    assert response.content == b'{"ok": true}'
    assert response.headers["content-type"] == "application/json"
    assert sleeps.calls == []


def test_the_request_sends_a_descriptive_user_agent() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(request.headers)
        return httpx.Response(200, content=b"{}")

    transport, _ = build_transport(handler)
    transport.get(request())

    assert "fpl-autonomous-system/" in seen["user-agent"]
    assert "Mozilla" not in seen["user-agent"]


def test_a_transient_server_error_is_retried_then_succeeds() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503, content=b"unavailable")
        return httpx.Response(200, content=b"{}")

    transport, sleeps = build_transport(handler)

    response = transport.get(request())

    assert response.status_code == 200
    assert len(calls) == 2
    assert sleeps.calls == [0.01]


def test_a_client_error_is_not_retried() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(404, content=b"missing")

    transport, sleeps = build_transport(handler)

    response = transport.get(request())

    assert response.status_code == 404
    assert len(calls) == 1
    assert sleeps.calls == []


def test_retry_after_is_respected_for_a_rate_limit() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(429, headers={"Retry-After": "2"}, content=b"")
        return httpx.Response(200, content=b"{}")

    transport, sleeps = build_transport(handler)

    response = transport.get(request())

    assert response.status_code == 200
    assert sleeps.calls == [2.0]


def test_retry_after_accepts_an_http_date() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(
                503,
                headers={"Retry-After": "Thu, 04 Dec 2026 20:00:03 GMT"},
                content=b"",
            )
        return httpx.Response(200, content=b"{}")

    transport, sleeps = build_transport(
        handler,
        clock=lambda: datetime(2026, 12, 4, 20, 0, 0, tzinfo=UTC),
    )

    transport.get(request())

    assert sleeps.calls == [3.0]


def test_a_malformed_retry_after_falls_back_to_backoff() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(
                503,
                headers={"Retry-After": "not-a-date"},
                content=b"",
            )
        return httpx.Response(200, content=b"{}")

    transport, sleeps = build_transport(handler)

    transport.get(request())

    assert sleeps.calls == [0.01]


def test_jitter_is_applied_to_the_retry_delay() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            return httpx.Response(503, content=b"")
        return httpx.Response(200, content=b"{}")

    transport, sleeps = build_transport(
        handler,
        retry=retry_policy(base_delay=1.0, max_delay=10.0, jitter=0.5),
        jitter=FixedJitter(1.0),
    )

    transport.get(request())

    assert sleeps.calls == [1.5]


def test_the_maximum_number_of_attempts_is_respected() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(500, content=b"error")

    transport, sleeps = build_transport(
        handler,
        retry=retry_policy(max_attempts=2),
    )

    response = transport.get(request())

    assert response.status_code == 500
    assert len(calls) == 2
    assert sleeps.calls == [0.01]


def test_a_connection_error_is_retried_then_succeeds() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        if len(calls) == 1:
            raise httpx.ConnectError("connection refused", request=request)
        return httpx.Response(200, content=b"{}")

    transport, _ = build_transport(handler)

    response = transport.get(request())

    assert response.status_code == 200
    assert len(calls) == 2


def test_exhausted_connection_errors_are_translated() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        raise httpx.ConnectError("connection refused", request=request)

    transport, _ = build_transport(
        handler,
        retry=retry_policy(max_attempts=2),
    )

    with pytest.raises(HttpConnectionError):
        transport.get(request())

    assert len(calls) == 2


def test_a_read_timeout_is_translated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("too slow", request=request)

    transport, _ = build_transport(
        handler,
        retry=retry_policy(max_attempts=1),
    )

    with pytest.raises(HttpTimeoutError):
        transport.get(request())


def test_a_connect_timeout_is_translated() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("too slow", request=request)

    transport, _ = build_transport(
        handler,
        retry=retry_policy(max_attempts=1),
    )

    with pytest.raises(HttpTimeoutError):
        transport.get(request())


def test_a_non_retryable_request_error_is_translated_without_retry() -> None:
    calls: list[int] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        raise httpx.UnsupportedProtocol("unsupported", request=request)

    transport, sleeps = build_transport(handler)

    with pytest.raises(HttpRequestError):
        transport.get(request())

    assert len(calls) == 1
    assert sleeps.calls == []


def test_a_declared_oversized_response_is_rejected_before_reading() -> None:
    transport, _ = build_transport(lambda _: httpx.Response(200, content=b"x" * 100))

    with pytest.raises(HttpResponseTooLargeError):
        transport.get(request(max_response_bytes=50))


def test_an_oversized_streamed_response_is_rejected() -> None:
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=ChunkStream())

    transport, _ = build_transport(handler)

    with pytest.raises(HttpResponseTooLargeError):
        transport.get(request(max_response_bytes=50))


def test_an_oversized_response_is_not_retried() -> None:
    calls: list[int] = []

    def handler(_: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(200, content=b"x" * 100)

    transport, _ = build_transport(handler)

    with pytest.raises(HttpResponseTooLargeError):
        transport.get(request(max_response_bytes=50))

    assert len(calls) == 1

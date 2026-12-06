"""HTTP transport and policies implemented with HTTPX.

HTTPX-specific details stay in this module. The rest of the application only
sees the transport-neutral contracts in :mod:`fpl.application.ports.http`.
Timeouts, retries, jitter and response-size limits are explicit configuration so
they can be reviewed and changed without touching business logic.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from typing import Protocol

import httpx

from fpl.application.ports.http import (
    HttpConnectionError,
    HttpRequest,
    HttpRequestError,
    HttpResponse,
    HttpResponseTooLargeError,
    HttpTimeoutError,
)

APPLICATION_NAME = "fpl-autonomous-system"
APPLICATION_VERSION = "0.1.0"
DEFAULT_USER_AGENT = f"{APPLICATION_NAME}/{APPLICATION_VERSION}"

_RETRYABLE_STATUSES = frozenset({408, 429, 500, 502, 503, 504})

# A server may request an arbitrary wait in ``Retry-After``. Honour realistic
# values without allowing a single response to block the worker indefinitely.
MAX_RETRY_AFTER_SECONDS = 60.0


class RandomSource(Protocol):
    """The part of a random source needed to add bounded jitter."""

    def uniform(self, low: float, high: float) -> float:
        """Return a random float between ``low`` and ``high``."""
        ...


def _finite_number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number")
    return number


def _positive_number(value: object, name: str) -> float:
    number = _finite_number(value, name)
    if number <= 0:
        raise ValueError(f"{name} must be positive")
    return number


@dataclass(frozen=True)
class TimeoutPolicy:
    """Separate HTTPX timeouts for each phase of a request.

    Initial values are deliberately conservative: the FPL bootstrap payload is
    a single large read, so the read timeout is larger than the connect and pool
    timeouts, while none of them may block indefinitely.
    """

    connect: float = 5.0
    read: float = 10.0
    write: float = 10.0
    pool: float = 5.0

    def __post_init__(self) -> None:
        for name in ("connect", "read", "write", "pool"):
            object.__setattr__(
                self,
                name,
                _positive_number(getattr(self, name), name),
            )

    def as_httpx_timeout(self) -> httpx.Timeout:
        """Translate the policy into the HTTPX representation."""
        return httpx.Timeout(
            connect=self.connect,
            read=self.read,
            write=self.write,
            pool=self.pool,
        )


@dataclass(frozen=True)
class RetryPolicy:
    """Bounded exponential retries with optional jitter and ``Retry-After``."""

    max_attempts: int = 3
    base_delay_seconds: float = 0.5
    max_delay_seconds: float = 8.0
    jitter_fraction: float = 0.25

    def __post_init__(self) -> None:
        if (
            isinstance(self.max_attempts, bool)
            or not isinstance(self.max_attempts, int)
            or self.max_attempts <= 0
        ):
            raise ValueError("max_attempts must be a positive integer")

        base = _positive_number(self.base_delay_seconds, "base_delay_seconds")
        maximum = _positive_number(self.max_delay_seconds, "max_delay_seconds")
        if maximum < base:
            raise ValueError("max_delay_seconds must not be below base_delay_seconds")
        object.__setattr__(self, "base_delay_seconds", base)
        object.__setattr__(self, "max_delay_seconds", maximum)

        jitter = _finite_number(self.jitter_fraction, "jitter_fraction")
        if not 0.0 <= jitter <= 1.0:
            raise ValueError("jitter_fraction must be between 0 and 1")
        object.__setattr__(self, "jitter_fraction", jitter)

    def should_retry_status(self, status_code: int) -> bool:
        """Return whether a response status is worth retrying."""
        return status_code in _RETRYABLE_STATUSES

    def delay_for(
        self,
        *,
        completed_attempts: int,
        retry_after: float | None,
        jitter: float,
    ) -> float:
        """Return the delay before the next attempt, capped by the policy."""
        if isinstance(completed_attempts, bool) or completed_attempts < 1:
            raise ValueError("completed_attempts must be at least one")

        if retry_after is not None:
            return min(max(retry_after, 0.0), self.max_delay_seconds)

        if isinstance(jitter, bool) or not isinstance(jitter, (int, float)):
            raise ValueError("jitter must be a number between -1 and 1")
        bounded_jitter = min(max(float(jitter), -1.0), 1.0)
        exponential = self.base_delay_seconds * (2 ** (completed_attempts - 1))
        jittered = exponential * (1.0 + self.jitter_fraction * bounded_jitter)
        return min(jittered, self.max_delay_seconds)


def build_user_agent(contact: str | None = None) -> str:
    """Build an honest application User-Agent without browser impersonation."""
    if contact is None:
        return DEFAULT_USER_AGENT
    if not isinstance(contact, str) or not contact.strip():
        raise ValueError("contact must be a non-blank string")
    if any(ord(character) < 32 or ord(character) == 127 for character in contact):
        raise ValueError("contact must not contain control characters")
    return f"{DEFAULT_USER_AGENT} ({contact})"


class HttpxTransport:
    """HTTPX-backed implementation of the application transport contract."""

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        timeout: TimeoutPolicy | None = None,
        retry: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
        random_source: RandomSource | None = None,
        clock: Callable[[], datetime] | None = None,
        contact: str | None = None,
    ) -> None:
        self._client = client if client is not None else httpx.Client()
        self._user_agent = build_user_agent(contact)
        self._timeout = timeout if timeout is not None else TimeoutPolicy()
        self._retry = retry if retry is not None else RetryPolicy()
        self._sleep = sleep
        self._random = (
            random_source if random_source is not None else random.SystemRandom()
        )
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))

    def get(self, request: HttpRequest) -> HttpResponse:
        """Retrieve ``request`` with bounded retries and a size-checked body."""
        headers = {"User-Agent": self._user_agent}
        headers.update(request.headers)

        for attempt in range(1, self._retry.max_attempts + 1):
            try:
                response = self._get_once(request, headers)
            except HttpResponseTooLargeError:
                raise
            except httpx.TimeoutException as exc:
                if attempt >= self._retry.max_attempts:
                    raise HttpTimeoutError(str(exc)) from exc
                self._sleep(self._delay(attempt, retry_after=None))
                continue
            except httpx.ConnectError as exc:
                if attempt >= self._retry.max_attempts:
                    raise HttpConnectionError(str(exc)) from exc
                self._sleep(self._delay(attempt, retry_after=None))
                continue
            except httpx.RequestError as exc:
                raise HttpRequestError(str(exc)) from exc

            if (
                self._retry.should_retry_status(response.status_code)
                and attempt < self._retry.max_attempts
            ):
                retry_after = self._retry_after_seconds(
                    response.headers.get("retry-after")
                )
                self._sleep(self._delay(attempt, retry_after=retry_after))
                continue
            return response

        raise AssertionError("retry loop must return or raise")

    def _get_once(
        self,
        request: HttpRequest,
        headers: Mapping[str, str],
    ) -> HttpResponse:
        with self._client.stream(
            "GET",
            request.url,
            headers=dict(headers),
            timeout=self._timeout.as_httpx_timeout(),
        ) as response:
            declared_length = self._declared_content_length(response)
            if (
                declared_length is not None
                and declared_length > request.max_response_bytes
            ):
                raise HttpResponseTooLargeError(
                    f"Declared response size {declared_length} exceeds "
                    f"{request.max_response_bytes} bytes"
                )

            body = bytearray()
            for chunk in response.iter_bytes():
                if len(body) + len(chunk) > request.max_response_bytes:
                    raise HttpResponseTooLargeError(
                        f"Response body exceeds {request.max_response_bytes} bytes"
                    )
                body.extend(chunk)

            return HttpResponse(
                status_code=response.status_code,
                headers=dict(response.headers),
                content=bytes(body),
            )

    @staticmethod
    def _declared_content_length(response: httpx.Response) -> int | None:
        value = response.headers.get("content-length")
        if value is None:
            return None
        try:
            length = int(value)
        except ValueError:
            return None
        return length if length >= 0 else None

    def _delay(self, completed_attempts: int, retry_after: float | None) -> float:
        if retry_after is not None:
            return min(max(retry_after, 0.0), MAX_RETRY_AFTER_SECONDS)
        jitter = self._random.uniform(-1.0, 1.0)
        return self._retry.delay_for(
            completed_attempts=completed_attempts,
            retry_after=None,
            jitter=jitter,
        )

    def _retry_after_seconds(self, value: str | None) -> float | None:
        if value is None:
            return None
        candidate = value.strip()
        if not candidate:
            return None

        try:
            seconds = float(candidate)
        except ValueError:
            seconds = None
        if seconds is not None:
            return seconds if math.isfinite(seconds) else None

        try:
            when = parsedate_to_datetime(candidate)
        except (TypeError, ValueError):
            return None
        if when is None:
            return None
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
        return (when - self._clock()).total_seconds()

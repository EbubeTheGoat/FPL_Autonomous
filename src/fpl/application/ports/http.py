"""Transport-neutral HTTP contracts used by application workflows.

The application depends on these small value objects and errors rather than on
a particular HTTP client. Infrastructure adapters translate their own transport
failures into this hierarchy, so a fake transport can replace the real one
without the application or the domain knowing which client is in use.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Protocol
from urllib.parse import urlparse


class HttpTransportError(Exception):
    """Base class for failures raised by an HTTP transport."""


class HttpConnectionError(HttpTransportError):
    """Raised when a connection to the remote endpoint cannot be established."""


class HttpTimeoutError(HttpTransportError):
    """Raised when a connection, read, write or pool operation times out."""


class HttpRequestError(HttpTransportError):
    """Raised when a request cannot be sent for a non-transient reason."""


class HttpResponseTooLargeError(HttpTransportError):
    """Raised when a response exceeds the caller's configured size limit."""


def _frozen_headers(headers: Mapping[str, str]) -> Mapping[str, str]:
    if not isinstance(headers, Mapping):
        raise ValueError("HTTP headers must be a mapping")
    copied: dict[str, str] = {}
    for name, value in headers.items():
        if not isinstance(name, str) or not isinstance(value, str):
            raise ValueError("HTTP header names and values must be strings")
        copied[name] = value
    return MappingProxyType(copied)


def _validate_url(url: object) -> str:
    if not isinstance(url, str) or not url or url != url.strip():
        raise ValueError("HTTP URL must be a non-blank absolute URL")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("HTTP URL must be an absolute http or https URL")
    return url


def _validate_response_limit(maximum: object) -> int:
    if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum <= 0:
        raise ValueError("max_response_bytes must be a positive integer")
    return maximum


@dataclass(frozen=True)
class HttpRequest:
    """An immutable request for a single HTTP GET operation."""

    url: str
    max_response_bytes: int
    headers: Mapping[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "url", _validate_url(self.url))
        object.__setattr__(
            self,
            "max_response_bytes",
            _validate_response_limit(self.max_response_bytes),
        )
        object.__setattr__(self, "headers", _frozen_headers(self.headers))


@dataclass(frozen=True)
class HttpResponse:
    """An immutable response whose body has already been size-checked."""

    status_code: int
    headers: Mapping[str, str]
    content: bytes

    def __post_init__(self) -> None:
        status = self.status_code
        if isinstance(status, bool) or not isinstance(status, int):
            raise ValueError("status_code must be an integer HTTP status")
        if not 100 <= status <= 599:
            raise ValueError("status_code must be between 100 and 599")
        if not isinstance(self.content, (bytes, bytearray)):
            raise ValueError("HTTP response content must be bytes")
        object.__setattr__(self, "content", bytes(self.content))
        object.__setattr__(self, "headers", _frozen_headers(self.headers))


class HttpTransport(Protocol):
    """The single operation the application needs from an HTTP client."""

    def get(self, request: HttpRequest) -> HttpResponse:
        """Return the response for ``request`` or raise an ``HttpTransportError``."""
        ...

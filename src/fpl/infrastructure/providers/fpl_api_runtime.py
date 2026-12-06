"""Production composition root for the official FPL API client.

The runtime owns the lifecycle of the HTTPX client used to talk to the FPL API.
Creating one is explicit: callers enter the runtime as a context manager, use
the configured :class:`BootstrapStaticClient`, and the client is closed on the
way out. This keeps process-wide client creation out of the domain, the
application and the provider module itself.

Transport policy still lives in :mod:`fpl.infrastructure.http`; this module only
wires approved configuration into it. Nothing here chooses business rules or
freshness thresholds.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from types import TracebackType

import httpx

from fpl.infrastructure.http import (
    HttpxTransport,
    RetryPolicy,
    TimeoutPolicy,
    build_user_agent,
)
from fpl.infrastructure.providers.fpl_api import (
    BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES,
    BootstrapStaticClient,
)


@dataclass(frozen=True)
class FplApiRuntimeConfig:
    """Approved transport configuration for the FPL API runtime.

    ``contact`` must identify a real deployment contact so the service presents
    an honest User-Agent. A blank or injected contact is rejected rather than
    silently dropped. Limits and policies default to the reviewed values from
    Unit 8 and may only be overridden deliberately.
    """

    contact: str
    timeout: TimeoutPolicy = field(default_factory=TimeoutPolicy)
    retry: RetryPolicy = field(default_factory=RetryPolicy)
    max_response_bytes: int = BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES

    def __post_init__(self) -> None:
        build_user_agent(self.contact)

        if not isinstance(self.timeout, TimeoutPolicy):
            raise ValueError("timeout must be a TimeoutPolicy")
        if not isinstance(self.retry, RetryPolicy):
            raise ValueError("retry must be a RetryPolicy")

        maximum = self.max_response_bytes
        if isinstance(maximum, bool) or not isinstance(maximum, int) or maximum <= 0:
            raise ValueError("max_response_bytes must be a positive integer")


class FplApiRuntime:
    """Own a single HTTPX client and the FPL API clients built on it."""

    def __init__(
        self,
        config: FplApiRuntimeConfig,
        *,
        client_factory: Callable[[], httpx.Client] | None = None,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._config = config
        self._client_factory = (
            client_factory if client_factory is not None else httpx.Client
        )
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))
        self._client: httpx.Client | None = None
        self._bootstrap_static: BootstrapStaticClient | None = None

    @property
    def bootstrap_static(self) -> BootstrapStaticClient:
        """Return the client while the runtime is active."""
        if self._bootstrap_static is None:
            raise RuntimeError(
                "FplApiRuntime is not active; enter it as a context manager first"
            )
        return self._bootstrap_static

    def __enter__(self) -> FplApiRuntime:
        if self._client is not None:
            raise RuntimeError("FplApiRuntime is already active")

        client = self._client_factory()
        transport = HttpxTransport(
            client=client,
            timeout=self._config.timeout,
            retry=self._config.retry,
            clock=self._clock,
            contact=self._config.contact,
        )
        self._client = client
        self._bootstrap_static = BootstrapStaticClient(
            transport,
            max_response_bytes=self._config.max_response_bytes,
            clock=self._clock,
        )
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        client = self._client
        self._client = None
        self._bootstrap_static = None
        if client is not None:
            client.close()

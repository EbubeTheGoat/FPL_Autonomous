from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest

from fpl.infrastructure.http import RetryPolicy, TimeoutPolicy
from fpl.infrastructure.providers.fpl_api import (
    BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES,
    BOOTSTRAP_STATIC_URL,
    FplApiRetrievalError,
)
from fpl.infrastructure.providers.fpl_api_runtime import (
    FplApiRuntime,
    FplApiRuntimeConfig,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "fpl"
    / "bootstrap_static_2026_27.json"
)
RETRIEVED_AT = datetime(2026, 12, 5, 9, 0, tzinfo=UTC)


def make_config(**overrides: object) -> FplApiRuntimeConfig:
    values: dict[str, object] = {"contact": "ops@example.test"}
    values.update(overrides)
    return FplApiRuntimeConfig(**values)  # pyright: ignore[reportArgumentType]


def make_client(
    handler: Callable[[httpx.Request], httpx.Response],
) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_config_defaults_match_the_approved_transport_policy() -> None:
    config = make_config()

    assert config.timeout == TimeoutPolicy()
    assert config.retry == RetryPolicy()
    assert config.max_response_bytes == BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES


@pytest.mark.parametrize("contact", ["", "   ", "ops@example.test\r\nX-Evil: 1"])
def test_config_rejects_a_blank_or_injected_contact(contact: str) -> None:
    with pytest.raises(ValueError):
        FplApiRuntimeConfig(contact=contact)


@pytest.mark.parametrize("maximum", [0, -1, True, 1.5])
def test_config_rejects_an_invalid_response_limit(maximum: object) -> None:
    with pytest.raises(ValueError):
        FplApiRuntimeConfig(
            contact="ops@example.test",
            max_response_bytes=maximum,  # pyright: ignore[reportArgumentType]
        )


def test_the_client_is_unavailable_before_entering() -> None:
    runtime = FplApiRuntime(
        make_config(),
        client_factory=lambda: make_client(
            lambda _: httpx.Response(200, content=b"{}")
        ),
    )

    with pytest.raises(RuntimeError):
        _ = runtime.bootstrap_static


def test_the_runtime_sends_the_configured_contact() -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["user-agent"] = request.headers["user-agent"]
        return httpx.Response(200, content=b"{}")

    client = make_client(handler)

    with FplApiRuntime(make_config(), client_factory=lambda: client) as runtime:
        runtime.bootstrap_static.retrieve()

    assert seen["user-agent"] == "fpl-autonomous-system/0.1.0 (ops@example.test)"


def test_the_runtime_closes_the_client_it_creates() -> None:
    client = make_client(lambda _: httpx.Response(200, content=b"{}"))

    with FplApiRuntime(make_config(), client_factory=lambda: client):
        assert not client.is_closed

    assert client.is_closed


def test_the_runtime_cannot_be_entered_twice() -> None:
    client = make_client(lambda _: httpx.Response(200, content=b"{}"))
    runtime = FplApiRuntime(make_config(), client_factory=lambda: client)

    with runtime:
        with pytest.raises(RuntimeError):
            runtime.__enter__()

    assert client.is_closed


def test_the_runtime_retrieves_and_extracts_the_captured_rule_values() -> None:
    body = FIXTURE.read_bytes()
    client = make_client(lambda _: httpx.Response(200, content=body))

    with FplApiRuntime(
        make_config(),
        client_factory=lambda: client,
        clock=lambda: RETRIEVED_AT,
    ) as runtime:
        result = runtime.bootstrap_static.retrieve_rule_values()

    assert result.source_url == BOOTSTRAP_STATIC_URL
    assert result.retrieved_at == RETRIEVED_AT
    assert result.values["squad.size"] == 15
    assert len(result.values) == 22


def test_the_runtime_forwards_the_configured_response_limit() -> None:
    client = make_client(lambda _: httpx.Response(200, content=b"x" * 100))

    with FplApiRuntime(
        make_config(max_response_bytes=50),
        client_factory=lambda: client,
    ) as runtime:
        with pytest.raises(FplApiRetrievalError):
            runtime.bootstrap_static.retrieve()

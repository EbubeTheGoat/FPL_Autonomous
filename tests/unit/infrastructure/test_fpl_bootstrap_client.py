from __future__ import annotations

import inspect
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.support.fake_http import FakeHttpTransport, json_response

from fpl.application.ports.http import HttpTimeoutError
from fpl.infrastructure.providers import fpl_api
from fpl.infrastructure.providers.fpl_api import (
    BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES,
    BOOTSTRAP_STATIC_URL,
    BootstrapStaticClient,
    FplApiPayloadError,
    FplApiRetrievalError,
    extract_api_rule_values,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "fpl"
    / "bootstrap_static_2026_27.json"
)
RETRIEVED_AT = datetime(2026, 12, 4, 20, 0, tzinfo=UTC)


def fixture_bytes() -> bytes:
    return FIXTURE.read_bytes()


def make_client(
    transport: FakeHttpTransport,
    *,
    max_response_bytes: int = BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES,
) -> BootstrapStaticClient:
    return BootstrapStaticClient(
        transport,
        max_response_bytes=max_response_bytes,
        clock=lambda: RETRIEVED_AT,
    )


def test_the_bootstrap_endpoint_and_default_limit_are_explicit() -> None:
    assert BOOTSTRAP_STATIC_URL == (
        "https://fantasy.premierleague.com/api/bootstrap-static/"
    )
    assert BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES == 8 * 1024 * 1024


def test_a_captured_response_is_retrieved_and_parsed() -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    result = make_client(transport).retrieve()

    assert result.payload["game_config"]["rules"]["squad_squadsize"] == 15  # pyright: ignore[reportIndexIssue]
    assert result.source_url == BOOTSTRAP_STATIC_URL
    assert result.retrieved_at == RETRIEVED_AT


def test_the_client_requests_json_with_the_configured_limit() -> None:
    transport = FakeHttpTransport([json_response(b"{}")])

    make_client(transport, max_response_bytes=4096).retrieve()

    sent = transport.requests[0]
    assert sent.url == BOOTSTRAP_STATIC_URL
    assert sent.headers["Accept"] == "application/json"
    assert sent.max_response_bytes == 4096


def test_the_captured_payload_reaches_the_existing_extractor() -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    result = make_client(transport).retrieve_rule_values()

    assert result.values["squad.size"] == 15
    assert result.values["lineup.starting_size"] == 11
    assert len(result.values) == 22
    assert result.values == extract_api_rule_values(
        make_client(FakeHttpTransport([json_response(fixture_bytes())]))
        .retrieve()
        .payload
    )


def test_rule_values_preserve_retrieval_metadata() -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    result = make_client(transport).retrieve_rule_values()

    assert result.source_url == BOOTSTRAP_STATIC_URL
    assert result.retrieved_at == RETRIEVED_AT


def test_a_server_error_is_reported_as_a_retrieval_error() -> None:
    transport = FakeHttpTransport([json_response(b"error", status_code=503)])

    with pytest.raises(FplApiRetrievalError) as raised:
        make_client(transport).retrieve()

    assert raised.value.status_code == 503


def test_a_client_error_is_reported_as_a_retrieval_error() -> None:
    transport = FakeHttpTransport([json_response(b"missing", status_code=404)])

    with pytest.raises(FplApiRetrievalError) as raised:
        make_client(transport).retrieve()

    assert raised.value.status_code == 404


def test_a_transport_failure_is_translated_with_its_cause() -> None:
    transport = FakeHttpTransport([HttpTimeoutError("read timed out")])

    with pytest.raises(FplApiRetrievalError) as raised:
        make_client(transport).retrieve()

    assert isinstance(raised.value.__cause__, HttpTimeoutError)


def test_an_empty_response_is_rejected() -> None:
    transport = FakeHttpTransport([json_response(b"")])

    with pytest.raises(FplApiPayloadError):
        make_client(transport).retrieve()


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"{",
        b"[]",
        b'"text"',
        b"42",
        b"null",
    ],
)
def test_invalid_json_or_a_non_object_payload_is_rejected(body: bytes) -> None:
    transport = FakeHttpTransport([json_response(body)])

    with pytest.raises(FplApiPayloadError):
        make_client(transport).retrieve()


def test_the_default_limit_is_forwarded_to_the_transport() -> None:
    transport = FakeHttpTransport([json_response(b"{}")])

    make_client(transport).retrieve()

    assert (
        transport.requests[0].max_response_bytes == BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES
    )


@pytest.mark.parametrize("status", [301, 400, 401, 403, 418])
def test_an_unexpected_status_is_reported_with_that_status(status: int) -> None:
    transport = FakeHttpTransport([json_response(b"{}", status_code=status)])

    with pytest.raises(FplApiRetrievalError) as raised:
        make_client(transport).retrieve()

    assert raised.value.status_code == status


def test_a_structurally_invalid_json_object_is_rejected_by_the_extractor() -> None:
    transport = FakeHttpTransport([json_response(b'{"game_config": {}}')])

    with pytest.raises(FplApiPayloadError):
        make_client(transport).retrieve_rule_values()


def test_the_rule_extractor_module_does_not_import_httpx() -> None:
    source = inspect.getsource(fpl_api)

    assert "import httpx" not in source
    assert "from httpx" not in source


def test_retrieved_values_are_immutable() -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])
    result = make_client(transport).retrieve()

    with pytest.raises(FrozenInstanceError):
        result.source_url = "https://example.test/"  # pyright: ignore[reportAttributeAccessIssue]

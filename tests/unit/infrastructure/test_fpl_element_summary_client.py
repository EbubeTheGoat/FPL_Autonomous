from __future__ import annotations

import inspect
from dataclasses import FrozenInstanceError
from datetime import UTC, datetime
from pathlib import Path

import pytest
from tests.support.fake_http import FakeHttpTransport, json_response

from fpl.application.ports.http import HttpTimeoutError
from fpl.infrastructure.providers import element_summary
from fpl.infrastructure.providers.element_summary import (
    ELEMENT_SUMMARY_MAX_RESPONSE_BYTES,
    ELEMENT_SUMMARY_URL_TEMPLATE,
    ElementSummaryClient,
    ElementSummaryResult,
    FplApiPayloadError,
    FplApiRetrievalError,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "fpl"
    / "element_summary_124_2026_27.json"
)
RETRIEVED_AT = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)


def fixture_bytes() -> bytes:
    return FIXTURE.read_bytes()


def make_client(
    transport: FakeHttpTransport,
    *,
    max_response_bytes: int = ELEMENT_SUMMARY_MAX_RESPONSE_BYTES,
) -> ElementSummaryClient:
    return ElementSummaryClient(
        transport,
        max_response_bytes=max_response_bytes,
        clock=lambda: RETRIEVED_AT,
    )


def test_the_element_summary_endpoint_and_default_limit_are_explicit() -> None:
    assert ELEMENT_SUMMARY_URL_TEMPLATE == (
        "https://fantasy.premierleague.com/api/element-summary/{player_id}/"
    )
    assert ELEMENT_SUMMARY_MAX_RESPONSE_BYTES == 2 * 1024 * 1024


def test_a_captured_response_is_retrieved_and_parsed() -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    result = make_client(transport).retrieve(124)

    assert result.payload["history"][0]["round"] == 1  # pyright: ignore[reportIndexIssue]
    assert isinstance(result, ElementSummaryResult)
    assert result.source_url == ELEMENT_SUMMARY_URL_TEMPLATE.format(player_id=124)
    assert result.retrieved_at == RETRIEVED_AT


def test_the_client_requests_the_player_endpoint_with_the_configured_limit() -> None:
    transport = FakeHttpTransport([json_response(b"{}")])

    make_client(transport, max_response_bytes=4096).retrieve(124)

    sent = transport.requests[0]
    assert sent.url == ELEMENT_SUMMARY_URL_TEMPLATE.format(player_id=124)
    assert sent.headers["Accept"] == "application/json"
    assert sent.max_response_bytes == 4096


def test_the_default_limit_is_forwarded_to_the_transport() -> None:
    transport = FakeHttpTransport([json_response(b"{}")])

    make_client(transport).retrieve(1)

    assert (
        transport.requests[0].max_response_bytes == ELEMENT_SUMMARY_MAX_RESPONSE_BYTES
    )


@pytest.mark.parametrize("status", [301, 400, 401, 403, 418, 503])
def test_an_unexpected_status_is_reported_with_that_status(status: int) -> None:
    transport = FakeHttpTransport([json_response(b"{}", status_code=status)])

    with pytest.raises(FplApiRetrievalError) as raised:
        make_client(transport).retrieve(124)

    assert raised.value.status_code == status


def test_a_transport_failure_is_translated_with_its_cause() -> None:
    transport = FakeHttpTransport([HttpTimeoutError("read timed out")])

    with pytest.raises(FplApiRetrievalError) as raised:
        make_client(transport).retrieve(124)

    assert isinstance(raised.value.__cause__, HttpTimeoutError)


def test_an_empty_response_is_rejected() -> None:
    transport = FakeHttpTransport([json_response(b"")])

    with pytest.raises(FplApiPayloadError):
        make_client(transport).retrieve(124)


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
        make_client(transport).retrieve(124)


@pytest.mark.parametrize("player_id", [0, -1, True, 1.5, "124", None])
def test_an_invalid_player_id_is_rejected_before_any_request(
    player_id: object,
) -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    with pytest.raises(ValueError):
        make_client(transport).retrieve(player_id)  # pyright: ignore[reportArgumentType]

    assert transport.requests == []


def test_the_client_module_does_not_import_httpx() -> None:
    source = inspect.getsource(element_summary)

    assert "import httpx" not in source
    assert "from httpx" not in source


def test_retrieved_result_is_immutable() -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])
    result = make_client(transport).retrieve(124)

    with pytest.raises(FrozenInstanceError):
        result.source_url = "https://example.test/"  # pyright: ignore[reportAttributeAccessIssue]

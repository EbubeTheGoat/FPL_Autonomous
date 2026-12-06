from __future__ import annotations

import pytest

from fpl.application.ports.http import (
    HttpConnectionError,
    HttpRequest,
    HttpRequestError,
    HttpResponse,
    HttpResponseTooLargeError,
    HttpTimeoutError,
    HttpTransportError,
)

URL = "https://fantasy.premierleague.com/api/bootstrap-static/"


def request(max_response_bytes: int = 1024) -> HttpRequest:
    return HttpRequest(url=URL, max_response_bytes=max_response_bytes)


def test_a_request_accepts_an_absolute_https_url() -> None:
    assert request().url == URL


@pytest.mark.parametrize(
    "url",
    [
        "",
        "   ",
        "/api/bootstrap-static/",
        "ftp://fantasy.premierleague.com/api/",
        "fantasy.premierleague.com/api/",
    ],
)
def test_a_request_rejects_a_non_absolute_http_url(url: str) -> None:
    with pytest.raises(ValueError):
        HttpRequest(url=url, max_response_bytes=1024)


@pytest.mark.parametrize("maximum", [0, -1, True, 1.5])
def test_a_request_requires_a_positive_integer_response_limit(
    maximum: object,
) -> None:
    with pytest.raises(ValueError):
        HttpRequest(
            url=URL,
            max_response_bytes=maximum,  # pyright: ignore[reportArgumentType]
        )


def test_a_request_freezes_its_headers() -> None:
    headers = {"Accept": "application/json"}
    value = HttpRequest(url=URL, headers=headers, max_response_bytes=1024)

    headers["Accept"] = "text/html"

    assert value.headers["Accept"] == "application/json"
    with pytest.raises(TypeError):
        value.headers["Accept"] = "text/html"  # pyright: ignore[reportIndexIssue]


def test_a_request_headers_must_be_strings() -> None:
    with pytest.raises(ValueError):
        HttpRequest(
            url=URL,
            headers={"Accept": 1},  # pyright: ignore[reportArgumentType]
            max_response_bytes=1024,
        )


def test_a_response_accepts_a_valid_status_and_body() -> None:
    response = HttpResponse(
        status_code=200,
        headers={"content-type": "application/json"},
        content=b"{}",
    )

    assert response.status_code == 200
    assert response.content == b"{}"


@pytest.mark.parametrize("status", [0, 99, 600, 1000])
def test_a_response_rejects_an_invalid_status(status: int) -> None:
    with pytest.raises(ValueError):
        HttpResponse(status_code=status, headers={}, content=b"")


def test_a_response_requires_a_byte_body() -> None:
    with pytest.raises(ValueError):
        HttpResponse(
            status_code=200,
            headers={},
            content="{}",  # pyright: ignore[reportArgumentType]
        )


def test_a_response_freezes_its_headers() -> None:
    headers = {"content-type": "application/json"}
    response = HttpResponse(status_code=200, headers=headers, content=b"{}")

    headers["content-type"] = "text/plain"

    assert response.headers["content-type"] == "application/json"
    with pytest.raises(TypeError):
        response.headers["content-type"] = "text/plain"  # pyright: ignore[reportIndexIssue]


def test_transport_errors_form_a_distinct_hierarchy() -> None:
    assert issubclass(HttpConnectionError, HttpTransportError)
    assert issubclass(HttpTimeoutError, HttpTransportError)
    assert issubclass(HttpRequestError, HttpTransportError)
    assert issubclass(HttpResponseTooLargeError, HttpTransportError)
    assert not issubclass(HttpConnectionError, HttpTimeoutError)

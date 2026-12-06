from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from fpl.application.ports.http import (
    HttpRequest,
    HttpResponse,
    HttpTransportError,
)


@dataclass
class FakeHttpTransport:
    """A controllable transport that returns queued outcomes in order."""

    outcomes: list[HttpResponse | HttpTransportError]
    requests: list[HttpRequest] = field(default_factory=list)

    def __init__(self, outcomes: list[HttpResponse | HttpTransportError]) -> None:
        self.outcomes = list(outcomes)
        self.requests = []

    def get(self, request: HttpRequest) -> HttpResponse:
        self.requests.append(request)
        if not self.outcomes:
            raise AssertionError("No fake HTTP outcome was queued")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, HttpTransportError):
            raise outcome
        return outcome


def json_response(
    body: bytes,
    *,
    status_code: int = 200,
    headers: dict[str, str] | None = None,
) -> HttpResponse:
    response_headers: dict[str, Any] = {"content-type": "application/json"}
    if headers:
        response_headers.update(headers)
    return HttpResponse(
        status_code=status_code,
        headers=response_headers,
        content=body,
    )

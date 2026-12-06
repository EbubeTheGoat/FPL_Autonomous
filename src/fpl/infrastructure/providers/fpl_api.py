"""Retrieve and interpret payloads from the official FPL API.

Retrieval is separated from interpretation. :class:`BootstrapStaticClient`
performs the network request through the transport-neutral HTTP port, while
:func:`extract_api_rule_values` works on an already-retrieved mapping and never
touches HTTP. This keeps the extractor testable without live data and prevents
HTTPX details from leaking into rule assembly.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from fpl.application.ports.http import HttpRequest, HttpTransport, HttpTransportError

BOOTSTRAP_STATIC_URL = "https://fantasy.premierleague.com/api/bootstrap-static/"

# The captured 2026/27 payload is about 1.7 MiB. Eight MiB leaves generous room
# for squad and fixture growth while still bounding memory per request.
BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES = 8 * 1024 * 1024


class FplApiPayloadError(Exception):
    """Raised when the FPL API payload cannot supply a valid rule value."""


class FplApiRetrievalError(Exception):
    """Raised when the FPL API response cannot be retrieved successfully."""

    def __init__(self, message: str, *, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class BootstrapStaticResult:
    """A parsed bootstrap payload together with its retrieval metadata."""

    payload: Mapping[str, object]
    source_url: str
    retrieved_at: datetime


@dataclass(frozen=True)
class BootstrapRuleValuesResult:
    """Canonical API rule values together with their retrieval metadata."""

    values: Mapping[str, object]
    source_url: str
    retrieved_at: datetime


def _parse_payload(content: bytes) -> dict[str, object]:
    if not content:
        raise FplApiPayloadError("The FPL API returned an empty response")
    try:
        payload = json.loads(content)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise FplApiPayloadError("The FPL API response is not valid JSON") from exc
    if not isinstance(payload, dict):
        raise FplApiPayloadError("The FPL API response must be a JSON object")
    return payload


class BootstrapStaticClient:
    """Retrieve the official ``bootstrap-static`` payload and its rule values."""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        max_response_bytes: int = BOOTSTRAP_STATIC_MAX_RESPONSE_BYTES,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._transport = transport
        self._max_response_bytes = max_response_bytes
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))

    def retrieve(self) -> BootstrapStaticResult:
        """Retrieve and parse one bootstrap payload."""
        request = HttpRequest(
            url=BOOTSTRAP_STATIC_URL,
            headers={"Accept": "application/json"},
            max_response_bytes=self._max_response_bytes,
        )
        try:
            response = self._transport.get(request)
        except HttpTransportError as exc:
            raise FplApiRetrievalError(
                f"Failed to retrieve {BOOTSTRAP_STATIC_URL}: {exc}"
            ) from exc

        if not 200 <= response.status_code < 300:
            raise FplApiRetrievalError(
                f"{BOOTSTRAP_STATIC_URL} returned HTTP {response.status_code}",
                status_code=response.status_code,
            )

        return BootstrapStaticResult(
            payload=_parse_payload(response.content),
            source_url=BOOTSTRAP_STATIC_URL,
            retrieved_at=self._clock(),
        )

    def retrieve_rule_values(self) -> BootstrapRuleValuesResult:
        """Retrieve the payload and map its unambiguous rule values."""
        retrieved = self.retrieve()
        return BootstrapRuleValuesResult(
            values=extract_api_rule_values(retrieved.payload),
            source_url=retrieved.source_url,
            retrieved_at=retrieved.retrieved_at,
        )


def _mapping(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise FplApiPayloadError(f"{path} must be a mapping")
    return value


def _required(
    mapping: Mapping[str, object],
    key: str,
    path: str,
) -> object:
    try:
        return mapping[key]
    except KeyError:
        raise FplApiPayloadError(f"Missing required API field {path}.{key}") from None


def _integer(
    mapping: Mapping[str, object],
    key: str,
    path: str,
) -> int:
    value = _required(mapping, key, path)
    if isinstance(value, bool) or not isinstance(value, int):
        raise FplApiPayloadError(f"{path}.{key} must be an integer")
    return value


def _boolean(
    mapping: Mapping[str, object],
    key: str,
    path: str,
) -> bool:
    value = _required(mapping, key, path)
    if not isinstance(value, bool):
        raise FplApiPayloadError(f"{path}.{key} must be a boolean")
    return value


def _position_integer(
    mapping: Mapping[str, object],
    position: str,
    path: str,
) -> int:
    return _integer(mapping, position, path)


def extract_api_rule_values(payload: Mapping[str, object]) -> dict[str, object]:
    """Return canonical ``group.field`` values exposed by the payload."""

    if not isinstance(payload, Mapping):
        raise FplApiPayloadError("The FPL API payload must be a mapping")

    config = _mapping(
        _required(payload, "game_config", "payload"),
        "payload.game_config",
    )
    rules = _mapping(
        _required(config, "rules", "payload.game_config"),
        "payload.game_config.rules",
    )
    scoring = _mapping(
        _required(config, "scoring", "payload.game_config"),
        "payload.game_config.scoring",
    )
    goals_scored = _mapping(
        _required(scoring, "goals_scored", "payload.game_config.scoring"),
        "payload.game_config.scoring.goals_scored",
    )
    clean_sheets = _mapping(
        _required(scoring, "clean_sheets", "payload.game_config.scoring"),
        "payload.game_config.scoring.clean_sheets",
    )
    defensive_contribution = _mapping(
        _required(
            scoring,
            "defensive_contribution",
            "payload.game_config.scoring",
        ),
        "payload.game_config.scoring.defensive_contribution",
    )

    defensive_points = {
        position: _position_integer(
            defensive_contribution,
            position,
            "payload.game_config.scoring.defensive_contribution",
        )
        for position in ("DEF", "MID", "FWD")
    }
    if len(set(defensive_points.values())) != 1:
        raise FplApiPayloadError(
            "payload.game_config.scoring.defensive_contribution points differ "
            "by position and cannot be represented by one rule value"
        )

    return {
        "squad.size": _integer(
            rules,
            "squad_squadsize",
            "payload.game_config.rules",
        ),
        "squad.max_players_per_club": _integer(
            rules,
            "squad_team_limit",
            "payload.game_config.rules",
        ),
        "lineup.starting_size": _integer(
            rules,
            "squad_squadplay",
            "payload.game_config.rules",
        ),
        "lineup.vice_captain_fallback": _boolean(
            rules,
            "sys_vice_captain_enabled",
            "payload.game_config.rules",
        ),
        "transfers.max_per_gameweek": _integer(
            rules,
            "transfers_cap",
            "payload.game_config.rules",
        ),
        "scoring.appearance_under_60": _integer(
            scoring,
            "short_play",
            "payload.game_config.scoring",
        ),
        "scoring.appearance_60_or_more": _integer(
            scoring,
            "long_play",
            "payload.game_config.scoring",
        ),
        "scoring.goal_goalkeeper": _position_integer(
            goals_scored,
            "GKP",
            "payload.game_config.scoring.goals_scored",
        ),
        "scoring.goal_defender": _position_integer(
            goals_scored,
            "DEF",
            "payload.game_config.scoring.goals_scored",
        ),
        "scoring.goal_midfielder": _position_integer(
            goals_scored,
            "MID",
            "payload.game_config.scoring.goals_scored",
        ),
        "scoring.goal_forward": _position_integer(
            goals_scored,
            "FWD",
            "payload.game_config.scoring.goals_scored",
        ),
        "scoring.assist": _integer(
            scoring,
            "assists",
            "payload.game_config.scoring",
        ),
        "scoring.clean_sheet_goalkeeper": _position_integer(
            clean_sheets,
            "GKP",
            "payload.game_config.scoring.clean_sheets",
        ),
        "scoring.clean_sheet_defender": _position_integer(
            clean_sheets,
            "DEF",
            "payload.game_config.scoring.clean_sheets",
        ),
        "scoring.clean_sheet_midfielder": _position_integer(
            clean_sheets,
            "MID",
            "payload.game_config.scoring.clean_sheets",
        ),
        "scoring.clean_sheet_forward": _position_integer(
            clean_sheets,
            "FWD",
            "payload.game_config.scoring.clean_sheets",
        ),
        "scoring.penalty_save": _integer(
            scoring,
            "penalties_saved",
            "payload.game_config.scoring",
        ),
        "scoring.penalty_miss": _integer(
            scoring,
            "penalties_missed",
            "payload.game_config.scoring",
        ),
        "scoring.yellow_card": _integer(
            scoring,
            "yellow_cards",
            "payload.game_config.scoring",
        ),
        "scoring.red_card": _integer(
            scoring,
            "red_cards",
            "payload.game_config.scoring",
        ),
        "scoring.own_goal": _integer(
            scoring,
            "own_goals",
            "payload.game_config.scoring",
        ),
        "scoring.defensive_contribution_points": next(iter(defensive_points.values())),
    }

"""Retrieve official ``element-summary`` payloads and map gameweek history.

Retrieval and interpretation are separate. :class:`ElementSummaryClient`
performs the network request through the transport-neutral HTTP port, while
:func:`extract_player_gameweek_stats` works on an already-retrieved mapping and
never touches HTTP. The extractor therefore runs fully offline against a
captured payload.

Only the ``history`` array is interpreted. It contains the official per-fixture
performance rows, which are aggregated per player season and gameweek so that a
double gameweek becomes one :class:`PlayerGameweekStats` record.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from fpl.application.ports.http import HttpRequest, HttpTransport, HttpTransportError
from fpl.domain.football_data import (
    InvalidPlayerGameweekStats,
    PlayerGameweekStats,
)
from fpl.infrastructure.providers.fpl_api import (
    FplApiPayloadError,
    FplApiRetrievalError,
)

__all__ = [
    "ELEMENT_SUMMARY_MAX_RESPONSE_BYTES",
    "ELEMENT_SUMMARY_URL_TEMPLATE",
    "ElementSummaryClient",
    "ElementSummaryResult",
    "FplApiPayloadError",
    "FplApiRetrievalError",
    "extract_player_gameweek_stats",
]

ELEMENT_SUMMARY_URL_TEMPLATE = (
    "https://fantasy.premierleague.com/api/element-summary/{player_id}/"
)

# One player's payload is a few tens of KiB. Two MiB bounds memory per request
# while leaving generous room for a long career and a double gameweek.
ELEMENT_SUMMARY_MAX_RESPONSE_BYTES = 2 * 1024 * 1024

_VALIDATION_ID = UUID(int=0)


class _HistoryValues:
    """Validated numeric values for one player and gameweek before identity."""

    __slots__ = (
        "gameweek_id",
        "minutes_played",
        "goals",
        "assists",
        "expected_goals",
        "expected_assists",
        "total_points",
        "clean_sheets",
        "goals_conceded",
        "own_goals",
        "penalties_saved",
        "penalties_missed",
        "yellow_cards",
        "red_cards",
        "saves",
        "bonus",
        "bps",
        "influence",
        "creativity",
        "threat",
        "ict_index",
        "starts",
        "expected_goal_involvements",
        "expected_goals_conceded",
        "defensive_contribution",
    )

    def __init__(
        self,
        *,
        gameweek_id: UUID,
        minutes_played: int,
        goals: int,
        assists: int,
        expected_goals: Decimal,
        expected_assists: Decimal,
        total_points: int,
        clean_sheets: int,
        goals_conceded: int,
        own_goals: int,
        penalties_saved: int,
        penalties_missed: int,
        yellow_cards: int,
        red_cards: int,
        saves: int,
        bonus: int,
        bps: int,
        influence: Decimal,
        creativity: Decimal,
        threat: Decimal,
        ict_index: Decimal,
        starts: int,
        expected_goal_involvements: Decimal,
        expected_goals_conceded: Decimal,
        defensive_contribution: int,
    ) -> None:
        self.gameweek_id = gameweek_id
        self.minutes_played = minutes_played
        self.goals = goals
        self.assists = assists
        self.expected_goals = expected_goals
        self.expected_assists = expected_assists
        self.total_points = total_points
        self.clean_sheets = clean_sheets
        self.goals_conceded = goals_conceded
        self.own_goals = own_goals
        self.penalties_saved = penalties_saved
        self.penalties_missed = penalties_missed
        self.yellow_cards = yellow_cards
        self.red_cards = red_cards
        self.saves = saves
        self.bonus = bonus
        self.bps = bps
        self.influence = influence
        self.creativity = creativity
        self.threat = threat
        self.ict_index = ict_index
        self.starts = starts
        self.expected_goal_involvements = expected_goal_involvements
        self.expected_goals_conceded = expected_goals_conceded
        self.defensive_contribution = defensive_contribution

    def merge(self, other: _HistoryValues) -> _HistoryValues:
        """Return the summed values for one player season and gameweek."""
        return _HistoryValues(
            gameweek_id=self.gameweek_id,
            minutes_played=self.minutes_played + other.minutes_played,
            goals=self.goals + other.goals,
            assists=self.assists + other.assists,
            expected_goals=self.expected_goals + other.expected_goals,
            expected_assists=self.expected_assists + other.expected_assists,
            total_points=self.total_points + other.total_points,
            clean_sheets=self.clean_sheets + other.clean_sheets,
            goals_conceded=self.goals_conceded + other.goals_conceded,
            own_goals=self.own_goals + other.own_goals,
            penalties_saved=self.penalties_saved + other.penalties_saved,
            penalties_missed=self.penalties_missed + other.penalties_missed,
            yellow_cards=self.yellow_cards + other.yellow_cards,
            red_cards=self.red_cards + other.red_cards,
            saves=self.saves + other.saves,
            bonus=self.bonus + other.bonus,
            bps=self.bps + other.bps,
            influence=self.influence + other.influence,
            creativity=self.creativity + other.creativity,
            threat=self.threat + other.threat,
            ict_index=self.ict_index + other.ict_index,
            starts=self.starts + other.starts,
            expected_goal_involvements=(
                self.expected_goal_involvements + other.expected_goal_involvements
            ),
            expected_goals_conceded=(
                self.expected_goals_conceded + other.expected_goals_conceded
            ),
            defensive_contribution=(
                self.defensive_contribution + other.defensive_contribution
            ),
        )


@dataclass(frozen=True)
class ElementSummaryResult:
    """A parsed element-summary payload with its retrieval metadata."""

    payload: Mapping[str, object]
    source_url: str
    retrieved_at: datetime


class ElementSummaryClient:
    """Retrieve one player's official ``element-summary`` payload."""

    def __init__(
        self,
        transport: HttpTransport,
        *,
        max_response_bytes: int = ELEMENT_SUMMARY_MAX_RESPONSE_BYTES,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._transport = transport
        self._max_response_bytes = max_response_bytes
        self._clock = clock if clock is not None else (lambda: datetime.now(UTC))

    def retrieve(self, player_id: int) -> ElementSummaryResult:
        """Retrieve and parse the payload for one official player identifier."""
        _validate_player_id(player_id)
        url = ELEMENT_SUMMARY_URL_TEMPLATE.format(player_id=player_id)
        request = HttpRequest(
            url=url,
            headers={"Accept": "application/json"},
            max_response_bytes=self._max_response_bytes,
        )
        try:
            response = self._transport.get(request)
        except HttpTransportError as exc:
            raise FplApiRetrievalError(f"Failed to retrieve {url}: {exc}") from exc

        if not 200 <= response.status_code < 300:
            raise FplApiRetrievalError(
                f"{url} returned HTTP {response.status_code}",
                status_code=response.status_code,
            )

        return ElementSummaryResult(
            payload=_parse_payload(response.content),
            source_url=url,
            retrieved_at=self._clock(),
        )


def _validate_player_id(player_id: object) -> int:
    if isinstance(player_id, bool) or not isinstance(player_id, int):
        raise ValueError("player_id must be a positive integer")
    if player_id < 1:
        raise ValueError("player_id must be a positive integer")
    return player_id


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


def _positive_integer(
    mapping: Mapping[str, object],
    key: str,
    path: str,
) -> int:
    value = _integer(mapping, key, path)
    if value < 1:
        raise FplApiPayloadError(f"{path}.{key} must be a positive integer")
    return value


def _decimal_string(
    mapping: Mapping[str, object],
    key: str,
    path: str,
) -> Decimal:
    value = _required(mapping, key, path)
    if not isinstance(value, str):
        raise FplApiPayloadError(f"{path}.{key} must be a decimal string")
    try:
        parsed = Decimal(value)
    except InvalidOperation:
        raise FplApiPayloadError(f"{path}.{key} must be a decimal string") from None
    if not parsed.is_finite():
        raise FplApiPayloadError(f"{path}.{key} must be a finite decimal string")
    return parsed


def _validate_uuid(value: object, field_name: str) -> UUID:
    if not isinstance(value, UUID):
        raise ValueError(f"{field_name} must be a UUID")
    return value


def _validate_gameweek_ids(gameweek_ids: object) -> Mapping[int, UUID]:
    if not isinstance(gameweek_ids, Mapping):
        raise ValueError("gameweek_ids must be a mapping of gameweek number to UUID")
    for number, gameweek_id in gameweek_ids.items():
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise ValueError(
                "gameweek_ids must be a mapping of gameweek number to UUID"
            )
        if not isinstance(gameweek_id, UUID):
            raise ValueError(
                "gameweek_ids must be a mapping of gameweek number to UUID"
            )
    return gameweek_ids


def _parse_record(
    value: object,
    index: int,
    player_season_id: UUID,
    gameweek_ids: Mapping[int, UUID],
) -> _HistoryValues:
    path = f"payload.history[{index}]"
    record = _mapping(value, path)
    number = _positive_integer(record, "round", path)
    try:
        gameweek_id = gameweek_ids[number]
    except KeyError:
        raise FplApiPayloadError(
            f"{path}.round refers to unknown gameweek {number}"
        ) from None

    values = _HistoryValues(
        gameweek_id=gameweek_id,
        minutes_played=_integer(record, "minutes", path),
        goals=_integer(record, "goals_scored", path),
        assists=_integer(record, "assists", path),
        expected_goals=_decimal_string(record, "expected_goals", path),
        expected_assists=_decimal_string(record, "expected_assists", path),
        total_points=_integer(record, "total_points", path),
        clean_sheets=_integer(record, "clean_sheets", path),
        goals_conceded=_integer(record, "goals_conceded", path),
        own_goals=_integer(record, "own_goals", path),
        penalties_saved=_integer(record, "penalties_saved", path),
        penalties_missed=_integer(record, "penalties_missed", path),
        yellow_cards=_integer(record, "yellow_cards", path),
        red_cards=_integer(record, "red_cards", path),
        saves=_integer(record, "saves", path),
        bonus=_integer(record, "bonus", path),
        bps=_integer(record, "bps", path),
        influence=_decimal_string(record, "influence", path),
        creativity=_decimal_string(record, "creativity", path),
        threat=_decimal_string(record, "threat", path),
        ict_index=_decimal_string(record, "ict_index", path),
        starts=_integer(record, "starts", path),
        expected_goal_involvements=_decimal_string(
            record, "expected_goal_involvements", path
        ),
        expected_goals_conceded=_decimal_string(
            record, "expected_goals_conceded", path
        ),
        defensive_contribution=_integer(record, "defensive_contribution", path),
    )

    try:
        _to_stats(values, player_season_id, _VALIDATION_ID)
    except InvalidPlayerGameweekStats as exc:
        raise FplApiPayloadError(f"{path} is invalid: {exc}") from exc
    return values


def _to_stats(
    values: _HistoryValues,
    player_season_id: UUID,
    identity: UUID,
) -> PlayerGameweekStats:
    return PlayerGameweekStats(
        id=identity,
        player_season_id=player_season_id,
        gameweek_id=values.gameweek_id,
        minutes_played=values.minutes_played,
        goals=values.goals,
        assists=values.assists,
        expected_goals=values.expected_goals,
        expected_assists=values.expected_assists,
        total_points=values.total_points,
        clean_sheets=values.clean_sheets,
        goals_conceded=values.goals_conceded,
        own_goals=values.own_goals,
        penalties_saved=values.penalties_saved,
        penalties_missed=values.penalties_missed,
        yellow_cards=values.yellow_cards,
        red_cards=values.red_cards,
        saves=values.saves,
        bonus=values.bonus,
        bps=values.bps,
        influence=values.influence,
        creativity=values.creativity,
        threat=values.threat,
        ict_index=values.ict_index,
        starts=values.starts,
        expected_goal_involvements=values.expected_goal_involvements,
        expected_goals_conceded=values.expected_goals_conceded,
        defensive_contribution=values.defensive_contribution,
    )


def extract_player_gameweek_stats(
    payload: Mapping[str, object],
    *,
    player_season_id: UUID,
    gameweek_ids: Mapping[int, UUID],
    id_factory: Callable[[], UUID] = uuid4,
) -> tuple[PlayerGameweekStats, ...]:
    """Map official ``history`` rows into aggregated player-gameweek stats.

    ``gameweek_ids`` maps the official ``round`` number to the internal
    gameweek identity. Rows sharing a player season and gameweek (a double
    gameweek) are summed into one record. One identity is generated per
    aggregated record, in first-appearance order.
    """
    player_season_id = _validate_uuid(player_season_id, "player_season_id")
    gameweek_ids = _validate_gameweek_ids(gameweek_ids)
    if not callable(id_factory):
        raise ValueError("id_factory must be callable")

    if not isinstance(payload, Mapping):
        raise FplApiPayloadError("The FPL API payload must be a mapping")

    history = _required(payload, "history", "payload")
    if not isinstance(history, list):
        raise FplApiPayloadError("payload.history must be a list")

    aggregated: dict[tuple[UUID, UUID], _HistoryValues] = {}
    order: list[tuple[UUID, UUID]] = []
    for index, record in enumerate(history):
        values = _parse_record(record, index, player_season_id, gameweek_ids)
        key = (player_season_id, values.gameweek_id)
        existing = aggregated.get(key)
        if existing is None:
            aggregated[key] = values
            order.append(key)
        else:
            aggregated[key] = existing.merge(values)

    return tuple(
        _to_stats(aggregated[key], player_season_id, id_factory()) for key in order
    )

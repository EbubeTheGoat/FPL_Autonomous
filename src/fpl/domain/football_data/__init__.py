"""Football-data identity and relationship foundation.

Entities own internal UUID identities. External provider identifiers are
mapped separately so that official provider identifiers never become the
domain identity. Timestamps are stored as timezone-aware UTC datetimes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from enum import Enum
from uuid import UUID

from fpl.domain.errors import DomainError
from fpl.domain.football_data.season_rules import (
    ChipRules,
    InvalidSeasonRules,
    LineupRules,
    RuleFieldProvenance,
    RuleValueSource,
    ScoringRules,
    SeasonRules,
    SeasonRulesError,
    SeasonRuleSet,
    SeasonRulesHistory,
    SeasonRulesNotFound,
    SeasonRulesReference,
    SeasonRulesSource,
    SeasonRulesVersionConflict,
    SquadRules,
    TransferRules,
    rule_change_summary,
)
from fpl.domain.identity import ExternalIdentifiers

__all__ = [
    "ChipRules",
    "Club",
    "DeadlineChange",
    "Fixture",
    "FootballDataError",
    "Gameweek",
    "InvalidClub",
    "InvalidFixture",
    "InvalidGameweek",
    "InvalidPlayer",
    "InvalidPlayerGameweekStats",
    "InvalidPlayerSeason",
    "InvalidSeason",
    "InvalidSeasonRules",
    "LineupRules",
    "Player",
    "PlayerGameweekStats",
    "PlayerSeason",
    "PlayerSeasonChange",
    "Position",
    "RuleFieldProvenance",
    "RuleValueSource",
    "ScoringRules",
    "Season",
    "SeasonRuleSet",
    "SeasonRules",
    "SeasonRulesError",
    "SeasonRulesHistory",
    "SeasonRulesNotFound",
    "SeasonRulesReference",
    "SeasonRulesSource",
    "SeasonRulesVersionConflict",
    "SquadRules",
    "TransferRules",
    "price_from_api_now_cost",
    "price_to_api_now_cost",
    "rule_change_summary",
]


class FootballDataError(DomainError):
    """Base class for football-data domain-rule violations."""


class InvalidClub(FootballDataError):
    """Raised when a club is not valid."""


class InvalidSeason(FootballDataError):
    """Raised when a season is not valid."""


class InvalidPlayer(FootballDataError):
    """Raised when a player is not valid."""


class InvalidGameweek(FootballDataError):
    """Raised when a gameweek is not valid."""


class InvalidPlayerSeason(FootballDataError):
    """Raised when a player-season record is not valid."""


class InvalidPlayerGameweekStats(FootballDataError):
    """Raised when player-gameweek statistics are not valid."""


class InvalidFixture(FootballDataError):
    """Raised when a fixture is not valid."""


def _as_utc[ErrorType: FootballDataError](
    value: datetime,
    error_type: type[ErrorType],
    field_name: str,
) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise error_type(f"{field_name} must be timezone-aware")
    return value.astimezone(UTC)


def _require_text[ErrorType: FootballDataError](
    value: str,
    error_type: type[ErrorType],
    field_name: str,
) -> str:
    if not value.strip():
        raise error_type(f"{field_name} must not be blank")
    return value


_PRICE_QUANTUM = Decimal("0.1")


def _require_finite[ErrorType: FootballDataError](
    value: Decimal,
    error_type: type[ErrorType],
    field_name: str,
) -> Decimal:
    if not isinstance(value, Decimal):
        raise error_type(f"{field_name} must be a Decimal")
    if not value.is_finite():
        raise error_type(f"{field_name} must be a finite number")
    return value


def _require_finite_non_negative[ErrorType: FootballDataError](
    value: Decimal,
    error_type: type[ErrorType],
    field_name: str,
) -> Decimal:
    value = _require_finite(value, error_type, field_name)
    if value < 0:
        raise error_type(f"{field_name} must not be negative")
    return value


def _require_price[ErrorType: FootballDataError](
    value: Decimal,
    error_type: type[ErrorType],
    field_name: str,
) -> Decimal:
    value = _require_finite(value, error_type, field_name)
    if value <= 0:
        raise error_type(f"{field_name} must be positive")
    if value < _PRICE_QUANTUM:
        raise error_type(f"{field_name} must be at least 0.1 million")
    try:
        quantised = value.quantize(_PRICE_QUANTUM)
    except InvalidOperation:
        raise error_type(
            f"{field_name} must be an exact multiple of 0.1 million"
        ) from None
    if quantised != value:
        raise error_type(f"{field_name} must be an exact multiple of 0.1 million")
    return quantised


def _require_count[ErrorType: FootballDataError](
    value: int,
    error_type: type[ErrorType],
    field_name: str,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise error_type(f"{field_name} must be an integer")
    if value < 0:
        raise error_type(f"{field_name} must not be negative")
    return value


def _require_integer[ErrorType: FootballDataError](
    value: int,
    error_type: type[ErrorType],
    field_name: str,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise error_type(f"{field_name} must be an integer")
    return value


def price_from_api_now_cost(now_cost: int) -> Decimal:
    """Convert the official API integer tenths to ``Decimal`` GBP millions."""
    if isinstance(now_cost, bool) or not isinstance(now_cost, int):
        raise InvalidPlayerSeason("Official API now_cost must be an integer")
    if now_cost < 1:
        raise InvalidPlayerSeason("Official API now_cost must be positive")
    return (Decimal(now_cost) / 10).quantize(_PRICE_QUANTUM)


def price_to_api_now_cost(price: Decimal) -> int:
    """Convert ``Decimal`` GBP millions to the official integer tenths."""
    quantised = _require_price(price, InvalidPlayerSeason, "Price")
    return int(quantised * 10)


@dataclass(frozen=True)
class Club:
    """An independent football club with internal and external identity."""

    id: UUID
    name: str
    external_ids: ExternalIdentifiers

    def __post_init__(self) -> None:
        _require_text(self.name, InvalidClub, "Club name")
        self.external_ids.require("fpl")


@dataclass(frozen=True)
class Season:
    """An FPL season that provides context for the football data."""

    id: UUID
    label: str

    def __post_init__(self) -> None:
        _require_text(self.label, InvalidSeason, "Season label")


@dataclass(frozen=True)
class Player:
    """Persistent player identity that survives across seasons."""

    id: UUID
    name: str
    external_ids: ExternalIdentifiers

    def __post_init__(self) -> None:
        _require_text(self.name, InvalidPlayer, "Player name")
        self.external_ids.require("fpl")


@dataclass(frozen=True)
class DeadlineChange:
    """One preserved change to a gameweek deadline."""

    previous_deadline: datetime
    new_deadline: datetime
    changed_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "previous_deadline",
            _as_utc(
                self.previous_deadline,
                InvalidGameweek,
                "Previous deadline",
            ),
        )
        object.__setattr__(
            self,
            "new_deadline",
            _as_utc(self.new_deadline, InvalidGameweek, "New deadline"),
        )
        object.__setattr__(
            self,
            "changed_at",
            _as_utc(self.changed_at, InvalidGameweek, "Deadline change timestamp"),
        )


@dataclass(frozen=True)
class Gameweek:
    """A gameweek scoped to one season, with a preserved deadline history."""

    id: UUID
    season_id: UUID
    number: int
    deadline: datetime
    deadline_changes: tuple[DeadlineChange, ...] = ()

    def __post_init__(self) -> None:
        if self.number < 1:
            raise InvalidGameweek("Gameweek number must be positive")
        object.__setattr__(
            self,
            "deadline",
            _as_utc(self.deadline, InvalidGameweek, "Gameweek deadline"),
        )
        object.__setattr__(self, "deadline_changes", tuple(self.deadline_changes))

    def reschedule(self, new_deadline: datetime, changed_at: datetime) -> Gameweek:
        """Return this gameweek with a new deadline and preserved history."""
        deadline_utc = _as_utc(new_deadline, InvalidGameweek, "New deadline")
        change = DeadlineChange(
            previous_deadline=self.deadline,
            new_deadline=deadline_utc,
            changed_at=changed_at,
        )
        return Gameweek(
            id=self.id,
            season_id=self.season_id,
            number=self.number,
            deadline=deadline_utc,
            deadline_changes=(*self.deadline_changes, change),
        )


class Position(Enum):
    """Official FPL player position."""

    GOALKEEPER = "GK"
    DEFENDER = "DEF"
    MIDFIELDER = "MID"
    FORWARD = "FWD"


@dataclass(frozen=True)
class PlayerSeasonChange:
    """One preserved change to season-specific player information."""

    previous_club_id: UUID
    new_club_id: UUID
    previous_position: Position
    new_position: Position
    previous_price: Decimal
    new_price: Decimal
    changed_at: datetime

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "previous_price",
            _require_price(self.previous_price, InvalidPlayerSeason, "Previous price"),
        )
        object.__setattr__(
            self,
            "new_price",
            _require_price(self.new_price, InvalidPlayerSeason, "New price"),
        )
        object.__setattr__(
            self,
            "changed_at",
            _as_utc(
                self.changed_at,
                InvalidPlayerSeason,
                "Player-season change timestamp",
            ),
        )


@dataclass(frozen=True)
class PlayerSeason:
    """One player's FPL-specific information for exactly one season."""

    id: UUID
    player_id: UUID
    season_id: UUID
    club_id: UUID
    position: Position
    price: Decimal
    changes: tuple[PlayerSeasonChange, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(
            self,
            "price",
            _require_price(self.price, InvalidPlayerSeason, "Price"),
        )
        object.__setattr__(self, "changes", tuple(self.changes))

    def change_price(self, new_price: Decimal, changed_at: datetime) -> PlayerSeason:
        """Return an updated record that preserves the previous price."""
        return self._with_change(
            club_id=self.club_id,
            position=self.position,
            price=new_price,
            changed_at=changed_at,
        )

    def change_club(self, new_club_id: UUID, changed_at: datetime) -> PlayerSeason:
        """Return an updated record that preserves the previous club."""
        return self._with_change(
            club_id=new_club_id,
            position=self.position,
            price=self.price,
            changed_at=changed_at,
        )

    def change_position(
        self,
        new_position: Position,
        changed_at: datetime,
    ) -> PlayerSeason:
        """Return an updated record that preserves the previous position."""
        return self._with_change(
            club_id=self.club_id,
            position=new_position,
            price=self.price,
            changed_at=changed_at,
        )

    def _with_change(
        self,
        *,
        club_id: UUID,
        position: Position,
        price: Decimal,
        changed_at: datetime,
    ) -> PlayerSeason:
        change = PlayerSeasonChange(
            previous_club_id=self.club_id,
            new_club_id=club_id,
            previous_position=self.position,
            new_position=position,
            previous_price=self.price,
            new_price=price,
            changed_at=changed_at,
        )
        return PlayerSeason(
            id=self.id,
            player_id=self.player_id,
            season_id=self.season_id,
            club_id=club_id,
            position=position,
            price=price,
            changes=(*self.changes, change),
        )


@dataclass(frozen=True)
class PlayerGameweekStats:
    """Aggregated statistics for one player season in one gameweek.

    The fields model the complete official ``element-summary/{player_id}``
    ``history`` performance record. Double gameweeks are combined into this
    single record rather than split into multiple records for the same player
    and gameweek.
    """

    id: UUID
    player_season_id: UUID
    gameweek_id: UUID
    minutes_played: int
    goals: int
    assists: int
    expected_goals: Decimal
    expected_assists: Decimal
    total_points: int = 0
    clean_sheets: int = 0
    goals_conceded: int = 0
    own_goals: int = 0
    penalties_saved: int = 0
    penalties_missed: int = 0
    yellow_cards: int = 0
    red_cards: int = 0
    saves: int = 0
    bonus: int = 0
    bps: int = 0
    influence: Decimal = Decimal("0")
    creativity: Decimal = Decimal("0")
    threat: Decimal = Decimal("0")
    ict_index: Decimal = Decimal("0")
    starts: int = 0
    expected_goal_involvements: Decimal = Decimal("0")
    expected_goals_conceded: Decimal = Decimal("0")
    defensive_contribution: int = 0

    def __post_init__(self) -> None:
        for field_name in (
            "minutes_played",
            "goals",
            "assists",
            "clean_sheets",
            "goals_conceded",
            "own_goals",
            "penalties_saved",
            "penalties_missed",
            "yellow_cards",
            "red_cards",
            "saves",
            "bonus",
            "starts",
            "defensive_contribution",
        ):
            _require_count(
                getattr(self, field_name),
                InvalidPlayerGameweekStats,
                field_name.replace("_", " ").capitalize(),
            )
        for field_name in ("total_points", "bps"):
            _require_integer(
                getattr(self, field_name),
                InvalidPlayerGameweekStats,
                field_name.replace("_", " ").capitalize(),
            )
        for field_name in (
            "expected_goals",
            "expected_assists",
            "expected_goal_involvements",
            "expected_goals_conceded",
        ):
            _require_finite_non_negative(
                getattr(self, field_name),
                InvalidPlayerGameweekStats,
                field_name.replace("_", " ").capitalize(),
            )
        for field_name in ("influence", "creativity", "threat", "ict_index"):
            _require_finite(
                getattr(self, field_name),
                InvalidPlayerGameweekStats,
                field_name.replace("_", " ").capitalize(),
            )

    @property
    def key(self) -> tuple[UUID, UUID]:
        """Natural key for one aggregated player-season/gameweek record."""
        return (self.player_season_id, self.gameweek_id)


@dataclass(frozen=True)
class Fixture:
    """An individual fixture that references its gameweek and participating clubs."""

    id: UUID
    gameweek_id: UUID
    home_club_id: UUID
    away_club_id: UUID
    kickoff: datetime | None

    def __post_init__(self) -> None:
        if self.home_club_id == self.away_club_id:
            raise InvalidFixture("A club cannot play itself")
        if self.kickoff is not None:
            object.__setattr__(
                self,
                "kickoff",
                _as_utc(self.kickoff, InvalidFixture, "Fixture kickoff"),
            )

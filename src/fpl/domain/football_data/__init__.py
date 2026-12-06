"""Football-data identity and relationship foundation.

Entities own internal UUID identities. External provider identifiers are
mapped separately so that official provider identifiers never become the
domain identity. Timestamps are stored as timezone-aware UTC datetimes.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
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


def _require_finite_non_negative[ErrorType: FootballDataError](
    value: Decimal,
    error_type: type[ErrorType],
    field_name: str,
) -> Decimal:
    if not value.is_finite():
        raise error_type(f"{field_name} must be a finite number")
    if value < 0:
        raise error_type(f"{field_name} must not be negative")
    return value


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
        _require_finite_non_negative(
            self.previous_price,
            InvalidPlayerSeason,
            "Previous price",
        )
        _require_finite_non_negative(
            self.new_price,
            InvalidPlayerSeason,
            "New price",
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
        _require_finite_non_negative(self.price, InvalidPlayerSeason, "Price")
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

    Double gameweeks are combined into this single record rather than split
    into multiple records for the same player and gameweek.
    """

    id: UUID
    player_season_id: UUID
    gameweek_id: UUID
    minutes_played: int
    goals: int
    assists: int
    expected_goals: Decimal
    expected_assists: Decimal

    def __post_init__(self) -> None:
        for field_name in ("minutes_played", "goals", "assists"):
            if getattr(self, field_name) < 0:
                raise InvalidPlayerGameweekStats(
                    f"{field_name.replace('_', ' ').capitalize()} must not be negative"
                )
        _require_finite_non_negative(
            self.expected_goals,
            InvalidPlayerGameweekStats,
            "Expected goals",
        )
        _require_finite_non_negative(
            self.expected_assists,
            InvalidPlayerGameweekStats,
            "Expected assists",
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

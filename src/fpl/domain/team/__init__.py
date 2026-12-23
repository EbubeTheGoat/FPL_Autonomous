"""Domain model for actual FPL team state.

The FPLTeam aggregate represents the synchronised, current state of one real FPL
team. It is distinct from TeamManagementPlan and is never mutated by planning.
All invariants are enforced at construction and at every intention-revealing copy
method by validating against an exact SeasonRules snapshot.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from enum import Enum
from uuid import UUID

from fpl.domain.errors import DomainError
from fpl.domain.football_data import (
    ChipRules,
    LineupRules,
    Position,
    SeasonRules,
    SquadRules,
    TransferRules,
)

__all__ = [
    "Budget",
    "ChipState",
    "ChipStatus",
    "ChipType",
    "FPLTeam",
    "Formation",
    "FreeTransferBalance",
    "InvalidBudget",
    "InvalidChipState",
    "InvalidFPLTeam",
    "InvalidFreeTransferBalance",
    "InvalidLineup",
    "InvalidSquad",
    "Lineup",
    "Squad",
    "SquadEntry",
    "TeamError",
]


class TeamError(DomainError):
    """Base class for team-state domain-rule violations."""


class InvalidSquad(TeamError):
    """Raised when a squad or squad entry is not valid."""


class InvalidLineup(TeamError):
    """Raised when a lineup or formation is not valid."""


class InvalidBudget(TeamError):
    """Raised when a budget value is not valid."""


class InvalidFreeTransferBalance(TeamError):
    """Raised when a free-transfer balance is not valid."""


class InvalidChipState(TeamError):
    """Raised when chip state is not valid."""


class InvalidFPLTeam(TeamError):
    """Raised when an FPL team aggregate is not valid."""


_PRICE_QUANTUM = Decimal("0.1")


def _require_price(
    value: Decimal,
    error_type: type[TeamError],
    field_name: str,
) -> Decimal:
    if not isinstance(value, Decimal):
        raise error_type(f"{field_name} must be a Decimal")
    if not value.is_finite():
        raise error_type(f"{field_name} must be a finite number")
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


def _require_bank(value: Decimal) -> Decimal:
    if not isinstance(value, Decimal):
        raise InvalidBudget("Bank must be a Decimal")
    if not value.is_finite():
        raise InvalidBudget("Bank must be a finite number")
    if value < 0:
        raise InvalidBudget("Bank must not be negative")
    try:
        quantised = value.quantize(_PRICE_QUANTUM)
    except InvalidOperation:
        raise InvalidBudget("Bank must be an exact multiple of 0.1 million") from None
    if quantised != value:
        raise InvalidBudget("Bank must be an exact multiple of 0.1 million")
    return quantised


def _require_non_negative_int(
    value: int,
    error_type: type[TeamError],
    field_name: str,
) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise error_type(f"{field_name} must be an integer")
    if value < 0:
        raise error_type(f"{field_name} must not be negative")
    return value


@dataclass(frozen=True)
class SquadEntry:
    """One owner-specific squad slot referencing a player season."""

    player_season_id: UUID
    player_id: UUID
    season_id: UUID
    club_id: UUID
    position: Position
    purchase_price: Decimal
    selling_price: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.position, Position):
            raise InvalidSquad("Position must be a Position")
        object.__setattr__(
            self,
            "purchase_price",
            _require_price(self.purchase_price, InvalidSquad, "Purchase price"),
        )
        object.__setattr__(
            self,
            "selling_price",
            _require_price(self.selling_price, InvalidSquad, "Selling price"),
        )


@dataclass(frozen=True)
class Squad:
    """The current 15-player FPL squad."""

    entries: tuple[SquadEntry, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "entries", tuple(self.entries))
        for entry in self.entries:
            if not isinstance(entry, SquadEntry):
                raise InvalidSquad("Squad entries must be SquadEntry values")

    def validate_against(self, rules: SquadRules, season_id: UUID) -> None:
        if len(self.entries) != rules.size:
            raise InvalidSquad("Squad size does not match season rules")
        seen_player_seasons: set[UUID] = set()
        seen_players: set[UUID] = set()
        position_counts = {
            Position.GOALKEEPER: 0,
            Position.DEFENDER: 0,
            Position.MIDFIELDER: 0,
            Position.FORWARD: 0,
        }
        club_counts: dict[UUID, int] = {}
        for entry in self.entries:
            if entry.season_id != season_id:
                raise InvalidSquad("Squad entry season does not match team season")
            if entry.player_season_id in seen_player_seasons:
                raise InvalidSquad("Squad contains a duplicate player season")
            if entry.player_id in seen_players:
                raise InvalidSquad("Squad contains a duplicate player")
            seen_player_seasons.add(entry.player_season_id)
            seen_players.add(entry.player_id)
            position_counts[entry.position] += 1
            club_counts[entry.club_id] = club_counts.get(entry.club_id, 0) + 1

        if position_counts[Position.GOALKEEPER] != rules.goalkeepers:
            raise InvalidSquad("Goalkeeper count does not match season rules")
        if position_counts[Position.DEFENDER] != rules.defenders:
            raise InvalidSquad("Defender count does not match season rules")
        if position_counts[Position.MIDFIELDER] != rules.midfielders:
            raise InvalidSquad("Midfielder count does not match season rules")
        if position_counts[Position.FORWARD] != rules.forwards:
            raise InvalidSquad("Forward count does not match season rules")
        if any(count > rules.max_players_per_club for count in club_counts.values()):
            raise InvalidSquad("Squad exceeds maximum players per club")

    def entry_for(self, player_season_id: UUID) -> SquadEntry:
        for entry in self.entries:
            if entry.player_season_id == player_season_id:
                return entry
        raise InvalidLineup("Player is not in the squad")


@dataclass(frozen=True)
class Formation:
    """Starting-XI formation as DEF-MID-FWD counts (GK is always 1)."""

    defenders: int
    midfielders: int
    forwards: int

    def __post_init__(self) -> None:
        for name, value in (
            ("Defenders", self.defenders),
            ("Midfielders", self.midfielders),
            ("Forwards", self.forwards),
        ):
            _require_non_negative_int(value, InvalidLineup, name)
        if self.defenders + self.midfielders + self.forwards != 10:
            raise InvalidLineup("Formation must contain exactly 10 outfield starters")


@dataclass(frozen=True)
class Lineup:
    """Starting XI, ordered bench, captain and vice-captain."""

    formation: Formation
    starting_xi: tuple[UUID, ...]
    bench: tuple[UUID, ...]
    captain_player_season_id: UUID
    vice_captain_player_season_id: UUID

    def __post_init__(self) -> None:
        if not isinstance(self.formation, Formation):
            raise InvalidLineup("Formation must be a Formation")
        object.__setattr__(self, "starting_xi", tuple(self.starting_xi))
        object.__setattr__(self, "bench", tuple(self.bench))

    def validate_against(self, squad: Squad, rules: LineupRules) -> None:
        if len(self.starting_xi) != rules.starting_size:
            raise InvalidLineup("Starting XI size does not match season rules")
        if len(self.bench) != rules.bench_size:
            raise InvalidLineup("Bench size does not match season rules")
        if len(set(self.starting_xi)) != len(self.starting_xi):
            raise InvalidLineup("Starting XI contains a duplicate player")
        if len(set(self.bench)) != len(self.bench):
            raise InvalidLineup("Bench contains a duplicate player")
        if set(self.starting_xi).intersection(self.bench):
            raise InvalidLineup("A player cannot be in both starting XI and bench")

        starting_entries = [squad.entry_for(pid) for pid in self.starting_xi]
        bench_entries = [squad.entry_for(pid) for pid in self.bench]

        starting_counts = {p: 0 for p in Position}
        for entry in starting_entries:
            starting_counts[entry.position] += 1
        if starting_counts[Position.GOALKEEPER] != 1:
            raise InvalidLineup("Starting XI must contain exactly one goalkeeper")
        if starting_counts[Position.DEFENDER] != self.formation.defenders:
            raise InvalidLineup("Formation does not match starting defenders")
        if starting_counts[Position.MIDFIELDER] != self.formation.midfielders:
            raise InvalidLineup("Formation does not match starting midfielders")
        if starting_counts[Position.FORWARD] != self.formation.forwards:
            raise InvalidLineup("Formation does not match starting forwards")
        if not (
            rules.defender_min
            <= starting_counts[Position.DEFENDER]
            <= rules.defender_max
        ):
            raise InvalidLineup("Starting defender count violates season rules")
        if not (
            rules.midfielder_min
            <= starting_counts[Position.MIDFIELDER]
            <= rules.midfielder_max
        ):
            raise InvalidLineup("Starting midfielder count violates season rules")
        if not (
            rules.forward_min <= starting_counts[Position.FORWARD] <= rules.forward_max
        ):
            raise InvalidLineup("Starting forward count violates season rules")

        bench_counts = {p: 0 for p in Position}
        for entry in bench_entries:
            bench_counts[entry.position] += 1
        if bench_counts[Position.GOALKEEPER] != rules.bench_goalkeepers:
            raise InvalidLineup("Bench goalkeeper count violates season rules")
        bench_outfield = (
            bench_counts[Position.DEFENDER]
            + bench_counts[Position.MIDFIELDER]
            + bench_counts[Position.FORWARD]
        )
        if bench_outfield != rules.bench_outfield:
            raise InvalidLineup("Bench outfield count violates season rules")
        if bench_entries and bench_entries[0].position != Position.GOALKEEPER:
            raise InvalidLineup("Bench goalkeeper must be first")

        if self.captain_player_season_id not in self.starting_xi:
            raise InvalidLineup("Captain must be in the starting XI")
        if self.vice_captain_player_season_id not in self.starting_xi:
            raise InvalidLineup("Vice-captain must be in the starting XI")
        if self.captain_player_season_id == self.vice_captain_player_season_id:
            raise InvalidLineup("Captain and vice-captain must be different players")


@dataclass(frozen=True)
class Budget:
    """Current team bank in GBP millions (exact tenths)."""

    bank: Decimal

    def __post_init__(self) -> None:
        object.__setattr__(self, "bank", _require_bank(self.bank))

    def realisable_value(self, entries: tuple[SquadEntry, ...]) -> Decimal:
        return sum((entry.selling_price for entry in entries), self.bank)


@dataclass(frozen=True)
class FreeTransferBalance:
    """Current available free-transfer count."""

    available: int

    def __post_init__(self) -> None:
        _require_non_negative_int(
            self.available, InvalidFreeTransferBalance, "Available"
        )

    def validate_against(self, rules: TransferRules) -> None:
        if self.available > rules.max_saved:
            raise InvalidFreeTransferBalance(
                "Available free transfers exceed the maximum saved"
            )


class ChipType(Enum):
    """Official FPL chip types."""

    WILDCARD = "wildcard"
    FREE_HIT = "free_hit"
    TRIPLE_CAPTAIN = "triple_captain"
    BENCH_BOOST = "bench_boost"


@dataclass(frozen=True)
class ChipStatus:
    """Availability and usage state for one chip type."""

    chip_type: ChipType
    available: int
    used: int
    active: bool

    def __post_init__(self) -> None:
        if not isinstance(self.chip_type, ChipType):
            raise InvalidChipState("Chip type must be a ChipType")
        _require_non_negative_int(self.available, InvalidChipState, "Available")
        _require_non_negative_int(self.used, InvalidChipState, "Used")
        if not isinstance(self.active, bool):
            raise InvalidChipState("Active must be a boolean")
        if self.active and self.used < 1:
            raise InvalidChipState("An active chip must have been used")


@dataclass(frozen=True)
class ChipState:
    """Current chip availability/usage state for the team."""

    statuses: tuple[ChipStatus, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "statuses", tuple(self.statuses))
        seen: set[ChipType] = set()
        for status in self.statuses:
            if not isinstance(status, ChipStatus):
                raise InvalidChipState("Chip statuses must be ChipStatus values")
            if status.chip_type in seen:
                raise InvalidChipState("Chip state contains a duplicate chip type")
            seen.add(status.chip_type)
        expected = set(ChipType)
        if seen != expected:
            raise InvalidChipState(
                "Chip state must contain every chip type exactly once"
            )

    def status_of(self, chip_type: ChipType) -> ChipStatus:
        for status in self.statuses:
            if status.chip_type == chip_type:
                return status
        raise InvalidChipState("Chip type is missing from chip state")

    def validate_against(self, rules: ChipRules) -> None:
        limits = {
            ChipType.WILDCARD: rules.wildcard_per_set * rules.sets_per_season,
            ChipType.FREE_HIT: rules.free_hit_per_set * rules.sets_per_season,
            ChipType.TRIPLE_CAPTAIN: (
                rules.triple_captain_per_set * rules.sets_per_season
            ),
            ChipType.BENCH_BOOST: rules.bench_boost_per_set * rules.sets_per_season,
        }
        for status in self.statuses:
            limit = limits[status.chip_type]
            if status.used + status.available > limit:
                raise InvalidChipState("Chip usage exceeds season rules")
            if status.used > limit or status.available > limit:
                raise InvalidChipState("Chip count exceeds season rules")


@dataclass(frozen=True)
class FPLTeam:
    """Actual synchronised FPL team state (aggregate root)."""

    id: UUID
    season_id: UUID
    squad: Squad
    lineup: Lineup
    budget: Budget
    free_transfers: FreeTransferBalance
    chips: ChipState

    def __post_init__(self) -> None:
        if not isinstance(self.squad, Squad):
            raise InvalidFPLTeam("Squad must be a Squad")
        if not isinstance(self.lineup, Lineup):
            raise InvalidFPLTeam("Lineup must be a Lineup")
        if not isinstance(self.budget, Budget):
            raise InvalidFPLTeam("Budget must be a Budget")
        if not isinstance(self.free_transfers, FreeTransferBalance):
            raise InvalidFPLTeam("Free transfers must be a FreeTransferBalance")
        if not isinstance(self.chips, ChipState):
            raise InvalidFPLTeam("Chips must be a ChipState")

    def validated(self, season_rules: SeasonRules) -> FPLTeam:
        if season_rules.season_id != self.season_id:
            raise InvalidFPLTeam("Season rules do not match team season")
        try:
            self.squad.validate_against(season_rules.rules.squad, self.season_id)
            self.lineup.validate_against(self.squad, season_rules.rules.lineup)
            self.free_transfers.validate_against(season_rules.rules.transfers)
            self.chips.validate_against(season_rules.rules.chips)
        except TeamError as error:
            raise InvalidFPLTeam(str(error)) from error
        # Budget has no cross-field invariant beyond its own value in this increment.
        return self

    def _copy(self, season_rules: SeasonRules, **changes: object) -> FPLTeam:
        return replace(self, **changes).validated(season_rules)

    def update_squad(self, squad: Squad, season_rules: SeasonRules) -> FPLTeam:
        return self._copy(season_rules, squad=squad)

    def update_lineup(self, lineup: Lineup, season_rules: SeasonRules) -> FPLTeam:
        return self._copy(season_rules, lineup=lineup)

    def update_budget(self, budget: Budget, season_rules: SeasonRules) -> FPLTeam:
        return self._copy(season_rules, budget=budget)

    def update_free_transfers(
        self, free_transfers: FreeTransferBalance, season_rules: SeasonRules
    ) -> FPLTeam:
        return self._copy(season_rules, free_transfers=free_transfers)

    def update_chips(self, chips: ChipState, season_rules: SeasonRules) -> FPLTeam:
        return self._copy(season_rules, chips=chips)

    def update_team_state(
        self,
        *,
        season_rules: SeasonRules,
        squad: Squad,
        lineup: Lineup,
        budget: Budget,
        free_transfers: FreeTransferBalance,
        chips: ChipState,
    ) -> FPLTeam:
        return self._copy(
            season_rules,
            squad=squad,
            lineup=lineup,
            budget=budget,
            free_transfers=free_transfers,
            chips=chips,
        )

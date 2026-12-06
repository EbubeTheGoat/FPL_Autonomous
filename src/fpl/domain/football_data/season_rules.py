"""Versioned, immutable snapshots of official season rules.

A :class:`SeasonRules` snapshot is a value object identified by a season and a
positive integer version. Historical snapshots are retained by a
:class:`SeasonRulesHistory`; publishing a correction creates a new version and
never overwrites an existing one.

The rule values themselves are supplied by the caller. This module deliberately
does not hardcode live values such as gameweek or chip deadlines, which must be
sourced from the official API.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID

from fpl.domain.errors import DomainError


class SeasonRulesError(DomainError):
    """Base class for season-rules violations."""


class InvalidSeasonRules(SeasonRulesError):
    """Raised when a rules snapshot is malformed or internally inconsistent."""


class SeasonRulesNotFound(SeasonRulesError):
    """Raised when a historical rules version cannot be resolved."""


class SeasonRulesVersionConflict(SeasonRulesError):
    """Raised when a version would be overwritten or published out of order."""


def _require_int(value: int, field_name: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int):
        raise InvalidSeasonRules(f"{field_name} must be an integer")


def _require_positive_int(value: int, field_name: str) -> None:
    _require_int(value, field_name)
    if value < 1:
        raise InvalidSeasonRules(f"{field_name} must be positive")


def _require_non_negative_int(value: int, field_name: str) -> None:
    _require_int(value, field_name)
    if value < 0:
        raise InvalidSeasonRules(f"{field_name} must not be negative")


def _require_bool(value: bool, field_name: str) -> None:
    if not isinstance(value, bool):
        raise InvalidSeasonRules(f"{field_name} must be a boolean")


def _require_text(value: str, field_name: str) -> None:
    if not value.strip():
        raise InvalidSeasonRules(f"{field_name} must not be blank")


def _as_utc(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidSeasonRules(f"{field_name} must be timezone-aware")
    return value.astimezone(UTC)


class RuleValueSource(StrEnum):
    """Where an individual rule value came from."""

    OFFICIAL_FPL_API = "official-fpl-api"
    VERIFIED_SUPPLEMENT = "verified-supplement"


@dataclass(frozen=True)
class RuleFieldProvenance:
    """The source of one rule field within a snapshot."""

    field: str
    source: RuleValueSource

    def __post_init__(self) -> None:
        _require_text(self.field, "Rule field")
        if not isinstance(self.source, RuleValueSource):
            raise InvalidSeasonRules(
                "Rule provenance source must be a RuleValueSource value"
            )


@dataclass(frozen=True)
class SquadRules:
    """Official squad size, position composition and club limit."""

    size: int
    goalkeepers: int
    defenders: int
    midfielders: int
    forwards: int
    max_players_per_club: int
    temporary_over_limit_after_real_transfer: bool

    def __post_init__(self) -> None:
        _require_positive_int(self.size, "Squad size")
        _require_positive_int(self.goalkeepers, "Goalkeeper count")
        _require_positive_int(self.defenders, "Defender count")
        _require_positive_int(self.midfielders, "Midfielder count")
        _require_positive_int(self.forwards, "Forward count")
        _require_positive_int(
            self.max_players_per_club,
            "Maximum players per club",
        )
        _require_bool(
            self.temporary_over_limit_after_real_transfer,
            "Temporary over-limit flag",
        )

        if (
            self.goalkeepers + self.defenders + self.midfielders + self.forwards
            != self.size
        ):
            raise InvalidSeasonRules(
                "Squad position counts must add up to the squad size"
            )
        if self.max_players_per_club > self.size:
            raise InvalidSeasonRules(
                "Maximum players per club cannot exceed the squad size"
            )


@dataclass(frozen=True)
class LineupRules:
    """Official starting-XI, bench, formation and captain rules."""

    starting_size: int
    goalkeeper_min: int
    goalkeeper_max: int
    defender_min: int
    defender_max: int
    midfielder_min: int
    midfielder_max: int
    forward_min: int
    forward_max: int
    bench_size: int
    bench_goalkeepers: int
    bench_outfield: int
    captain_multiplier: int
    vice_captain_fallback: bool

    def __post_init__(self) -> None:
        _require_positive_int(self.starting_size, "Starting XI size")
        _require_non_negative_int(self.bench_size, "Bench size")
        _require_non_negative_int(self.bench_goalkeepers, "Bench goalkeeper count")
        _require_non_negative_int(self.bench_outfield, "Bench outfield count")
        _require_positive_int(self.captain_multiplier, "Captain multiplier")
        _require_bool(self.vice_captain_fallback, "Vice-captain fallback flag")

        bounds = (
            (self.goalkeeper_min, self.goalkeeper_max, "Goalkeeper"),
            (self.defender_min, self.defender_max, "Defender"),
            (self.midfielder_min, self.midfielder_max, "Midfielder"),
            (self.forward_min, self.forward_max, "Forward"),
        )
        for minimum, maximum, position in bounds:
            _require_non_negative_int(minimum, f"{position} minimum")
            _require_non_negative_int(maximum, f"{position} maximum")
            if minimum > maximum:
                raise InvalidSeasonRules(
                    f"{position} minimum cannot exceed its maximum"
                )

        if self.bench_goalkeepers + self.bench_outfield != self.bench_size:
            raise InvalidSeasonRules("Bench composition must add up to the bench size")


@dataclass(frozen=True)
class TransferRules:
    """Official transfer allowance and points-hit rules."""

    unlimited_before_first_deadline: bool
    free_per_gameweek: int
    max_saved: int
    extra_transfer_cost: int
    max_per_gameweek: int
    chips_exempt_from_maximum: bool

    def __post_init__(self) -> None:
        _require_bool(
            self.unlimited_before_first_deadline,
            "Unlimited pre-deadline transfers flag",
        )
        _require_positive_int(self.free_per_gameweek, "Free transfers per gameweek")
        _require_non_negative_int(self.max_saved, "Maximum saved transfers")
        _require_non_negative_int(self.extra_transfer_cost, "Extra transfer cost")
        _require_positive_int(
            self.max_per_gameweek,
            "Maximum transfers per gameweek",
        )
        _require_bool(
            self.chips_exempt_from_maximum,
            "Chip exemption flag",
        )

        if self.max_saved < self.free_per_gameweek:
            raise InvalidSeasonRules(
                "Maximum saved transfers cannot be below the free allowance"
            )
        if self.max_per_gameweek < self.free_per_gameweek:
            raise InvalidSeasonRules(
                "Maximum transfers cannot be below the free allowance"
            )


@dataclass(frozen=True)
class ChipRules:
    """Official chip counts and interaction rules for a season."""

    sets_per_season: int
    wildcard_per_set: int
    free_hit_per_set: int
    triple_captain_per_set: int
    bench_boost_per_set: int
    only_one_per_gameweek: bool
    free_hit_not_consecutive: bool
    triple_captain_multiplier: int
    triple_captain_vice_captain_fallback: bool
    triple_captain_refunded_if_unused: bool

    def __post_init__(self) -> None:
        _require_positive_int(self.sets_per_season, "Chip sets per season")
        _require_non_negative_int(self.wildcard_per_set, "Wildcard count")
        _require_non_negative_int(self.free_hit_per_set, "Free Hit count")
        _require_non_negative_int(
            self.triple_captain_per_set,
            "Triple Captain count",
        )
        _require_non_negative_int(self.bench_boost_per_set, "Bench Boost count")
        _require_bool(
            self.only_one_per_gameweek,
            "One-chip-per-gameweek flag",
        )
        _require_bool(
            self.free_hit_not_consecutive,
            "Non-consecutive Free Hit flag",
        )
        _require_positive_int(
            self.triple_captain_multiplier,
            "Triple Captain multiplier",
        )
        _require_bool(
            self.triple_captain_vice_captain_fallback,
            "Triple Captain vice-captain fallback flag",
        )
        _require_bool(
            self.triple_captain_refunded_if_unused,
            "Triple Captain refund flag",
        )

        total_chips = (
            self.wildcard_per_set
            + self.free_hit_per_set
            + self.triple_captain_per_set
            + self.bench_boost_per_set
        )
        if total_chips < 1:
            raise InvalidSeasonRules("A chip set must contain at least one chip")


@dataclass(frozen=True)
class ScoringRules:
    """Official FPL point values for player actions."""

    appearance_under_60: int
    appearance_60_or_more: int
    goal_goalkeeper: int
    goal_defender: int
    goal_midfielder: int
    goal_forward: int
    assist: int
    clean_sheet_goalkeeper: int
    clean_sheet_defender: int
    clean_sheet_midfielder: int
    clean_sheet_forward: int
    saves_per_point: int
    penalty_save: int
    penalty_miss: int
    goals_conceded_per_deduction: int
    yellow_card: int
    red_card: int
    red_card_includes_yellow_card: bool
    own_goal: int
    defensive_contribution_defender_threshold: int
    defensive_contribution_midfielder_forward_threshold: int
    defensive_contribution_points: int
    defensive_contribution_capped: bool

    def __post_init__(self) -> None:
        non_negative_fields = (
            (self.appearance_under_60, "Appearance points under 60 minutes"),
            (self.appearance_60_or_more, "Appearance points from 60 minutes"),
            (self.goal_goalkeeper, "Goalkeeper goal points"),
            (self.goal_defender, "Defender goal points"),
            (self.goal_midfielder, "Midfielder goal points"),
            (self.goal_forward, "Forward goal points"),
            (self.assist, "Assist points"),
            (self.clean_sheet_goalkeeper, "Goalkeeper clean-sheet points"),
            (self.clean_sheet_defender, "Defender clean-sheet points"),
            (self.clean_sheet_midfielder, "Midfielder clean-sheet points"),
            (self.clean_sheet_forward, "Forward clean-sheet points"),
            (self.penalty_save, "Penalty-save points"),
            (self.defensive_contribution_points, "Defensive-contribution points"),
        )
        for value, field_name in non_negative_fields:
            _require_non_negative_int(value, field_name)

        positive_fields = (
            (self.saves_per_point, "Saves per point"),
            (self.goals_conceded_per_deduction, "Goals conceded per deduction"),
            (
                self.defensive_contribution_defender_threshold,
                "Defender defensive-contribution threshold",
            ),
            (
                self.defensive_contribution_midfielder_forward_threshold,
                "Midfielder/forward defensive-contribution threshold",
            ),
        )
        for value, field_name in positive_fields:
            _require_positive_int(value, field_name)

        signed_fields = (
            (self.penalty_miss, "Penalty-miss points"),
            (self.yellow_card, "Yellow-card points"),
            (self.red_card, "Red-card points"),
            (self.own_goal, "Own-goal points"),
        )
        for value, field_name in signed_fields:
            _require_int(value, field_name)

        _require_bool(
            self.red_card_includes_yellow_card,
            "Red-card includes yellow-card flag",
        )
        _require_bool(
            self.defensive_contribution_capped,
            "Defensive-contribution cap flag",
        )


@dataclass(frozen=True)
class SeasonRuleSet:
    """A complete, immutable snapshot of the supported rule groups."""

    squad: SquadRules
    lineup: LineupRules
    transfers: TransferRules
    chips: ChipRules
    scoring: ScoringRules

    def __post_init__(self) -> None:
        if not isinstance(self.squad, SquadRules):
            raise InvalidSeasonRules("Squad rules must be a SquadRules value")
        if not isinstance(self.lineup, LineupRules):
            raise InvalidSeasonRules("Lineup rules must be a LineupRules value")
        if not isinstance(self.transfers, TransferRules):
            raise InvalidSeasonRules("Transfer rules must be a TransferRules value")
        if not isinstance(self.chips, ChipRules):
            raise InvalidSeasonRules("Chip rules must be a ChipRules value")
        if not isinstance(self.scoring, ScoringRules):
            raise InvalidSeasonRules("Scoring rules must be a ScoringRules value")

        if self.lineup.starting_size + self.lineup.bench_size != self.squad.size:
            raise InvalidSeasonRules(
                "The starting XI and bench must contain the full squad"
            )

        position_limits = (
            (
                self.lineup.goalkeeper_max,
                self.squad.goalkeepers,
                "goalkeepers",
            ),
            (self.lineup.defender_max, self.squad.defenders, "defenders"),
            (
                self.lineup.midfielder_max,
                self.squad.midfielders,
                "midfielders",
            ),
            (self.lineup.forward_max, self.squad.forwards, "forwards"),
        )
        for lineup_maximum, squad_count, position in position_limits:
            if lineup_maximum > squad_count:
                raise InvalidSeasonRules(
                    f"Lineup maximum for {position} exceeds the squad count"
                )

        if self.lineup.bench_goalkeepers > self.squad.goalkeepers:
            raise InvalidSeasonRules(
                "Bench goalkeeper count exceeds the squad goalkeeper count"
            )

        outfield_squad_count = (
            self.squad.defenders + self.squad.midfielders + self.squad.forwards
        )
        if self.lineup.bench_outfield > outfield_squad_count:
            raise InvalidSeasonRules(
                "Bench outfield count exceeds the squad outfield count"
            )

        minimum_starters = (
            self.lineup.goalkeeper_min
            + self.lineup.defender_min
            + self.lineup.midfielder_min
            + self.lineup.forward_min
        )
        maximum_starters = (
            self.lineup.goalkeeper_max
            + self.lineup.defender_max
            + self.lineup.midfielder_max
            + self.lineup.forward_max
        )
        if not minimum_starters <= self.lineup.starting_size <= maximum_starters:
            raise InvalidSeasonRules(
                "The starting XI size must be reachable from the position bounds"
            )


def rule_change_summary(
    current: SeasonRuleSet,
    changed: SeasonRuleSet,
) -> tuple[str, ...]:
    """Describe the fields that differ between two complete rule sets.

    Changes are reported in rule-group order and then field-definition order,
    which keeps the result stable for auditing and version comparisons.
    """

    if not isinstance(current, SeasonRuleSet):
        raise InvalidSeasonRules("The current rules must be a SeasonRuleSet value")
    if not isinstance(changed, SeasonRuleSet):
        raise InvalidSeasonRules("The changed rules must be a SeasonRuleSet value")

    changes: list[str] = []
    for group in fields(current):
        current_group = getattr(current, group.name)
        changed_group = getattr(changed, group.name)
        for rule_field in fields(current_group):
            old_value = getattr(current_group, rule_field.name)
            new_value = getattr(changed_group, rule_field.name)
            if old_value != new_value:
                changes.append(
                    f"{group.name}.{rule_field.name}: {old_value} -> {new_value}"
                )
    return tuple(changes)


@dataclass(frozen=True)
class SeasonRulesReference:
    """A season-and-version reference to an exact historical snapshot."""

    season_id: UUID
    version: int

    def __post_init__(self) -> None:
        _require_positive_int(self.version, "SeasonRules version")


@dataclass(frozen=True)
class SeasonRulesSource:
    """Where and when a validated rules snapshot was retrieved."""

    provider: str
    endpoint: str
    retrieved_at: datetime
    payload_version: str | None = None

    def __post_init__(self) -> None:
        _require_text(self.provider, "Rules provider")
        _require_text(self.endpoint, "Rules endpoint")
        object.__setattr__(
            self,
            "retrieved_at",
            _as_utc(self.retrieved_at, "Rules retrieval timestamp"),
        )
        if self.payload_version is not None:
            _require_text(self.payload_version, "Rules payload version")


@dataclass(frozen=True)
class SeasonRules:
    """An immutable rules snapshot for one season and version."""

    season_id: UUID
    version: int
    rules: SeasonRuleSet
    source: SeasonRulesSource | None = None
    effective_from: datetime | None = None
    effective_until: datetime | None = None
    change_summary: tuple[str, ...] = ()
    provenance: tuple[RuleFieldProvenance, ...] = ()

    def __post_init__(self) -> None:
        _require_positive_int(self.version, "SeasonRules version")
        if not isinstance(self.rules, SeasonRuleSet):
            raise InvalidSeasonRules("Rules must be a SeasonRuleSet value")

        if self.source is not None and not isinstance(
            self.source,
            SeasonRulesSource,
        ):
            raise InvalidSeasonRules("Rules source must be a SeasonRulesSource value")

        if self.effective_from is not None:
            object.__setattr__(
                self,
                "effective_from",
                _as_utc(self.effective_from, "Rules effective-from timestamp"),
            )
        if self.effective_until is not None:
            object.__setattr__(
                self,
                "effective_until",
                _as_utc(self.effective_until, "Rules effective-until timestamp"),
            )
        if (
            self.effective_from is not None
            and self.effective_until is not None
            and self.effective_until <= self.effective_from
        ):
            raise InvalidSeasonRules(
                "Rules effective-until must be after effective-from"
            )

        if isinstance(self.change_summary, str):
            raise InvalidSeasonRules("Rules change summary must be a sequence")
        summary = tuple(self.change_summary)
        for entry in summary:
            _require_text(entry, "Rules change summary entry")
        object.__setattr__(self, "change_summary", summary)

        provenance = tuple(self.provenance)
        seen_fields: set[str] = set()
        for entry in provenance:
            if not isinstance(entry, RuleFieldProvenance):
                raise InvalidSeasonRules(
                    "Rules provenance entries must be RuleFieldProvenance values"
                )
            if entry.field in seen_fields:
                raise InvalidSeasonRules(
                    f"Rules provenance repeats the field {entry.field!r}"
                )
            seen_fields.add(entry.field)
        object.__setattr__(self, "provenance", provenance)

    @property
    def reference(self) -> SeasonRulesReference:
        """Return the reference that identifies this exact snapshot."""
        return SeasonRulesReference(season_id=self.season_id, version=self.version)


@dataclass(frozen=True)
class SeasonRulesHistory:
    """The ordered, immutable version history for one season."""

    season_id: UUID
    versions: tuple[SeasonRules, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "versions", tuple(self.versions))
        if not self.versions:
            raise InvalidSeasonRules(
                "A rules history must contain at least one version"
            )

        ordered = tuple(sorted(self.versions, key=lambda item: item.version))
        object.__setattr__(self, "versions", ordered)

        for rules in ordered:
            if rules.season_id != self.season_id:
                raise InvalidSeasonRules(
                    "All versions in a history must belong to the same season"
                )

        expected_versions = tuple(range(1, len(ordered) + 1))
        actual_versions = tuple(rules.version for rules in ordered)
        if actual_versions != expected_versions:
            raise InvalidSeasonRules(
                "SeasonRules versions must be contiguous and start at version 1"
            )

    @classmethod
    def start(cls, rules: SeasonRules) -> SeasonRulesHistory:
        """Start a season's history with its initial version-one snapshot."""
        if not isinstance(rules, SeasonRules):
            raise InvalidSeasonRules("The initial rules must be a SeasonRules value")
        if rules.version != 1:
            raise InvalidSeasonRules("A rules history must start at version 1")
        return cls(season_id=rules.season_id, versions=(rules,))

    @property
    def latest(self) -> SeasonRules:
        """Return the most recent rules snapshot."""
        return self.versions[-1]

    def publish(self, rules: SeasonRules) -> SeasonRulesHistory:
        """Return a new history with the next immutable rules version."""
        if not isinstance(rules, SeasonRules):
            raise InvalidSeasonRules("Published rules must be a SeasonRules value")
        if rules.season_id != self.season_id:
            raise InvalidSeasonRules(
                "Published rules must belong to the history's season"
            )
        if rules.version <= self.latest.version:
            raise SeasonRulesVersionConflict(
                f"SeasonRules version {rules.version} already exists"
            )
        if rules.version != self.latest.version + 1:
            raise SeasonRulesVersionConflict(
                f"The next SeasonRules version must be {self.latest.version + 1}"
            )
        return SeasonRulesHistory(
            season_id=self.season_id,
            versions=(*self.versions, rules),
        )

    def correct(self, rules: SeasonRuleSet) -> SeasonRulesHistory:
        """Publish a corrected rule set as the next version."""
        if not isinstance(rules, SeasonRuleSet):
            raise InvalidSeasonRules("Corrected rules must be a SeasonRuleSet value")
        next_version = self.latest.version + 1
        return self.publish(
            SeasonRules(
                season_id=self.season_id,
                version=next_version,
                rules=rules,
            )
        )

    def get(self, reference: SeasonRulesReference | int) -> SeasonRules:
        """Resolve an exact version or season-scoped reference."""
        if isinstance(reference, SeasonRulesReference):
            if reference.season_id != self.season_id:
                raise SeasonRulesNotFound(
                    "The rules reference belongs to a different season"
                )
            version = reference.version
        else:
            _require_positive_int(reference, "SeasonRules version")
            version = reference

        for rules in self.versions:
            if rules.version == version:
                return rules

        raise SeasonRulesNotFound(
            f"SeasonRules version {version} is not present in this history"
        )

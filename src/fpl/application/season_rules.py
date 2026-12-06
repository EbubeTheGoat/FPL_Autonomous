"""Application workflows for validated, versioned season-rule snapshots.

The official FPL API is authoritative for the rule values it exposes. A
per-season supplement supplies the remaining values. A retrieved value that
conflicts with the supplement is rejected rather than silently accepted, so a
published version always reflects reviewed rules.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, fields
from datetime import datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from fpl.application.ports.season_rules import SeasonRulesValidationFailure
from fpl.application.ports.unit_of_work import SeasonRulesUnitOfWork
from fpl.domain.football_data import (
    ChipRules,
    LineupRules,
    RuleFieldProvenance,
    RuleValueSource,
    ScoringRules,
    SeasonRules,
    SeasonRuleSet,
    SeasonRulesNotFound,
    SeasonRulesSource,
    SquadRules,
    TransferRules,
    rule_change_summary,
)

_RULE_GROUPS: tuple[tuple[str, type[Any]], ...] = (
    ("squad", SquadRules),
    ("lineup", LineupRules),
    ("transfers", TransferRules),
    ("chips", ChipRules),
    ("scoring", ScoringRules),
)


class SeasonRulesAssemblyError(Exception):
    """Base class for rules that cannot be assembled safely."""


class UnknownSeasonRuleField(SeasonRulesAssemblyError):
    """Raised when a retrieved value uses a field the model does not know."""

    def __init__(self, field: str) -> None:
        self.field = field
        super().__init__(f"Unknown season rule field {field!r}")


class ConflictingSeasonRuleValues(SeasonRulesAssemblyError):
    """Raised when an API value disagrees with the reviewed supplement."""

    def __init__(self, field: str, api_value: object, supplement_value: object) -> None:
        self.field = field
        self.api_value = api_value
        self.supplement_value = supplement_value
        super().__init__(
            f"The API value for {field} ({api_value!r}) conflicts with the "
            f"reviewed supplement ({supplement_value!r})"
        )


@dataclass(frozen=True)
class AssembledSeasonRules:
    """A validated rule set together with the source of every field."""

    rules: SeasonRuleSet
    provenance: tuple[RuleFieldProvenance, ...]


class SeasonRulesRefreshStatus(StrEnum):
    """The outcome of one rules refresh attempt."""

    PUBLISHED = "published"
    UNCHANGED = "unchanged"
    REJECTED = "rejected"


@dataclass(frozen=True)
class SeasonRulesRefreshResult:
    """The outcome of a refresh, including any rejected retrieval."""

    status: SeasonRulesRefreshStatus
    snapshot: SeasonRules | None = None
    failure: SeasonRulesValidationFailure | None = None


def _field_paths() -> Iterator[str]:
    for group_name, group_type in _RULE_GROUPS:
        for rule_field in fields(group_type):
            yield f"{group_name}.{rule_field.name}"


def _value_at(rules: SeasonRuleSet, path: str) -> object:
    group_name, field_name = path.split(".", 1)
    group_type = dict(_RULE_GROUPS)[group_name]
    if field_name not in {rule_field.name for rule_field in fields(group_type)}:
        raise UnknownSeasonRuleField(path)
    return getattr(getattr(rules, group_name), field_name)


def _same_value(left: object, right: object) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return isinstance(left, bool) and isinstance(right, bool) and left == right
    return type(left) is type(right) and left == right


def assemble_season_rules(
    supplement: SeasonRuleSet,
    api_values: Mapping[str, object],
) -> AssembledSeasonRules:
    """Merge reviewed rules with API values and record per-field provenance.

    The reviewed supplement is a complete rule set. Every API value must agree
    with it; a disagreement, an unknown field or a malformed value collection is
    rejected so that no unverified rule is ever published.
    """

    if not isinstance(supplement, SeasonRuleSet):
        raise TypeError("The supplement must be a SeasonRuleSet value")
    if not isinstance(api_values, Mapping):
        raise TypeError("The API values must be a mapping")

    known_paths = set(_field_paths())
    for path, api_value in api_values.items():
        if not isinstance(path, str) or not path.strip():
            raise UnknownSeasonRuleField(str(path))
        if path not in known_paths:
            raise UnknownSeasonRuleField(path)
        supplement_value = _value_at(supplement, path)
        if not _same_value(supplement_value, api_value):
            raise ConflictingSeasonRuleValues(path, api_value, supplement_value)

    provenance = tuple(
        RuleFieldProvenance(
            field=path,
            source=(
                RuleValueSource.OFFICIAL_FPL_API
                if path in api_values
                else RuleValueSource.VERIFIED_SUPPLEMENT
            ),
        )
        for path in _field_paths()
    )
    return AssembledSeasonRules(rules=supplement, provenance=provenance)


def refresh_season_rules(
    *,
    unit_of_work: SeasonRulesUnitOfWork,
    season_id: UUID,
    supplement: SeasonRuleSet,
    api_values: Mapping[str, object],
    source: SeasonRulesSource,
    effective_from: datetime | None = None,
    effective_until: datetime | None = None,
) -> SeasonRulesRefreshResult:
    """Validate a retrieval and publish a new version only when rules change.

    A rejected retrieval is recorded without touching the last valid snapshot.
    An unchanged retrieval creates no new version. The caller supplies the
    transaction boundary repository; this workflow commits its own changes.
    """

    try:
        latest = unit_of_work.season_rules.latest(season_id)
    except SeasonRulesNotFound:
        latest = None

    attempted_version = 1 if latest is None else latest.version + 1

    try:
        assembled = assemble_season_rules(supplement, api_values)
    except SeasonRulesAssemblyError as error:
        failure = SeasonRulesValidationFailure(
            season_id=season_id,
            source=source,
            reason=str(error),
            attempted_version=attempted_version,
        )
        unit_of_work.validation_failures.add(failure)
        unit_of_work.commit()
        return SeasonRulesRefreshResult(
            status=SeasonRulesRefreshStatus.REJECTED,
            failure=failure,
        )

    if latest is not None and latest.rules == assembled.rules:
        unit_of_work.commit()
        return SeasonRulesRefreshResult(
            status=SeasonRulesRefreshStatus.UNCHANGED,
            snapshot=latest,
        )

    snapshot = SeasonRules(
        season_id=season_id,
        version=attempted_version,
        rules=assembled.rules,
        source=source,
        effective_from=effective_from,
        effective_until=effective_until,
        change_summary=(
            () if latest is None else rule_change_summary(latest.rules, assembled.rules)
        ),
        provenance=assembled.provenance,
    )
    unit_of_work.season_rules.add(snapshot)
    unit_of_work.commit()
    return SeasonRulesRefreshResult(
        status=SeasonRulesRefreshStatus.PUBLISHED,
        snapshot=snapshot,
    )

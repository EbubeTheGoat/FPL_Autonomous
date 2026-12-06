"""Explicit freshness requirements for data used by team-management operations.

Freshness is about the age of the information itself, so it is measured from a
snapshot's ``data_cutoff`` rather than from when the system happened to fetch it.
A policy maps each required data category to its maximum age. The policy does
not define which categories an operation requires; that composition belongs to
the application layer.

Freshness thresholds are business rules and are supplied by the caller. This
module deliberately defines no default values.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from types import MappingProxyType

from fpl.domain.data_quality import DataQuality
from fpl.domain.errors import DomainError
from fpl.domain.provenance import DataSnapshot


class FreshnessError(DomainError):
    """Base class for freshness-rule violations."""


class InvalidFreshnessPolicy(FreshnessError):
    """Raised when a freshness policy is malformed or incomplete."""


class UnverifiableFreshness(FreshnessError):
    """Raised when the age of the data cannot be established safely."""


class UnsatisfiedFreshness(FreshnessError):
    """Raised when required data is stale or missing."""

    def __init__(
        self,
        message: str,
        assessments: tuple[FreshnessAssessment, ...],
    ) -> None:
        super().__init__(message)
        self.assessments = assessments


class DataCategory(StrEnum):
    """A category of data whose freshness an operation can require."""

    TEAM_STATE = "team-state"
    PLAYER_DATA = "player-data"
    PREDICTIONS = "predictions"
    SEASON_RULES = "season-rules"


def _as_utc(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise UnverifiableFreshness(f"{field_name} must be timezone-aware")
    return value.astimezone(UTC)


@dataclass(frozen=True)
class FreshnessAssessment:
    """The assessed freshness of one data category at a point in time."""

    category: DataCategory
    status: DataQuality
    observed_at: datetime | None
    age: timedelta | None
    maximum_age: timedelta

    @property
    def is_usable(self) -> bool:
        """Whether the data may be treated as confirmed current information."""
        return self.status is DataQuality.CONFIRMED


@dataclass(frozen=True)
class FreshnessPolicy:
    """A maximum age for each data category required by an operation."""

    maximum_ages: Mapping[DataCategory, timedelta]

    def __post_init__(self) -> None:
        if not isinstance(self.maximum_ages, Mapping):
            raise InvalidFreshnessPolicy(
                "A freshness policy must be a category-to-age mapping"
            )
        if not self.maximum_ages:
            raise InvalidFreshnessPolicy(
                "A freshness policy must require at least one category"
            )

        normalized: dict[DataCategory, timedelta] = {}
        for category, maximum_age in self.maximum_ages.items():
            if not isinstance(category, DataCategory):
                raise InvalidFreshnessPolicy(
                    "Freshness policy keys must be DataCategory values"
                )
            if not isinstance(maximum_age, timedelta):
                raise InvalidFreshnessPolicy(
                    "Freshness maximum ages must be timedelta values"
                )
            if maximum_age <= timedelta(0):
                raise InvalidFreshnessPolicy("Freshness maximum ages must be positive")
            normalized[category] = maximum_age

        object.__setattr__(
            self,
            "maximum_ages",
            MappingProxyType(normalized),
        )

    def maximum_age(self, category: DataCategory) -> timedelta:
        """Return the maximum age for ``category`` or reject the lookup."""
        try:
            return self.maximum_ages[category]
        except KeyError:
            raise InvalidFreshnessPolicy(
                f"The freshness policy does not define {category!r}"
            ) from None

    def assess(
        self,
        category: DataCategory,
        snapshot: DataSnapshot | None,
        *,
        now: datetime,
    ) -> FreshnessAssessment:
        """Assess one snapshot against the category's maximum age."""
        maximum_age = self.maximum_age(category)
        current_time = _as_utc(now, "Current time")

        if snapshot is None:
            return FreshnessAssessment(
                category=category,
                status=DataQuality.MISSING,
                observed_at=None,
                age=None,
                maximum_age=maximum_age,
            )
        if not isinstance(snapshot, DataSnapshot):
            raise TypeError("snapshot must be a DataSnapshot value or None")

        observed_at = _as_utc(snapshot.data_cutoff, "Data cutoff")
        if observed_at > current_time:
            raise UnverifiableFreshness(
                "The data cutoff is later than the current time"
            )

        age = current_time - observed_at
        if snapshot.quality is DataQuality.MISSING:
            status = DataQuality.MISSING
        elif snapshot.quality is DataQuality.STALE or age > maximum_age:
            status = DataQuality.STALE
        else:
            status = DataQuality.CONFIRMED

        return FreshnessAssessment(
            category=category,
            status=status,
            observed_at=observed_at,
            age=age,
            maximum_age=maximum_age,
        )

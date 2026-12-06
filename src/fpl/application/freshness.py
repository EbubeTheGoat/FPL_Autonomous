"""Operation-level freshness policies and the fail-closed freshness guard.

The thresholds are the approved safety-first values. They are intentionally
defined once here so optimisation, execution and historical analysis cannot
drift apart. Applications that need different thresholds must construct an
explicit :class:`FreshnessPolicy` rather than overriding these silently.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta

from fpl.domain.freshness import (
    DataCategory,
    FreshnessAssessment,
    FreshnessPolicy,
    UnsatisfiedFreshness,
)
from fpl.domain.provenance import DataSnapshot

EXECUTION_FRESHNESS_POLICY = FreshnessPolicy(
    maximum_ages={
        DataCategory.TEAM_STATE: timedelta(minutes=5),
        DataCategory.PLAYER_DATA: timedelta(minutes=5),
        DataCategory.PREDICTIONS: timedelta(minutes=30),
        DataCategory.SEASON_RULES: timedelta(hours=24),
    }
)

OPTIMISATION_FRESHNESS_POLICY = FreshnessPolicy(
    maximum_ages={
        DataCategory.TEAM_STATE: timedelta(minutes=15),
        DataCategory.PLAYER_DATA: timedelta(minutes=60),
        DataCategory.PREDICTIONS: timedelta(minutes=60),
        DataCategory.SEASON_RULES: timedelta(hours=24),
    }
)

HISTORICAL_ANALYSIS_FRESHNESS_POLICY = FreshnessPolicy(
    maximum_ages={
        DataCategory.TEAM_STATE: timedelta(hours=24),
        DataCategory.PLAYER_DATA: timedelta(hours=24),
        DataCategory.PREDICTIONS: timedelta(hours=24),
        DataCategory.SEASON_RULES: timedelta(hours=24),
    }
)


def require_fresh_data(
    policy: FreshnessPolicy,
    snapshots: Mapping[DataCategory, DataSnapshot | None],
    *,
    now: datetime,
) -> tuple[FreshnessAssessment, ...]:
    """Assess every category required by ``policy`` and stop if any is unusable.

    A missing mapping entry and an explicit ``None`` both count as missing data.
    Additional categories in ``snapshots`` that the policy does not require are
    ignored, so callers may pass a superset of the operation's data.
    """
    if not isinstance(policy, FreshnessPolicy):
        raise TypeError("policy must be a FreshnessPolicy value")
    if not isinstance(snapshots, Mapping):
        raise TypeError("snapshots must be a category-to-snapshot mapping")

    assessments = tuple(
        policy.assess(category, snapshots.get(category), now=now)
        for category in policy.maximum_ages
    )
    unusable = tuple(
        assessment for assessment in assessments if not assessment.is_usable
    )
    if unusable:
        details = ", ".join(
            f"{assessment.category.value}={assessment.status.value}"
            for assessment in unusable
        )
        raise UnsatisfiedFreshness(
            f"Required data is not fresh enough: {details}",
            unusable,
        )
    return assessments

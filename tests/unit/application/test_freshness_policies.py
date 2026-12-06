from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import uuid4

import pytest

from fpl.application.freshness import (
    EXECUTION_FRESHNESS_POLICY,
    HISTORICAL_ANALYSIS_FRESHNESS_POLICY,
    OPTIMISATION_FRESHNESS_POLICY,
    require_fresh_data,
)
from fpl.domain.data_quality import DataQuality
from fpl.domain.freshness import (
    DataCategory,
    FreshnessPolicy,
    UnsatisfiedFreshness,
    UnverifiableFreshness,
)
from fpl.domain.provenance import DataSnapshot

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def make_snapshot(
    cutoff: datetime,
    quality: DataQuality = DataQuality.CONFIRMED,
) -> DataSnapshot:
    return DataSnapshot(
        id=uuid4(),
        provider="official-fpl",
        retrieved_at=cutoff + timedelta(seconds=30),
        data_cutoff=cutoff,
        dataset_version="sha256:abc123",
        quality=quality,
    )


def make_all_fresh() -> dict[DataCategory, DataSnapshot | None]:
    return {
        DataCategory.TEAM_STATE: make_snapshot(NOW - timedelta(minutes=1)),
        DataCategory.PLAYER_DATA: make_snapshot(NOW - timedelta(minutes=1)),
        DataCategory.PREDICTIONS: make_snapshot(NOW - timedelta(minutes=1)),
        DataCategory.SEASON_RULES: make_snapshot(NOW - timedelta(hours=1)),
    }


def policy_ages(policy: FreshnessPolicy) -> dict[DataCategory, timedelta]:
    return {category: policy.maximum_age(category) for category in DataCategory}


def test_the_execution_policy_matches_the_approved_thresholds() -> None:
    assert policy_ages(EXECUTION_FRESHNESS_POLICY) == {
        DataCategory.TEAM_STATE: timedelta(minutes=5),
        DataCategory.PLAYER_DATA: timedelta(minutes=5),
        DataCategory.PREDICTIONS: timedelta(minutes=30),
        DataCategory.SEASON_RULES: timedelta(hours=24),
    }


def test_the_optimisation_policy_matches_the_approved_thresholds() -> None:
    assert policy_ages(OPTIMISATION_FRESHNESS_POLICY) == {
        DataCategory.TEAM_STATE: timedelta(minutes=15),
        DataCategory.PLAYER_DATA: timedelta(minutes=60),
        DataCategory.PREDICTIONS: timedelta(minutes=60),
        DataCategory.SEASON_RULES: timedelta(hours=24),
    }


def test_the_historical_analysis_policy_matches_the_approved_thresholds() -> None:
    assert policy_ages(HISTORICAL_ANALYSIS_FRESHNESS_POLICY) == {
        DataCategory.TEAM_STATE: timedelta(hours=24),
        DataCategory.PLAYER_DATA: timedelta(hours=24),
        DataCategory.PREDICTIONS: timedelta(hours=24),
        DataCategory.SEASON_RULES: timedelta(hours=24),
    }


def test_all_fresh_data_returns_an_assessment_for_every_required_category() -> None:
    assessments = require_fresh_data(
        OPTIMISATION_FRESHNESS_POLICY,
        make_all_fresh(),
        now=NOW,
    )

    assert tuple(assessment.category for assessment in assessments) == (
        DataCategory.TEAM_STATE,
        DataCategory.PLAYER_DATA,
        DataCategory.PREDICTIONS,
        DataCategory.SEASON_RULES,
    )
    assert all(assessment.status is DataQuality.CONFIRMED for assessment in assessments)


def test_one_stale_category_stops_the_operation() -> None:
    snapshots = make_all_fresh()
    snapshots[DataCategory.PREDICTIONS] = make_snapshot(NOW - timedelta(minutes=61))

    with pytest.raises(UnsatisfiedFreshness) as error:
        require_fresh_data(OPTIMISATION_FRESHNESS_POLICY, snapshots, now=NOW)

    assert tuple(assessment.category for assessment in error.value.assessments) == (
        DataCategory.PREDICTIONS,
    )
    assert error.value.assessments[0].status is DataQuality.STALE


def test_a_missing_category_stops_the_operation() -> None:
    snapshots = make_all_fresh()
    del snapshots[DataCategory.PLAYER_DATA]

    with pytest.raises(UnsatisfiedFreshness) as error:
        require_fresh_data(OPTIMISATION_FRESHNESS_POLICY, snapshots, now=NOW)

    assert error.value.assessments[0].category is DataCategory.PLAYER_DATA
    assert error.value.assessments[0].status is DataQuality.MISSING


def test_an_explicit_none_snapshot_stops_the_operation() -> None:
    snapshots: dict[DataCategory, DataSnapshot | None] = make_all_fresh()
    snapshots[DataCategory.SEASON_RULES] = None

    with pytest.raises(UnsatisfiedFreshness) as error:
        require_fresh_data(OPTIMISATION_FRESHNESS_POLICY, snapshots, now=NOW)

    assert error.value.assessments[0].category is DataCategory.SEASON_RULES
    assert error.value.assessments[0].status is DataQuality.MISSING


def test_a_snapshot_flagged_stale_stops_the_operation() -> None:
    snapshots = make_all_fresh()
    snapshots[DataCategory.TEAM_STATE] = make_snapshot(
        NOW - timedelta(minutes=1),
        quality=DataQuality.STALE,
    )

    with pytest.raises(UnsatisfiedFreshness):
        require_fresh_data(EXECUTION_FRESHNESS_POLICY, snapshots, now=NOW)


def test_execution_is_stricter_than_optimisation_for_team_state() -> None:
    snapshots = make_all_fresh()
    snapshots[DataCategory.TEAM_STATE] = make_snapshot(NOW - timedelta(minutes=10))

    require_fresh_data(OPTIMISATION_FRESHNESS_POLICY, snapshots, now=NOW)

    with pytest.raises(UnsatisfiedFreshness):
        require_fresh_data(EXECUTION_FRESHNESS_POLICY, snapshots, now=NOW)


def test_a_future_cutoff_cannot_be_verified() -> None:
    snapshots = make_all_fresh()
    snapshots[DataCategory.PLAYER_DATA] = make_snapshot(NOW + timedelta(seconds=1))

    with pytest.raises(UnverifiableFreshness):
        require_fresh_data(OPTIMISATION_FRESHNESS_POLICY, snapshots, now=NOW)


def test_unrequired_extra_categories_are_ignored() -> None:
    policy = FreshnessPolicy(
        maximum_ages={DataCategory.PLAYER_DATA: timedelta(minutes=60)}
    )
    snapshots: dict[DataCategory, DataSnapshot | None] = {
        DataCategory.PLAYER_DATA: make_snapshot(NOW - timedelta(minutes=1)),
        DataCategory.PREDICTIONS: make_snapshot(NOW - timedelta(days=2)),
    }

    assessments = require_fresh_data(policy, snapshots, now=NOW)

    assert tuple(assessment.category for assessment in assessments) == (
        DataCategory.PLAYER_DATA,
    )


def test_the_input_mapping_is_not_modified() -> None:
    snapshots = make_all_fresh()
    original = dict(snapshots)

    require_fresh_data(OPTIMISATION_FRESHNESS_POLICY, snapshots, now=NOW)

    assert snapshots == original


def test_a_non_policy_value_is_rejected() -> None:
    with pytest.raises(TypeError):
        require_fresh_data(
            cast(Any, "policy"),
            make_all_fresh(),
            now=NOW,
        )


@pytest.mark.parametrize(
    "age",
    [
        timedelta(hours=23, minutes=59),
        timedelta(hours=24),
    ],
)
def test_the_historical_policy_accepts_data_at_or_under_24_hours(
    age: timedelta,
) -> None:
    snapshots: dict[DataCategory, DataSnapshot | None] = {
        category: make_snapshot(NOW - age) for category in DataCategory
    }

    assessments = require_fresh_data(
        HISTORICAL_ANALYSIS_FRESHNESS_POLICY,
        snapshots,
        now=NOW,
    )

    assert all(assessment.status is DataQuality.CONFIRMED for assessment in assessments)


def test_the_historical_policy_rejects_data_over_24_hours() -> None:
    snapshots: dict[DataCategory, DataSnapshot | None] = {
        category: make_snapshot(NOW - timedelta(hours=24, seconds=1))
        for category in DataCategory
    }

    with pytest.raises(UnsatisfiedFreshness):
        require_fresh_data(
            HISTORICAL_ANALYSIS_FRESHNESS_POLICY,
            snapshots,
            now=NOW,
        )

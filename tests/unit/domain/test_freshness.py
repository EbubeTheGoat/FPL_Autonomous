from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta, timezone
from typing import Any, cast
from uuid import uuid4

import pytest

from fpl.domain.data_quality import DataQuality
from fpl.domain.freshness import (
    DataCategory,
    FreshnessPolicy,
    InvalidFreshnessPolicy,
    UnverifiableFreshness,
)
from fpl.domain.provenance import DataSnapshot

NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)
MAX_AGE = timedelta(minutes=30)


def make_snapshot(
    *,
    cutoff: datetime = NOW,
    quality: DataQuality = DataQuality.CONFIRMED,
) -> DataSnapshot:
    return DataSnapshot(
        id=uuid4(),
        provider="official-fpl",
        retrieved_at=cutoff + timedelta(minutes=1),
        data_cutoff=cutoff,
        dataset_version="sha256:abc123",
        quality=quality,
    )


def make_policy(
    maximum_ages: Mapping[DataCategory, timedelta] | None = None,
) -> FreshnessPolicy:
    return FreshnessPolicy(
        maximum_ages=maximum_ages
        if maximum_ages is not None
        else {DataCategory.PLAYER_DATA: MAX_AGE}
    )


def test_the_supported_data_categories_are_stable() -> None:
    assert DataCategory.TEAM_STATE.value == "team-state"
    assert DataCategory.PLAYER_DATA.value == "player-data"
    assert DataCategory.PREDICTIONS.value == "predictions"
    assert DataCategory.SEASON_RULES.value == "season-rules"
    assert len(set(DataCategory)) == 4


def test_a_policy_exposes_the_maximum_age_for_a_category() -> None:
    policy = make_policy()

    assert policy.maximum_age(DataCategory.PLAYER_DATA) == MAX_AGE


def test_a_policy_rejects_an_empty_mapping() -> None:
    with pytest.raises(InvalidFreshnessPolicy):
        make_policy({})


def test_a_policy_rejects_an_unknown_category_key() -> None:
    with pytest.raises(InvalidFreshnessPolicy):
        make_policy(cast(Any, {"player-data": MAX_AGE}))


def test_a_policy_rejects_a_non_duration_age() -> None:
    with pytest.raises(InvalidFreshnessPolicy):
        make_policy(cast(Any, {DataCategory.PLAYER_DATA: 30}))


@pytest.mark.parametrize("age", [timedelta(0), timedelta(seconds=-1)])
def test_a_policy_rejects_non_positive_maximum_ages(age: timedelta) -> None:
    with pytest.raises(InvalidFreshnessPolicy):
        make_policy({DataCategory.PLAYER_DATA: age})


def test_a_policy_rejects_an_unknown_category_lookup() -> None:
    policy = make_policy()

    with pytest.raises(InvalidFreshnessPolicy):
        policy.maximum_age(DataCategory.SEASON_RULES)


def test_a_policy_copies_its_mapping() -> None:
    maximum_ages = {DataCategory.PLAYER_DATA: MAX_AGE}
    policy = make_policy(maximum_ages)

    maximum_ages[DataCategory.TEAM_STATE] = timedelta(minutes=5)

    assert policy.maximum_age(DataCategory.PLAYER_DATA) == MAX_AGE
    with pytest.raises(InvalidFreshnessPolicy):
        policy.maximum_age(DataCategory.TEAM_STATE)


def test_a_policy_is_immutable() -> None:
    policy = make_policy()

    with pytest.raises(AttributeError):
        policy.maximum_ages = {}  # type: ignore[misc]


def test_a_snapshot_within_the_maximum_age_is_confirmed() -> None:
    policy = make_policy()
    snapshot = make_snapshot(cutoff=NOW - timedelta(minutes=29))

    assessment = policy.assess(
        DataCategory.PLAYER_DATA,
        snapshot,
        now=NOW,
    )

    assert assessment.status is DataQuality.CONFIRMED
    assert assessment.category is DataCategory.PLAYER_DATA
    assert assessment.observed_at == NOW - timedelta(minutes=29)
    assert assessment.age == timedelta(minutes=29)
    assert assessment.maximum_age == MAX_AGE
    assert assessment.is_usable is True


def test_a_snapshot_exactly_at_the_maximum_age_is_confirmed() -> None:
    policy = make_policy()
    snapshot = make_snapshot(cutoff=NOW - MAX_AGE)

    assessment = policy.assess(
        DataCategory.PLAYER_DATA,
        snapshot,
        now=NOW,
    )

    assert assessment.status is DataQuality.CONFIRMED
    assert assessment.age == MAX_AGE


def test_a_snapshot_older_than_the_maximum_age_is_stale() -> None:
    policy = make_policy()
    snapshot = make_snapshot(cutoff=NOW - MAX_AGE - timedelta(seconds=1))

    assessment = policy.assess(
        DataCategory.PLAYER_DATA,
        snapshot,
        now=NOW,
    )

    assert assessment.status is DataQuality.STALE
    assert assessment.age == MAX_AGE + timedelta(seconds=1)
    assert assessment.is_usable is False


def test_a_missing_snapshot_is_reported_as_missing() -> None:
    policy = make_policy()

    assessment = policy.assess(DataCategory.PLAYER_DATA, None, now=NOW)

    assert assessment.status is DataQuality.MISSING
    assert assessment.category is DataCategory.PLAYER_DATA
    assert assessment.observed_at is None
    assert assessment.age is None
    assert assessment.maximum_age == MAX_AGE
    assert assessment.is_usable is False


def test_a_snapshot_flagged_missing_stays_missing() -> None:
    policy = make_policy()
    snapshot = make_snapshot(
        cutoff=NOW - timedelta(minutes=1),
        quality=DataQuality.MISSING,
    )

    assessment = policy.assess(
        DataCategory.PLAYER_DATA,
        snapshot,
        now=NOW,
    )

    assert assessment.status is DataQuality.MISSING
    assert assessment.age == timedelta(minutes=1)
    assert assessment.is_usable is False


def test_a_snapshot_flagged_stale_stays_stale_even_when_recent() -> None:
    policy = make_policy()
    snapshot = make_snapshot(
        cutoff=NOW - timedelta(minutes=1),
        quality=DataQuality.STALE,
    )

    assessment = policy.assess(
        DataCategory.PLAYER_DATA,
        snapshot,
        now=NOW,
    )

    assert assessment.status is DataQuality.STALE
    assert assessment.is_usable is False


def test_a_future_data_cutoff_cannot_be_assessed() -> None:
    policy = make_policy()
    snapshot = make_snapshot(cutoff=NOW + timedelta(seconds=1))

    with pytest.raises(UnverifiableFreshness):
        policy.assess(DataCategory.PLAYER_DATA, snapshot, now=NOW)


def test_a_naive_current_time_cannot_be_assessed() -> None:
    policy = make_policy()
    snapshot = make_snapshot()

    with pytest.raises(UnverifiableFreshness):
        policy.assess(
            DataCategory.PLAYER_DATA,
            snapshot,
            now=datetime(2026, 12, 5, 12, 0),  # noqa: DTZ001
        )


def test_a_non_utc_current_time_is_normalised() -> None:
    policy = make_policy()
    snapshot = make_snapshot(cutoff=NOW - timedelta(minutes=10))
    local_offset = timezone(timedelta(hours=2))

    assessment = policy.assess(
        DataCategory.PLAYER_DATA,
        snapshot,
        now=NOW.astimezone(local_offset),
    )

    assert assessment.age == timedelta(minutes=10)
    assert assessment.status is DataQuality.CONFIRMED


def test_a_non_snapshot_value_is_rejected() -> None:
    policy = make_policy()

    with pytest.raises(TypeError):
        policy.assess(
            DataCategory.PLAYER_DATA,
            cast(Any, "snapshot"),
            now=NOW,
        )

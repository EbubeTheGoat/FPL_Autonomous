from __future__ import annotations

from collections.abc import Iterator, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from fpl.application.predictions import (
    IncompletePredictionCoverage,
    InvalidPredictionGenerationInput,
    MissingPredictionSnapshot,
    create_prediction_run,
)
from fpl.domain.data_quality import DataQuality
from fpl.domain.freshness import (
    DataCategory,
    FreshnessPolicy,
    UnsatisfiedFreshness,
    UnverifiableFreshness,
)
from fpl.domain.predictions import (
    IncompletePredictionRun,
    InvalidPrediction,
    ModelVersion,
    PlayerPrediction,
    PredictionRun,
)
from fpl.domain.provenance import DataSnapshot

NOW = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)

POLICY = FreshnessPolicy(
    maximum_ages={
        DataCategory.PLAYER_DATA: timedelta(minutes=60),
        DataCategory.SEASON_RULES: timedelta(hours=24),
    }
)


def make_snapshot(
    *,
    cutoff: datetime | None = None,
    quality: DataQuality = DataQuality.CONFIRMED,
    provider: str = "official-fpl",
) -> DataSnapshot:
    effective_cutoff = cutoff or NOW - timedelta(minutes=5)
    return DataSnapshot(
        id=uuid4(),
        provider=provider,
        retrieved_at=effective_cutoff + timedelta(seconds=30),
        data_cutoff=effective_cutoff,
        dataset_version="sha256:abc123",
        quality=quality,
    )


def make_predictions(
    gameweek_id: UUID,
    player_season_ids: tuple[UUID, ...],
) -> tuple[PlayerPrediction, ...]:
    return tuple(
        PlayerPrediction(
            player_season_id=player_season_id,
            gameweek_id=gameweek_id,
            predicted_points=4.5,
        )
        for player_season_id in player_season_ids
    )


def create_run(
    *,
    gameweek_id: UUID | None = None,
    eligible: tuple[UUID, ...] | None = None,
    predictions: tuple[PlayerPrediction, ...] | None = None,
    snapshot: DataSnapshot | None = None,
    supporting_snapshots: Mapping[DataCategory, DataSnapshot | None] | None = None,
    policy: FreshnessPolicy = POLICY,
    data_cutoff: datetime | None = None,
    now: datetime = NOW,
) -> PredictionRun:
    target_gameweek_id = gameweek_id or uuid4()
    eligible_player_season_ids = (uuid4(),) if eligible is None else eligible
    effective_snapshot = snapshot or make_snapshot()
    effective_supporting = (
        {DataCategory.SEASON_RULES: make_snapshot(cutoff=NOW - timedelta(hours=1))}
        if supporting_snapshots is None
        else supporting_snapshots
    )

    return create_prediction_run(
        run_id=uuid4(),
        target_gameweek_id=target_gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        predictions=(
            make_predictions(target_gameweek_id, eligible_player_season_ids)
            if predictions is None
            else predictions
        ),
        eligible_player_season_ids=eligible_player_season_ids,
        data_snapshot=effective_snapshot,
        supporting_snapshots=effective_supporting,
        freshness_policy=policy,
        data_cutoff=(
            effective_snapshot.data_cutoff if data_cutoff is None else data_cutoff
        ),
        prediction_timestamp=NOW,
        now=now,
    )


def test_a_complete_fresh_input_produces_a_run() -> None:
    gameweek_id = uuid4()
    eligible = (uuid4(), uuid4())
    snapshot = make_snapshot()

    run = create_run(
        gameweek_id=gameweek_id,
        eligible=eligible,
        snapshot=snapshot,
    )

    assert isinstance(run, PredictionRun)
    assert run.target_gameweek_id == gameweek_id
    assert run.data_snapshot is snapshot
    assert tuple(prediction.player_season_id for prediction in run.predictions) == (
        eligible
    )


def test_the_data_snapshot_is_required() -> None:
    gameweek_id = uuid4()
    eligible = (uuid4(),)

    with pytest.raises(MissingPredictionSnapshot):
        create_prediction_run(
            run_id=uuid4(),
            target_gameweek_id=gameweek_id,
            model_version=ModelVersion("xgboost-v1"),
            predictions=make_predictions(gameweek_id, eligible),
            eligible_player_season_ids=eligible,
            data_snapshot=None,
            supporting_snapshots={},
            freshness_policy=POLICY,
            data_cutoff=NOW,
            prediction_timestamp=NOW,
            now=NOW,
        )


def test_stale_player_data_is_rejected() -> None:
    snapshot = make_snapshot(cutoff=NOW - timedelta(minutes=61))

    with pytest.raises(UnsatisfiedFreshness) as error:
        create_run(snapshot=snapshot)

    assert tuple(assessment.category for assessment in error.value.assessments) == (
        DataCategory.PLAYER_DATA,
    )
    assert error.value.assessments[0].status is DataQuality.STALE


def test_a_missing_season_rules_snapshot_is_rejected() -> None:
    with pytest.raises(UnsatisfiedFreshness) as error:
        create_run(supporting_snapshots={})

    assert error.value.assessments[0].category is DataCategory.SEASON_RULES
    assert error.value.assessments[0].status is DataQuality.MISSING


def test_stale_season_rules_are_rejected() -> None:
    supporting = {
        DataCategory.SEASON_RULES: make_snapshot(cutoff=NOW - timedelta(hours=25))
    }

    with pytest.raises(UnsatisfiedFreshness) as error:
        create_run(supporting_snapshots=supporting)

    assert error.value.assessments[0].category is DataCategory.SEASON_RULES
    assert error.value.assessments[0].status is DataQuality.STALE


def test_freshness_is_checked_before_any_run_is_built() -> None:
    gameweek_id = uuid4()
    eligible = (uuid4(), uuid4())
    predictions = make_predictions(gameweek_id, eligible[:1])

    with pytest.raises(UnsatisfiedFreshness):
        create_run(
            gameweek_id=gameweek_id,
            eligible=eligible,
            predictions=predictions,
            snapshot=make_snapshot(cutoff=NOW - timedelta(minutes=61)),
        )


def test_predictions_must_cover_every_eligible_player() -> None:
    gameweek_id = uuid4()
    first, second = uuid4(), uuid4()

    with pytest.raises(IncompletePredictionCoverage) as error:
        create_run(
            gameweek_id=gameweek_id,
            eligible=(first, second),
            predictions=make_predictions(gameweek_id, (first,)),
        )

    assert error.value.missing == (second,)
    assert error.value.unexpected == ()


def test_predictions_for_ineligible_players_are_rejected() -> None:
    gameweek_id = uuid4()
    eligible = uuid4()
    extra = uuid4()

    with pytest.raises(IncompletePredictionCoverage) as error:
        create_run(
            gameweek_id=gameweek_id,
            eligible=(eligible,),
            predictions=make_predictions(gameweek_id, (eligible, extra)),
        )

    assert error.value.missing == ()
    assert error.value.unexpected == (extra,)


def test_missing_and_unexpected_players_are_both_reported() -> None:
    gameweek_id = uuid4()
    predicted = uuid4()
    eligible = uuid4()
    extra = uuid4()

    with pytest.raises(IncompletePredictionCoverage) as error:
        create_run(
            gameweek_id=gameweek_id,
            eligible=(predicted, eligible),
            predictions=make_predictions(gameweek_id, (predicted, extra)),
        )

    assert error.value.missing == (eligible,)
    assert error.value.unexpected == (extra,)


def test_duplicate_eligible_ids_require_only_one_prediction() -> None:
    gameweek_id = uuid4()
    player_season_id = uuid4()

    run = create_run(
        gameweek_id=gameweek_id,
        eligible=(player_season_id, player_season_id),
        predictions=make_predictions(gameweek_id, (player_season_id,)),
    )

    assert len(run.predictions) == 1


def test_empty_eligible_players_produce_an_incomplete_run() -> None:
    with pytest.raises(IncompletePredictionRun):
        create_run(eligible=(), predictions=())


def test_the_run_cutoff_must_match_the_snapshot() -> None:
    with pytest.raises(InvalidPrediction):
        create_run(data_cutoff=NOW - timedelta(days=1))


def test_a_prediction_for_another_gameweek_is_rejected() -> None:
    gameweek_id = uuid4()
    eligible = (uuid4(),)

    with pytest.raises(InvalidPrediction):
        create_run(
            gameweek_id=gameweek_id,
            eligible=eligible,
            predictions=make_predictions(uuid4(), eligible),
        )


def test_a_future_snapshot_is_unverifiable() -> None:
    with pytest.raises(UnverifiableFreshness):
        create_run(snapshot=make_snapshot(cutoff=NOW + timedelta(seconds=1)))


def test_the_player_data_snapshot_cannot_be_supplied_twice() -> None:
    supporting = {
        DataCategory.SEASON_RULES: make_snapshot(),
        DataCategory.PLAYER_DATA: make_snapshot(),
    }

    with pytest.raises(InvalidPredictionGenerationInput):
        create_run(supporting_snapshots=supporting)


def test_supporting_snapshots_are_not_modified() -> None:
    supporting = {
        DataCategory.SEASON_RULES: make_snapshot(cutoff=NOW - timedelta(hours=1))
    }
    original = dict(supporting)

    create_run(supporting_snapshots=supporting)

    assert supporting == original


def test_an_extra_snapshot_category_is_ignored() -> None:
    supporting = {
        DataCategory.SEASON_RULES: make_snapshot(cutoff=NOW - timedelta(hours=1)),
        DataCategory.TEAM_STATE: make_snapshot(cutoff=NOW - timedelta(days=2)),
    }

    run = create_run(supporting_snapshots=supporting)

    assert isinstance(run, PredictionRun)


def test_a_stale_extra_category_does_not_block_predictions() -> None:
    supporting = {
        DataCategory.SEASON_RULES: make_snapshot(cutoff=NOW - timedelta(hours=1))
    }
    policy = FreshnessPolicy(
        maximum_ages={DataCategory.PLAYER_DATA: timedelta(minutes=60)}
    )

    run = create_run(supporting_snapshots=supporting, policy=policy)

    assert isinstance(run, PredictionRun)


def test_a_non_mapping_supporting_snapshots_value_is_rejected() -> None:
    with pytest.raises(InvalidPredictionGenerationInput):
        create_run(supporting_snapshots=cast(Any, ()))


def test_an_unknown_supporting_snapshot_category_is_rejected() -> None:
    with pytest.raises(InvalidPredictionGenerationInput):
        create_run(
            supporting_snapshots=cast(Any, {"season-rules": make_snapshot()}),
        )


def test_a_non_snapshot_supporting_value_is_rejected() -> None:
    with pytest.raises(InvalidPredictionGenerationInput):
        create_run(
            supporting_snapshots=cast(Any, {DataCategory.SEASON_RULES: "snapshot"}),
        )


def test_a_non_prediction_value_is_rejected() -> None:
    gameweek_id = uuid4()

    with pytest.raises(InvalidPredictionGenerationInput):
        create_run(
            gameweek_id=gameweek_id,
            predictions=cast(Any, ("prediction",)),
        )


def test_a_non_uuid_eligible_identifier_is_rejected() -> None:
    gameweek_id = uuid4()

    with pytest.raises(InvalidPredictionGenerationInput):
        create_run(
            gameweek_id=gameweek_id,
            eligible=cast(Any, ("player-season",)),
            predictions=(),
        )


def test_predictions_may_be_supplied_as_an_iterator() -> None:
    gameweek_id = uuid4()
    eligible = (uuid4(),)

    predictions: Iterator[PlayerPrediction] = iter(
        make_predictions(gameweek_id, eligible)
    )

    run = create_prediction_run(
        run_id=uuid4(),
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        predictions=predictions,
        eligible_player_season_ids=eligible,
        data_snapshot=make_snapshot(),
        supporting_snapshots={
            DataCategory.SEASON_RULES: make_snapshot(cutoff=NOW - timedelta(hours=1))
        },
        freshness_policy=POLICY,
        data_cutoff=NOW - timedelta(minutes=5),
        prediction_timestamp=NOW,
        now=NOW,
    )

    assert len(run.predictions) == 1


def test_the_policy_must_be_a_freshness_policy() -> None:
    with pytest.raises(TypeError):
        create_run(policy=cast(Any, "policy"))

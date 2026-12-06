from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import pytest

from fpl.domain.predictions import (
    IncompletePredictionRun,
    InvalidModelVersion,
    InvalidPrediction,
    ModelVersion,
    PlayerPrediction,
    PredictionRun,
)

DATA_CUTOFF = datetime(2026, 8, 15, 10, 0, tzinfo=UTC)
PREDICTION_TIMESTAMP = datetime(2026, 8, 15, 10, 5, tzinfo=UTC)


def _set_attribute(instance: object, name: str, value: object) -> None:
    setattr(instance, name, value)


def _prediction(
    gameweek_id: UUID,
    *,
    points: float = 5.0,
    player_season_id: UUID | None = None,
) -> PlayerPrediction:
    return PlayerPrediction(
        player_season_id=player_season_id or uuid4(),
        gameweek_id=gameweek_id,
        predicted_points=points,
    )


def _run(
    *,
    predictions: tuple[PlayerPrediction, ...] | None = None,
    target_gameweek_id: UUID | None = None,
) -> PredictionRun:
    gameweek_id = target_gameweek_id or uuid4()
    if predictions is None:
        predictions = (_prediction(gameweek_id),)
    return PredictionRun(
        id=uuid4(),
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        data_cutoff=DATA_CUTOFF,
        prediction_timestamp=PREDICTION_TIMESTAMP,
        predictions=predictions,
    )


def test_prediction_run_preserves_identity_and_provenance() -> None:
    gameweek_id = uuid4()
    model_version = ModelVersion("xgboost-v1")
    run_id = uuid4()

    run = PredictionRun(
        id=run_id,
        target_gameweek_id=gameweek_id,
        model_version=model_version,
        data_cutoff=DATA_CUTOFF,
        prediction_timestamp=PREDICTION_TIMESTAMP,
        predictions=(_prediction(gameweek_id),),
    )

    assert run.id == run_id
    assert run.target_gameweek_id == gameweek_id
    assert run.model_version == model_version
    assert run.data_cutoff == DATA_CUTOFF
    assert run.prediction_timestamp == PREDICTION_TIMESTAMP


def test_run_accepts_multiple_predictions_for_the_target_gameweek() -> None:
    gameweek_id = uuid4()
    first = _prediction(gameweek_id)
    second = _prediction(gameweek_id)

    run = _run(
        predictions=(first, second),
        target_gameweek_id=gameweek_id,
    )

    assert run.predictions == (first, second)


def test_completed_run_must_contain_predictions() -> None:
    with pytest.raises(IncompletePredictionRun):
        _run(predictions=())


def test_prediction_must_target_the_run_gameweek() -> None:
    run_gameweek = uuid4()
    other_gameweek = uuid4()

    with pytest.raises(InvalidPrediction):
        _run(
            predictions=(_prediction(other_gameweek),),
            target_gameweek_id=run_gameweek,
        )


def test_duplicate_player_season_predictions_are_rejected() -> None:
    gameweek_id = uuid4()
    player_season_id = uuid4()

    with pytest.raises(InvalidPrediction):
        _run(
            predictions=(
                _prediction(gameweek_id, player_season_id=player_season_id),
                _prediction(gameweek_id, player_season_id=player_season_id),
            ),
            target_gameweek_id=gameweek_id,
        )


@pytest.mark.parametrize("points", [float("nan"), float("inf"), float("-inf")])
def test_predicted_points_must_be_finite(points: float) -> None:
    with pytest.raises(InvalidPrediction):
        _prediction(uuid4(), points=points)


def test_negative_predicted_points_are_allowed() -> None:
    prediction = _prediction(uuid4(), points=-3.0)

    assert prediction.predicted_points == -3.0


@pytest.mark.parametrize("identifier", ["", "   "])
def test_model_version_must_be_identified(identifier: str) -> None:
    with pytest.raises(InvalidModelVersion):
        ModelVersion(identifier)


def test_prediction_run_is_immutable() -> None:
    run = _run()
    original_predictions = run.predictions

    with pytest.raises(AttributeError):
        _set_attribute(run, "id", uuid4())
    with pytest.raises(AttributeError):
        _set_attribute(run, "model_version", ModelVersion("other"))
    with pytest.raises(AttributeError):
        _set_attribute(run, "predictions", ())

    assert run.predictions == original_predictions
    assert isinstance(run.predictions, tuple)


def test_predictions_are_defensively_stored_as_a_tuple() -> None:
    gameweek_id = uuid4()
    supplied = [_prediction(gameweek_id)]

    run = _run(
        predictions=cast(Any, supplied),
        target_gameweek_id=gameweek_id,
    )
    supplied.clear()

    assert isinstance(run.predictions, tuple)
    assert len(run.predictions) == 1

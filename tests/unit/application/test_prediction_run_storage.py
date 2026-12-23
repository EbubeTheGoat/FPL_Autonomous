from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from fpl.application.prediction_runs import store_prediction_run
from fpl.domain.data_quality import DataQuality
from fpl.domain.predictions import (
    ModelVersion,
    PlayerPrediction,
    PredictionRun,
    PredictionRunNotFound,
)
from fpl.domain.provenance import DataSnapshot
from fpl.infrastructure.persistence.memory import (
    InMemoryDatabase,
    InMemoryPredictionRunUnitOfWork,
)


def make_snapshot(*, cutoff: datetime | None = None) -> DataSnapshot:
    effective = cutoff or datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    return DataSnapshot(
        id=uuid4(),
        provider="official-fpl",
        retrieved_at=effective + timedelta(seconds=30),
        data_cutoff=effective,
        dataset_version="sha256:abc123",
        quality=DataQuality.CONFIRMED,
    )


def make_run(
    *,
    run_id: UUID | None = None,
    target_gameweek_id: UUID | None = None,
    snapshot: DataSnapshot | None = None,
    predictions: tuple[PlayerPrediction, ...] | None = None,
) -> PredictionRun:
    gameweek_id = target_gameweek_id or uuid4()
    effective_snapshot = snapshot or make_snapshot()
    effective_predictions = predictions or (
        PlayerPrediction(
            player_season_id=uuid4(),
            gameweek_id=gameweek_id,
            predicted_points=4.5,
        ),
    )
    return PredictionRun(
        id=run_id or uuid4(),
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        data_cutoff=effective_snapshot.data_cutoff,
        prediction_timestamp=effective_snapshot.data_cutoff + timedelta(minutes=1),
        predictions=effective_predictions,
        data_snapshot=effective_snapshot,
    )


def test_store_prediction_run_commits_the_run() -> None:
    database = InMemoryDatabase()
    run = make_run()

    stored = store_prediction_run(run, InMemoryPredictionRunUnitOfWork(database))

    assert stored == run
    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        assert unit_of_work.prediction_runs.get(run.id) == run


def test_store_prediction_run_rolls_back_on_commit_failure() -> None:
    database = InMemoryDatabase()
    run = make_run()

    class BrokenUnitOfWork(InMemoryPredictionRunUnitOfWork):
        def commit(self) -> None:
            raise RuntimeError("boom")

    with pytest.raises(RuntimeError, match="boom"):
        store_prediction_run(run, BrokenUnitOfWork(database))

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(run.id)

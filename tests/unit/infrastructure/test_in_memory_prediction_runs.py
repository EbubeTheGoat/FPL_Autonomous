from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from fpl.domain.data_quality import DataQuality
from fpl.domain.predictions import (
    ModelVersion,
    PlayerPrediction,
    PredictionRun,
    PredictionRunNotFound,
    PredictionRunVersionConflict,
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
    model_version: str = "xgboost-v1",
    prediction_timestamp: datetime | None = None,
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
        model_version=ModelVersion(model_version),
        data_cutoff=effective_snapshot.data_cutoff,
        prediction_timestamp=(
            prediction_timestamp
            or effective_snapshot.data_cutoff + timedelta(minutes=1)
        ),
        predictions=effective_predictions,
        data_snapshot=effective_snapshot,
    )


def test_add_and_get_a_run() -> None:
    database = InMemoryDatabase()
    run = make_run()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.commit()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        assert unit_of_work.prediction_runs.get(run.id) == run


def test_an_existing_run_cannot_be_overwritten() -> None:
    database = InMemoryDatabase()
    run = make_run()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.commit()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunVersionConflict):
            unit_of_work.prediction_runs.add(run)

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        assert unit_of_work.prediction_runs.get(run.id) == run


def test_get_unknown_run_raises() -> None:
    database = InMemoryDatabase()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(uuid4())


def test_latest_for_gameweek_returns_newest_prediction_timestamp() -> None:
    database = InMemoryDatabase()
    gameweek_id = uuid4()
    older = make_run(
        target_gameweek_id=gameweek_id,
        prediction_timestamp=datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
    )
    newer = make_run(
        target_gameweek_id=gameweek_id,
        prediction_timestamp=datetime(2026, 12, 6, 13, 0, tzinfo=UTC),
    )

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(older)
        unit_of_work.prediction_runs.add(newer)
        unit_of_work.commit()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        assert unit_of_work.prediction_runs.latest_for_gameweek(gameweek_id) == newer


def test_list_for_gameweek_is_ordered_by_prediction_timestamp() -> None:
    database = InMemoryDatabase()
    gameweek_id = uuid4()
    first = make_run(
        target_gameweek_id=gameweek_id,
        prediction_timestamp=datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
    )
    second = make_run(
        target_gameweek_id=gameweek_id,
        prediction_timestamp=datetime(2026, 12, 6, 13, 0, tzinfo=UTC),
    )
    other_gameweek = make_run(target_gameweek_id=uuid4())

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(second)
        unit_of_work.prediction_runs.add(other_gameweek)
        unit_of_work.prediction_runs.add(first)
        unit_of_work.commit()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        assert unit_of_work.prediction_runs.list_for_gameweek(gameweek_id) == (
            first,
            second,
        )


def test_uncommitted_changes_are_not_visible() -> None:
    database = InMemoryDatabase()
    run = make_run()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(run.id)


def test_an_exception_rolls_back_the_transaction() -> None:
    database = InMemoryDatabase()
    run = make_run()

    with pytest.raises(RuntimeError):
        with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
            unit_of_work.prediction_runs.add(run)
            raise RuntimeError("workflow failed")

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(run.id)


def test_an_explicit_rollback_discards_changes() -> None:
    database = InMemoryDatabase()
    run = make_run()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.rollback()

    with InMemoryPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(run.id)


def test_commit_outside_transaction_raises() -> None:
    database = InMemoryDatabase()
    unit_of_work = InMemoryPredictionRunUnitOfWork(database)

    with pytest.raises(RuntimeError):
        unit_of_work.commit()


def test_double_entry_raises() -> None:
    database = InMemoryDatabase()
    unit_of_work = InMemoryPredictionRunUnitOfWork(database)

    with unit_of_work:
        with pytest.raises(RuntimeError):
            unit_of_work.__enter__()

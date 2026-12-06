from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool

from fpl.domain.data_quality import DataQuality
from fpl.domain.predictions import (
    ModelVersion,
    PlayerPrediction,
    PredictionRun,
    PredictionRunNotFound,
    PredictionRunVersionConflict,
)
from fpl.domain.provenance import DataSnapshot
from fpl.infrastructure.database import SqlAlchemyDatabase
from fpl.infrastructure.database.prediction_run_unit_of_work import (
    SqlAlchemyPredictionRunUnitOfWork,
)


def make_engine() -> Engine:
    return create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )


def make_database() -> SqlAlchemyDatabase:
    database = SqlAlchemyDatabase(make_engine())
    database.create_schema()
    return database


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
        PlayerPrediction(
            player_season_id=uuid4(),
            gameweek_id=gameweek_id,
            predicted_points=2.0,
        ),
    )
    return PredictionRun(
        id=run_id or uuid4(),
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        data_cutoff=effective_snapshot.data_cutoff,
        prediction_timestamp=(
            prediction_timestamp
            or effective_snapshot.data_cutoff + timedelta(minutes=1)
        ),
        predictions=effective_predictions,
        data_snapshot=effective_snapshot,
    )


def test_a_committed_run_round_trips_from_a_new_unit_of_work() -> None:
    database = make_database()
    run = make_run()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.commit()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.prediction_runs.get(run.id)

    assert loaded == run
    assert loaded.data_snapshot == run.data_snapshot
    assert loaded.predictions == run.predictions


def test_a_run_without_snapshot_round_trips() -> None:
    database = make_database()
    gameweek_id = uuid4()
    run = PredictionRun(
        id=uuid4(),
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        data_cutoff=datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
        prediction_timestamp=datetime(2026, 12, 6, 12, 5, tzinfo=UTC),
        predictions=(
            PlayerPrediction(
                player_season_id=uuid4(),
                gameweek_id=gameweek_id,
                predicted_points=1.0,
            ),
        ),
        data_snapshot=None,
    )

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.commit()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.prediction_runs.get(run.id)

    assert loaded == run
    assert loaded.data_snapshot is None


def test_duplicate_run_id_is_rejected() -> None:
    database = make_database()
    run = make_run()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.commit()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunVersionConflict):
            unit_of_work.prediction_runs.add(run)


def test_list_for_gameweek_orders_by_prediction_timestamp() -> None:
    database = make_database()
    gameweek_id = uuid4()
    first = make_run(
        target_gameweek_id=gameweek_id,
        prediction_timestamp=datetime(2026, 12, 6, 12, 0, tzinfo=UTC),
    )
    second = make_run(
        target_gameweek_id=gameweek_id,
        prediction_timestamp=datetime(2026, 12, 6, 13, 0, tzinfo=UTC),
    )

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(second)
        unit_of_work.prediction_runs.add(first)
        unit_of_work.commit()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        assert unit_of_work.prediction_runs.list_for_gameweek(gameweek_id) == (
            first,
            second,
        )
        assert unit_of_work.prediction_runs.latest_for_gameweek(gameweek_id) == second


def test_uncommitted_run_is_not_visible() -> None:
    database = make_database()
    run = make_run()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(run.id)


def test_an_exception_rolls_back_the_transaction() -> None:
    database = make_database()
    run = make_run()

    with pytest.raises(RuntimeError):
        with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
            unit_of_work.prediction_runs.add(run)
            raise RuntimeError("workflow failed")

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(run.id)

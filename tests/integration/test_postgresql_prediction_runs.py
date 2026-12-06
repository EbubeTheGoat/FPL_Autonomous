"""Opt-in PostgreSQL integration checks for the prediction-run adapter."""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, inspect

from fpl.application.prediction_runs import store_prediction_run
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
from fpl.infrastructure.database.models import PlayerPredictionRow, PredictionRunRow
from fpl.infrastructure.database.prediction_run_unit_of_work import (
    SqlAlchemyPredictionRunUnitOfWork,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("FPL_POSTGRES_INTEGRATION") != "1",
    reason=(
        "set FPL_POSTGRES_INTEGRATION=1 and FPL_TEST_DATABASE_URL to run "
        "PostgreSQL integration tests"
    ),
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS = PROJECT_ROOT / "src" / "fpl" / "infrastructure" / "database" / "migrations"


def _postgres_url() -> str:
    url = os.environ.get("FPL_TEST_DATABASE_URL", "").strip()
    if not url:
        pytest.skip("set FPL_TEST_DATABASE_URL to an isolated PostgreSQL test database")
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    if not url.startswith("postgresql+psycopg://"):
        pytest.fail(
            "FPL_TEST_DATABASE_URL must be a PostgreSQL URL using the psycopg driver"
        )
    return url


@pytest.fixture(scope="module")
def database() -> Iterator[SqlAlchemyDatabase]:
    url = _postgres_url()
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    instance = SqlAlchemyDatabase.from_url(url)
    try:
        yield instance
    finally:
        instance.engine.dispose()


@pytest.fixture
def run_id(database: SqlAlchemyDatabase) -> Iterator[UUID]:
    identifier = uuid4()
    try:
        yield identifier
    finally:
        with database.session() as session:
            session.execute(
                delete(PlayerPredictionRow).where(
                    PlayerPredictionRow.run_id == identifier
                )
            )
            session.execute(
                delete(PredictionRunRow).where(PredictionRunRow.id == identifier)
            )
            session.commit()


def make_run(*, run_id: UUID, target_gameweek_id: UUID | None = None) -> PredictionRun:
    gameweek_id = target_gameweek_id or uuid4()
    cutoff = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    snapshot = DataSnapshot(
        id=uuid4(),
        provider="official-fpl",
        retrieved_at=cutoff + timedelta(seconds=30),
        data_cutoff=cutoff,
        dataset_version="sha256:abc123",
        quality=DataQuality.CONFIRMED,
    )
    return PredictionRun(
        id=run_id,
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        data_cutoff=cutoff,
        prediction_timestamp=cutoff + timedelta(minutes=1),
        predictions=(
            PlayerPrediction(
                player_season_id=uuid4(),
                gameweek_id=gameweek_id,
                predicted_points=5.25,
            ),
            PlayerPrediction(
                player_season_id=uuid4(),
                gameweek_id=gameweek_id,
                predicted_points=1.0,
            ),
        ),
        data_snapshot=snapshot,
    )


def test_the_migration_creates_prediction_tables(
    database: SqlAlchemyDatabase, run_id: UUID
) -> None:
    tables = set(inspect(database.engine).get_table_names())
    assert {"prediction_runs", "player_predictions"} <= tables

    stored = store_prediction_run(
        make_run(run_id=run_id), SqlAlchemyPredictionRunUnitOfWork(database)
    )
    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.prediction_runs.get(stored.id)
    assert loaded == stored


def test_duplicate_run_id_is_rejected_on_postgresql(
    database: SqlAlchemyDatabase, run_id: UUID
) -> None:
    run = make_run(run_id=run_id)
    store_prediction_run(run, SqlAlchemyPredictionRunUnitOfWork(database))

    with pytest.raises(PredictionRunVersionConflict):
        store_prediction_run(run, SqlAlchemyPredictionRunUnitOfWork(database))


def test_uncommitted_run_is_invisible_on_postgresql(
    database: SqlAlchemyDatabase, run_id: UUID
) -> None:
    run = make_run(run_id=run_id)
    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        with pytest.raises(PredictionRunNotFound):
            unit_of_work.prediction_runs.get(run_id)

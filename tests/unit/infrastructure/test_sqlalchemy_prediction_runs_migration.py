from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from fpl.domain.data_quality import DataQuality
from fpl.domain.predictions import ModelVersion, PlayerPrediction, PredictionRun
from fpl.domain.provenance import DataSnapshot
from fpl.infrastructure.database import SqlAlchemyDatabase
from fpl.infrastructure.database.prediction_run_unit_of_work import (
    SqlAlchemyPredictionRunUnitOfWork,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = PROJECT_ROOT / "src" / "fpl" / "infrastructure" / "database" / "migrations"


def make_run() -> PredictionRun:
    gameweek_id = uuid4()
    cutoff = datetime(2026, 12, 6, 12, 0, tzinfo=UTC)
    return PredictionRun(
        id=uuid4(),
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        data_cutoff=cutoff,
        prediction_timestamp=cutoff + timedelta(minutes=1),
        predictions=(
            PlayerPrediction(
                player_season_id=uuid4(),
                gameweek_id=gameweek_id,
                predicted_points=3.0,
            ),
        ),
        data_snapshot=DataSnapshot(
            id=uuid4(),
            provider="official-fpl",
            retrieved_at=cutoff + timedelta(seconds=30),
            data_cutoff=cutoff,
            dataset_version="sha256:abc123",
            quality=DataQuality.CONFIRMED,
        ),
    )


def test_the_prediction_runs_migration_creates_a_usable_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "prediction_runs.db"
    url = f"sqlite+pysqlite:///{database_path.as_posix()}"
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("sqlalchemy.url", url)

    command.upgrade(config, "head")

    engine = create_engine(url)
    tables = set(inspect(engine).get_table_names())
    assert {"prediction_runs", "player_predictions"} <= tables

    database = SqlAlchemyDatabase.from_url(url)
    run = make_run()
    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.commit()

    with SqlAlchemyPredictionRunUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.prediction_runs.get(run.id)

    assert loaded == run

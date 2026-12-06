from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect
from tests.unit.application.test_season_rules_assembly import matching_api_values
from tests.unit.domain.football_data.test_season_rules_metadata import (
    rules_2026_27,
)

from fpl.application.season_rules import assemble_season_rules
from fpl.domain.football_data import SeasonRules, SeasonRulesSource
from fpl.infrastructure.database import SqlAlchemyDatabase, SqlAlchemyUnitOfWork

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = PROJECT_ROOT / "src" / "fpl" / "infrastructure" / "database" / "migrations"


def make_rules(season_id: Any) -> SeasonRules:
    assembled = assemble_season_rules(rules_2026_27(), matching_api_values())
    return SeasonRules(
        season_id=season_id,
        version=1,
        rules=assembled.rules,
        source=SeasonRulesSource(
            provider="official-fpl-api",
            endpoint="https://fantasy.premierleague.com/api/bootstrap-static/",
            retrieved_at=datetime(2026, 12, 5, 14, 0, tzinfo=UTC),
        ),
        provenance=assembled.provenance,
    )


def test_the_migration_creates_a_usable_schema(tmp_path: Path) -> None:
    database_path = tmp_path / "season_rules.db"
    url = f"sqlite+pysqlite:///{database_path.as_posix()}"
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("sqlalchemy.url", url)

    command.upgrade(config, "head")

    engine = create_engine(url)
    tables = set(inspect(engine).get_table_names())
    assert {
        "season_rules",
        "season_rules_provenance",
        "season_rules_validation_failures",
    } <= tables

    database = SqlAlchemyDatabase.from_url(url)
    snapshot = make_rules(uuid4())

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(snapshot)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.latest(snapshot.season_id)

    assert loaded == snapshot

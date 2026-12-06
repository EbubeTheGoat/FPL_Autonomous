"""Opt-in PostgreSQL integration checks for the season-rules adapter.

Ordinary runs never touch PostgreSQL. Set ``FPL_POSTGRES_INTEGRATION=1`` and
``FPL_TEST_DATABASE_URL`` to an isolated, disposable test database to run this
module deliberately:

    FPL_POSTGRES_INTEGRATION=1
    FPL_TEST_DATABASE_URL=postgresql+psycopg://user:password@localhost:5432/fpl_test

The module applies the Alembic migrations to that database and exercises the
production adapter against them. Use a dedicated test database: the schema is
shared across the module and the opt-in flag is the only guard.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import delete, inspect
from tests.support.fake_http import FakeHttpTransport, json_response

from fpl.application.ports.season_rules import SeasonRulesValidationFailure
from fpl.application.season_rules import (
    SeasonRulesRefreshStatus,
    assemble_season_rules,
)
from fpl.domain.football_data import (
    SeasonRules,
    SeasonRulesNotFound,
    SeasonRulesSource,
    SeasonRulesVersionConflict,
)
from fpl.infrastructure.database import SqlAlchemyDatabase, SqlAlchemyUnitOfWork
from fpl.infrastructure.database.models import (
    SeasonRulesRow,
    SeasonRulesValidationFailureRow,
)
from fpl.infrastructure.providers.fpl_api import BootstrapStaticClient
from fpl.infrastructure.providers.season_rules_supplement import (
    load_2026_27_supplement,
)
from fpl.infrastructure.providers.season_rules_sync import (
    refresh_reviewed_season_rules,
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
FIXTURE = PROJECT_ROOT / "tests" / "fixtures" / "fpl" / "bootstrap_static_2026_27.json"
RETRIEVED_AT = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
ENDPOINT = "https://fantasy.premierleague.com/api/bootstrap-static/"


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
def season_id(database: SqlAlchemyDatabase) -> Iterator[UUID]:
    identifier = uuid4()
    try:
        yield identifier
    finally:
        with database.session() as session:
            session.execute(
                delete(SeasonRulesRow).where(SeasonRulesRow.season_id == identifier)
            )
            session.execute(
                delete(SeasonRulesValidationFailureRow).where(
                    SeasonRulesValidationFailureRow.season_id == identifier
                )
            )
            session.commit()


def make_snapshot(season_id: UUID, *, version: int = 1) -> SeasonRules:
    assembled = assemble_season_rules(load_2026_27_supplement().rules, {})
    return SeasonRules(
        season_id=season_id,
        version=version,
        rules=assembled.rules,
        source=SeasonRulesSource(
            provider="official-fpl-api",
            endpoint=ENDPOINT,
            retrieved_at=RETRIEVED_AT,
        ),
        provenance=assembled.provenance,
    )


def fixture_bytes() -> bytes:
    return FIXTURE.read_bytes()


def make_client() -> BootstrapStaticClient:
    transport = FakeHttpTransport([json_response(fixture_bytes())])
    return BootstrapStaticClient(transport, clock=lambda: RETRIEVED_AT)


def test_the_migration_creates_a_usable_postgresql_schema(
    database: SqlAlchemyDatabase,
    season_id: UUID,
) -> None:
    tables = set(inspect(database.engine).get_table_names())

    assert {
        "season_rules",
        "season_rules_provenance",
        "season_rules_validation_failures",
    } <= tables

    snapshot = make_snapshot(season_id)
    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(snapshot)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.latest(season_id)

    assert loaded == snapshot
    assert len(loaded.provenance) == 60
    assert loaded.source is not None
    assert loaded.source.retrieved_at == RETRIEVED_AT


def test_versions_must_be_contiguous_on_postgresql(
    database: SqlAlchemyDatabase,
    season_id: UUID,
) -> None:
    first = make_snapshot(season_id, version=1)
    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(first)
        unit_of_work.commit()

    with (
        pytest.raises(SeasonRulesVersionConflict),
        SqlAlchemyUnitOfWork(database) as unit_of_work,
    ):
        unit_of_work.season_rules.add(make_snapshot(season_id, version=3))

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        versions = unit_of_work.season_rules.list_versions(season_id)

    assert versions == (first,)


def test_an_uncommitted_snapshot_is_invisible(
    database: SqlAlchemyDatabase,
    season_id: UUID,
) -> None:
    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_snapshot(season_id))

    with (
        pytest.raises(SeasonRulesNotFound),
        SqlAlchemyUnitOfWork(database) as unit_of_work,
    ):
        unit_of_work.season_rules.latest(season_id)


def test_validation_failures_are_auditable(
    database: SqlAlchemyDatabase,
    season_id: UUID,
) -> None:
    failure = SeasonRulesValidationFailure(
        season_id=season_id,
        source=SeasonRulesSource(
            provider="official-fpl-api",
            endpoint=ENDPOINT,
            retrieved_at=RETRIEVED_AT,
        ),
        reason="squad.size conflicts with the reviewed supplement",
        attempted_version=1,
    )

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.validation_failures.add(failure)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        stored = unit_of_work.validation_failures.list_for_season(season_id)

    assert stored == (failure,)


def test_the_reviewed_bundle_is_published_through_the_live_path(
    database: SqlAlchemyDatabase,
    season_id: UUID,
) -> None:
    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        result = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(),
        )

    assert result.status is SeasonRulesRefreshStatus.PUBLISHED
    assert result.snapshot is not None

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.latest(season_id)

    assert loaded == result.snapshot
    assert loaded.rules == load_2026_27_supplement().rules
    assert loaded.source is not None
    assert loaded.source.retrieved_at == RETRIEVED_AT

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool
from tests.support.fake_http import FakeHttpTransport, json_response

from fpl.application.ports.http import HttpTimeoutError
from fpl.application.season_rules import SeasonRulesRefreshStatus
from fpl.infrastructure.database import SqlAlchemyDatabase, SqlAlchemyUnitOfWork
from fpl.infrastructure.providers.fpl_api import (
    BootstrapStaticClient,
    FplApiRetrievalError,
)
from fpl.infrastructure.providers.season_rules_supplement import (
    load_2026_27_supplement,
)
from fpl.infrastructure.providers.season_rules_sync import (
    refresh_reviewed_season_rules,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "fpl"
    / "bootstrap_static_2026_27.json"
)
RETRIEVED_AT = datetime(2026, 12, 5, 13, 0, tzinfo=UTC)


def fixture_bytes() -> bytes:
    return FIXTURE.read_bytes()


def fixture_payload() -> dict[str, Any]:
    payload = json.loads(fixture_bytes())
    assert isinstance(payload, dict)
    return payload


def payload_bytes(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload).encode("utf-8")


def make_client(transport: FakeHttpTransport) -> BootstrapStaticClient:
    return BootstrapStaticClient(transport, clock=lambda: RETRIEVED_AT)


def make_database() -> SqlAlchemyDatabase:
    database = SqlAlchemyDatabase(
        create_engine(
            "sqlite+pysqlite:///:memory:",
            poolclass=StaticPool,
            connect_args={"check_same_thread": False},
        )
    )
    database.create_schema()
    return database


def test_the_reviewed_bundle_is_published_through_the_live_path() -> None:
    database = make_database()
    season_id = uuid4()
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        result = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
        )

    assert result.status is SeasonRulesRefreshStatus.PUBLISHED
    assert result.snapshot is not None

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.latest(season_id)

    assert loaded == result.snapshot
    assert loaded.rules == load_2026_27_supplement().rules
    assert loaded.source is not None
    assert loaded.source.retrieved_at == RETRIEVED_AT


def test_an_unchanged_refresh_creates_no_new_version() -> None:
    database = make_database()
    season_id = uuid4()
    transport = FakeHttpTransport(
        [json_response(fixture_bytes()), json_response(fixture_bytes())]
    )
    client = make_client(transport)

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        first = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )
    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        second = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )

    assert first.status is SeasonRulesRefreshStatus.PUBLISHED
    assert second.status is SeasonRulesRefreshStatus.UNCHANGED

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        versions = unit_of_work.season_rules.list_versions(season_id)
    assert len(versions) == 1


def test_a_conflicting_api_value_is_rejected_and_the_snapshot_is_preserved() -> None:
    database = make_database()
    season_id = uuid4()
    payload = fixture_payload()
    payload["game_config"]["rules"]["squad_squadsize"] = 14
    transport = FakeHttpTransport(
        [json_response(fixture_bytes()), json_response(payload_bytes(payload))]
    )
    client = make_client(transport)

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        first = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )
    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        second = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )

    assert first.snapshot is not None
    assert second.status is SeasonRulesRefreshStatus.REJECTED
    assert second.failure is not None
    assert "squad.size" in second.failure.reason

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.latest(season_id) == first.snapshot
        assert len(unit_of_work.season_rules.list_versions(season_id)) == 1
        failures = unit_of_work.validation_failures.list_for_season(season_id)
    assert failures == (second.failure,)


def test_a_transport_failure_publishes_nothing() -> None:
    database = make_database()
    season_id = uuid4()
    transport = FakeHttpTransport([HttpTimeoutError("read timed out")])

    with (
        pytest.raises(FplApiRetrievalError),
        SqlAlchemyUnitOfWork(database) as unit_of_work,
    ):
        refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
        )

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.list_versions(season_id) == ()
        assert unit_of_work.validation_failures.list_for_season(season_id) == ()

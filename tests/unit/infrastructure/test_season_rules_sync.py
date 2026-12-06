from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from tests.support.fake_http import FakeHttpTransport, json_response

from fpl.application.ports.http import HttpTimeoutError
from fpl.application.season_rules import SeasonRulesRefreshStatus
from fpl.domain.football_data import RuleValueSource
from fpl.infrastructure.persistence.memory import (
    InMemoryDatabase,
    InMemoryUnitOfWork,
)
from fpl.infrastructure.providers.fpl_api import (
    BOOTSTRAP_STATIC_URL,
    BootstrapStaticClient,
    FplApiPayloadError,
    FplApiRetrievalError,
)
from fpl.infrastructure.providers.season_rules_supplement import (
    load_2026_27_supplement,
)
from fpl.infrastructure.providers.season_rules_sync import (
    OFFICIAL_FPL_API_PROVIDER,
    refresh_reviewed_season_rules,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "fpl"
    / "bootstrap_static_2026_27.json"
)
RETRIEVED_AT = datetime(2026, 12, 5, 11, 0, tzinfo=UTC)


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


def test_the_first_refresh_publishes_the_reviewed_bundle() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
        )

    assert result.status is SeasonRulesRefreshStatus.PUBLISHED
    assert result.snapshot is not None
    assert result.snapshot.version == 1
    assert result.snapshot.rules == load_2026_27_supplement().rules


def test_the_snapshot_records_the_retrieval_source() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
        )

    assert result.snapshot is not None
    assert result.snapshot.source is not None
    assert result.snapshot.source.provider == OFFICIAL_FPL_API_PROVIDER
    assert result.snapshot.source.endpoint == BOOTSTRAP_STATIC_URL
    assert result.snapshot.source.retrieved_at == RETRIEVED_AT
    assert result.snapshot.source.payload_version is None


def test_provenance_separates_api_confirmed_and_supplement_fields() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
        )

    assert result.snapshot is not None
    sources = [entry.source for entry in result.snapshot.provenance]
    assert len(sources) == 60
    assert sources.count(RuleValueSource.OFFICIAL_FPL_API) == 22
    assert sources.count(RuleValueSource.VERIFIED_SUPPLEMENT) == 38


def test_an_unchanged_second_refresh_creates_no_new_version() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    transport = FakeHttpTransport(
        [json_response(fixture_bytes()), json_response(fixture_bytes())]
    )
    client = make_client(transport)

    with InMemoryUnitOfWork(database) as unit_of_work:
        first = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )
    with InMemoryUnitOfWork(database) as unit_of_work:
        second = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )

    assert first.status is SeasonRulesRefreshStatus.PUBLISHED
    assert second.status is SeasonRulesRefreshStatus.UNCHANGED
    assert second.snapshot is not None
    assert second.snapshot.version == 1

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert len(unit_of_work.season_rules.list_versions(season_id)) == 1


def test_a_conflicting_api_value_is_rejected_and_recorded() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    valid = json_response(fixture_bytes())
    payload = fixture_payload()
    payload["game_config"]["rules"]["squad_squadsize"] = 14
    conflicting = json_response(payload_bytes(payload))
    transport = FakeHttpTransport([valid, conflicting])
    client = make_client(transport)

    with InMemoryUnitOfWork(database) as unit_of_work:
        first = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )

    with InMemoryUnitOfWork(database) as unit_of_work:
        second = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=client,
        )

    assert first.snapshot is not None
    assert second.status is SeasonRulesRefreshStatus.REJECTED
    assert second.snapshot is None
    assert second.failure is not None
    assert "squad.size" in second.failure.reason
    assert second.failure.attempted_version == 2

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.latest(season_id) == first.snapshot
        failures = unit_of_work.validation_failures.list_for_season(season_id)
    assert failures == (second.failure,)


def test_the_effective_period_is_forwarded() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    transport = FakeHttpTransport([json_response(fixture_bytes())])
    effective_from = datetime(2026, 8, 1, tzinfo=UTC)
    effective_until = datetime(2027, 6, 1, tzinfo=UTC)

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
            effective_from=effective_from,
            effective_until=effective_until,
        )

    assert result.snapshot is not None
    assert result.snapshot.effective_from == effective_from
    assert result.snapshot.effective_until == effective_until


def test_a_transport_failure_is_propagated_without_publishing() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    transport = FakeHttpTransport([HttpTimeoutError("read timed out")])

    with (
        pytest.raises(FplApiRetrievalError),
        InMemoryUnitOfWork(database) as unit_of_work,
    ):
        refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
        )

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.list_versions(season_id) == ()


def test_an_invalid_payload_is_propagated_without_publishing() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    transport = FakeHttpTransport([json_response(b'{"events": []}')])

    with (
        pytest.raises(FplApiPayloadError),
        InMemoryUnitOfWork(database) as unit_of_work,
    ):
        refresh_reviewed_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            client=make_client(transport),
        )

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.list_versions(season_id) == ()

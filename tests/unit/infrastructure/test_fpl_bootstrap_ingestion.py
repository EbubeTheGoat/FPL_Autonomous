"""Workflow tests for ``bootstrap-static`` football-data ingestion.

Retrieval uses the reviewed HTTP transport with a controlled fake transport and
the captured 2026/27 payload, so ordinary runs stay offline. The workflow must
produce one provenance snapshot per retrieved payload and stay compatible with
the approved freshness guard.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import pytest
from tests.support.fake_http import FakeHttpTransport, json_response
from tests.support.identity import InMemoryIdentityResolver

from fpl.application.freshness import FreshnessPolicy, require_fresh_data
from fpl.application.ports.http import HttpTimeoutError
from fpl.domain.data_quality import DataQuality
from fpl.domain.football_data import Position, Season
from fpl.domain.freshness import DataCategory, UnsatisfiedFreshness
from fpl.infrastructure.providers.bootstrap_data import (
    BOOTSTRAP_DATA_PROVIDER,
    BootstrapFootballData,
    ingest_bootstrap_football_data,
)
from fpl.infrastructure.providers.fpl_api import (
    BOOTSTRAP_STATIC_URL,
    BootstrapStaticClient,
    FplApiPayloadError,
    FplApiRetrievalError,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "fpl"
    / "bootstrap_static_2026_27.json"
)
RETRIEVED_AT = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
SNAPSHOT_ID = UUID(int=21)
SEASON = Season(id=UUID(int=22), label="2026/27")

MINIMAL_ELEMENT = {
    "id": 10,
    "web_name": "Keeper",
    "team": 1,
    "element_type": 1,
    "now_cost": 45,
}

MINIMAL_PAYLOAD_DATA = {
    "teams": [{"id": 1, "name": "Alpha FC"}],
    "element_types": [{"id": 1, "singular_name_short": "GKP"}],
    "elements": [MINIMAL_ELEMENT],
    "events": [{"id": 1, "deadline_time": "2026-08-14T17:30:00Z"}],
}

MINIMAL_PAYLOAD = json.dumps(MINIMAL_PAYLOAD_DATA).encode()


def fixture_bytes() -> bytes:
    return FIXTURE.read_bytes()


def make_client(transport: FakeHttpTransport) -> BootstrapStaticClient:
    return BootstrapStaticClient(transport, clock=lambda: RETRIEVED_AT)


def ingest(
    transport: FakeHttpTransport,
    *,
    resolver: InMemoryIdentityResolver | None = None,
) -> BootstrapFootballData:
    return ingest_bootstrap_football_data(
        client=make_client(transport),
        season=SEASON,
        resolver=InMemoryIdentityResolver() if resolver is None else resolver,
        dataset_version="captured-2026-27",
    )


def test_ingestion_maps_the_captured_payload_into_football_data() -> None:
    payload = json.loads(fixture_bytes())

    result = ingest(FakeHttpTransport([json_response(fixture_bytes())]))

    assert len(result.clubs) == len(payload["teams"])
    assert len(result.players) == len(payload["elements"])
    assert len(result.player_seasons) == len(payload["elements"])
    assert len(result.gameweeks) == len(payload["events"])
    assert {record.position for record in result.player_seasons} == set(Position)


def test_ingested_external_identifiers_are_unique_and_season_scoped() -> None:
    result = ingest(FakeHttpTransport([json_response(fixture_bytes())]))
    club_ids = {club.external_ids.require("fpl") for club in result.clubs}
    player_ids = {player.external_ids.require("fpl") for player in result.players}

    assert len(club_ids) == len(result.clubs)
    assert len(player_ids) == len(result.players)
    assert all(record.season_id == SEASON.id for record in result.player_seasons)
    assert all(gameweek.season_id == SEASON.id for gameweek in result.gameweeks)


def test_player_seasons_reference_ingested_players_clubs_and_season() -> None:
    result = ingest(FakeHttpTransport([json_response(fixture_bytes())]))
    player_ids = {player.id for player in result.players}
    club_ids = {club.id for club in result.clubs}

    assert all(record.player_id in player_ids for record in result.player_seasons)
    assert all(record.club_id in club_ids for record in result.player_seasons)


def test_ingestion_requests_only_the_bootstrap_endpoint() -> None:
    transport = FakeHttpTransport([json_response(fixture_bytes())])

    ingest(transport)

    assert [request.url for request in transport.requests] == [BOOTSTRAP_STATIC_URL]


def test_the_snapshot_records_the_single_retrieved_payload() -> None:
    result = ingest(FakeHttpTransport([json_response(fixture_bytes())]))

    assert result.snapshot.provider == BOOTSTRAP_DATA_PROVIDER
    assert result.snapshot.provider == "official-fpl-api"
    assert result.snapshot.retrieved_at == RETRIEVED_AT
    assert result.snapshot.data_cutoff == RETRIEVED_AT
    assert result.snapshot.dataset_version == "captured-2026-27"
    assert result.snapshot.quality is DataQuality.CONFIRMED


def test_an_explicit_cutoff_quality_and_identity_are_preserved() -> None:
    cutoff = datetime(2026, 12, 9, 11, 45, tzinfo=UTC)

    result = ingest_bootstrap_football_data(
        client=make_client(FakeHttpTransport([json_response(MINIMAL_PAYLOAD)])),
        season=SEASON,
        resolver=InMemoryIdentityResolver(),
        dataset_version="minimal-payload",
        quality=DataQuality.STALE,
        data_cutoff=cutoff,
        snapshot_id_factory=lambda: SNAPSHOT_ID,
    )

    assert result.snapshot.id == SNAPSHOT_ID
    assert result.snapshot.data_cutoff == cutoff
    assert result.snapshot.quality is DataQuality.STALE
    assert result.snapshot.dataset_version == "minimal-payload"
    assert len(result.clubs) == 1


def test_the_produced_snapshot_is_compatible_with_the_freshness_guard() -> None:
    result = ingest(FakeHttpTransport([json_response(fixture_bytes())]))
    policy = FreshnessPolicy(
        maximum_ages={DataCategory.PLAYER_DATA: timedelta(hours=24)}
    )

    assessments = require_fresh_data(
        policy,
        {DataCategory.PLAYER_DATA: result.snapshot},
        now=RETRIEVED_AT + timedelta(hours=1),
    )

    assert all(assessment.is_usable for assessment in assessments)

    with pytest.raises(UnsatisfiedFreshness):
        require_fresh_data(
            policy,
            {DataCategory.PLAYER_DATA: result.snapshot},
            now=RETRIEVED_AT + timedelta(hours=25),
        )


def test_a_transport_failure_propagates_without_records() -> None:
    resolver = InMemoryIdentityResolver()
    transport = FakeHttpTransport([HttpTimeoutError("read timed out")])

    with pytest.raises(FplApiRetrievalError):
        ingest(transport, resolver=resolver)

    assert resolver.identities == {}


def test_a_malformed_payload_is_rejected_before_records_exist() -> None:
    resolver = InMemoryIdentityResolver()
    transport = FakeHttpTransport([json_response(b'{"teams": []}')])

    with pytest.raises(FplApiPayloadError):
        ingest(transport, resolver=resolver)

    assert resolver.identities == {}


def test_repeated_ingestion_reuses_internal_identities() -> None:
    resolver = InMemoryIdentityResolver()
    first = ingest(
        FakeHttpTransport([json_response(fixture_bytes())]),
        resolver=resolver,
    )
    second = ingest(
        FakeHttpTransport([json_response(fixture_bytes())]),
        resolver=resolver,
    )

    assert [club.id for club in first.clubs] == [club.id for club in second.clubs]
    assert [player.id for player in first.players] == [
        player.id for player in second.players
    ]
    assert [record.id for record in first.player_seasons] == [
        record.id for record in second.player_seasons
    ]
    assert [gameweek.id for gameweek in first.gameweeks] == [
        gameweek.id for gameweek in second.gameweeks
    ]


def test_a_non_callable_snapshot_identity_factory_is_rejected() -> None:
    with pytest.raises(ValueError):
        ingest_bootstrap_football_data(
            client=BootstrapStaticClient(FakeHttpTransport([])),
            season=SEASON,
            resolver=InMemoryIdentityResolver(),
            dataset_version="captured-2026-27",
            snapshot_id_factory="not-callable",  # pyright: ignore[reportArgumentType]
        )

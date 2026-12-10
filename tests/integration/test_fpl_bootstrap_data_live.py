"""Opt-in live integration check for bootstrap football-data ingestion.

Ordinary test runs never touch the network. Set ``FPL_LIVE_API_INTEGRATION=1``
and ``FPL_API_CONTACT`` to a real operator contact to run this check
deliberately. It verifies that the reviewed transport and bootstrap mapping work
against the live endpoint without making the normal suite depend on it.
"""

from __future__ import annotations

import os
from uuid import uuid4

import httpx
import pytest
from tests.support.identity import InMemoryIdentityResolver

from fpl.domain.football_data import Season
from fpl.infrastructure.http import HttpxTransport
from fpl.infrastructure.providers.bootstrap_data import ingest_bootstrap_football_data
from fpl.infrastructure.providers.fpl_api import BootstrapStaticClient

pytestmark = pytest.mark.skipif(
    os.environ.get("FPL_LIVE_API_INTEGRATION") != "1",
    reason="set FPL_LIVE_API_INTEGRATION=1 to call the live FPL API",
)


def test_the_live_bootstrap_payload_maps_into_football_data() -> None:
    contact = os.environ.get("FPL_API_CONTACT", "").strip()
    if not contact:
        pytest.skip("set FPL_API_CONTACT to the operator contact for the live check")

    season = Season(id=uuid4(), label="live-check")

    with httpx.Client() as client:
        transport = HttpxTransport(client=client, contact=contact)
        result = ingest_bootstrap_football_data(
            BootstrapStaticClient(transport),
            season=season,
            resolver=InMemoryIdentityResolver(),
            dataset_version="live-check",
        )

    assert result.clubs
    assert result.players
    assert len(result.players) == len(result.player_seasons)
    assert result.gameweeks
    assert all(record.season_id == season.id for record in result.player_seasons)
    assert all(gameweek.season_id == season.id for gameweek in result.gameweeks)
    assert result.snapshot.provider == "official-fpl-api"

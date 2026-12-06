"""Opt-in live integration check for the official element-summary adapter.

Ordinary test runs never touch the network. Set ``FPL_LIVE_API_INTEGRATION=1``
and ``FPL_API_CONTACT`` to a real operator contact to run this check
deliberately. It verifies that the reviewed transport and history mapping work
against the live endpoint without making the normal suite depend on it.
"""

from __future__ import annotations

import os
from uuid import uuid4

import httpx
import pytest

from fpl.infrastructure.http import HttpxTransport
from fpl.infrastructure.providers.element_summary import (
    ElementSummaryClient,
    extract_player_gameweek_stats,
)

pytestmark = pytest.mark.skipif(
    os.environ.get("FPL_LIVE_API_INTEGRATION") != "1",
    reason="set FPL_LIVE_API_INTEGRATION=1 to call the live FPL API",
)

PLAYER_ID = 124


def test_the_live_element_summary_client_maps_official_history() -> None:
    contact = os.environ.get("FPL_API_CONTACT", "").strip()
    if not contact:
        pytest.skip("set FPL_API_CONTACT to the operator contact for the live check")

    player_season_id = uuid4()
    gameweek_ids = {number: uuid4() for number in range(1, 39)}

    with httpx.Client() as client:
        transport = HttpxTransport(client=client, contact=contact)
        result = ElementSummaryClient(transport).retrieve(PLAYER_ID)

    stats = extract_player_gameweek_stats(
        result.payload,
        player_season_id=player_season_id,
        gameweek_ids=gameweek_ids,
    )

    assert result.source_url.endswith(f"/element-summary/{PLAYER_ID}/")
    assert len(stats) == len({record.gameweek_id for record in stats})
    assert all(record.player_season_id == player_season_id for record in stats)
    assert any(record.minutes_played > 0 for record in stats)

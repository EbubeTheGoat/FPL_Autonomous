from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pandas as pd
import pytest

from fpl.prototype.live import (
    LiveDataError,
    build_bootstrap_index,
    element_history_frame,
    picks_to_squad,
    target_home_status,
)

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "fpl"


def _bootstrap() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "bootstrap_static_2026_27.json").read_text(encoding="utf-8")
    )


def _element_summary() -> dict[str, Any]:
    return json.loads(
        (FIXTURES / "element_summary_124_2026_27.json").read_text(encoding="utf-8")
    )


def test_build_bootstrap_index_maps_players_teams_positions_and_events() -> None:
    index = build_bootstrap_index(_bootstrap())

    player = index.players[124]
    assert player.name == "Gro\u00df"
    assert player.position == "MID"
    assert player.club == "Brighton"
    assert player.price_tenths == 64
    assert player.status == "a"
    assert index.teams[5] == "Brighton"
    assert index.positions[1] == "GK"
    assert index.current_event is not None
    assert index.next_event is not None
    assert index.next_event.number == 14


def test_build_bootstrap_index_rejects_missing_sections() -> None:
    with pytest.raises(LiveDataError, match="teams"):
        build_bootstrap_index({"elements": []})


def test_element_history_frame_normalises_round_and_appends_target() -> None:
    index = build_bootstrap_index(_bootstrap())
    player = index.players[124]
    summary = _element_summary()

    frame = element_history_frame(
        player,
        summary["history"],
        season="2026-27",
        target_gw=15,
        was_home=True,
    )

    assert list(frame["GW"]) == list(range(1, 16))
    assert cast("pd.Series", frame["name"]).nunique() == 1
    assert frame["position"].unique().tolist() == ["MID"]
    assert frame["team"].unique().tolist() == ["Brighton"]
    target = frame[frame["GW"] == 15].iloc[0]
    assert bool(target["was_home"]) is True
    assert pd.isna(target["total_points"])
    assert frame[frame["GW"] == 14].iloc[0]["total_points"] == 3
    assert frame[frame["GW"] == 14].iloc[0]["expected_assists"] == pytest.approx(0.41)


def test_element_history_frame_requires_a_fixture_for_the_target() -> None:
    index = build_bootstrap_index(_bootstrap())
    player = index.players[124]
    with pytest.raises(LiveDataError, match="home or away"):
        element_history_frame(
            player,
            _element_summary()["history"],
            season="2026-27",
            target_gw=15,
            was_home=None,
        )


def test_target_home_status_resolves_home_and_away_fixtures() -> None:
    fixtures = [
        {"event": 15, "team_h": 5, "team_a": 1},
        {"event": 15, "team_h": 2, "team_a": 6},
    ]
    assert target_home_status(fixtures, team_id=5, event_id=15) is True
    assert target_home_status(fixtures, team_id=6, event_id=15) is False
    assert target_home_status(fixtures, team_id=9, event_id=15) is None


def test_picks_to_squad_uses_bootstrap_prices_and_predictions() -> None:
    index = build_bootstrap_index(_bootstrap())
    picks_payload = {
        "picks": [
            {
                "element": 124,
                "position": 1,
                "multiplier": 1,
                "is_captain": False,
                "is_vice_captain": False,
            }
        ],
        "entry_history": {"bank": 15, "value": 1000},
    }

    options, bank = picks_to_squad(picks_payload, index, predictions={124: 7.5})

    assert len(options) == 1
    option = options[0]
    assert option.player_id == 124
    assert option.position == "MID"
    assert option.club == "Brighton"
    assert option.price == Decimal("6.4")
    assert option.predicted_points == 7.5
    assert option.in_squad is True
    assert bank == Decimal("1.5")


def test_picks_to_squad_requires_a_prediction_for_every_pick() -> None:
    index = build_bootstrap_index(_bootstrap())
    picks_payload = {
        "picks": [
            {
                "element": 124,
                "position": 1,
                "multiplier": 1,
                "is_captain": False,
                "is_vice_captain": False,
            }
        ],
        "entry_history": {"bank": 0, "value": 1000},
    }
    with pytest.raises(LiveDataError, match="prediction"):
        picks_to_squad(picks_payload, index, predictions={})

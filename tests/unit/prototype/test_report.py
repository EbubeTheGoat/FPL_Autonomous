from __future__ import annotations

import json
from decimal import Decimal

import pytest

from fpl.prototype.backtest import GameweekBacktest, summarise
from fpl.prototype.optimiser import (
    PlayerOption,
    PrototypeRules,
    select_initial_squad,
)
from fpl.prototype.report import (
    backtest_to_dict,
    chip_recommendations,
    plan_to_dict,
)

RULES = PrototypeRules()


def _universe() -> tuple[PlayerOption, ...]:
    players: list[PlayerOption] = []
    next_id = 1
    for position, count in (("GK", 2), ("DEF", 5), ("MID", 5), ("FWD", 3)):
        for index in range(count):
            players.append(
                PlayerOption(
                    player_id=next_id,
                    name=f"{position} {index}",
                    position=position,
                    club=f"Club {next_id}",
                    price=Decimal("4.0"),
                    predicted_points=float(10 - index),
                )
            )
            next_id += 1
    players.append(
        PlayerOption(
            player_id=next_id,
            name="Star",
            position="FWD",
            club="Star Club",
            price=Decimal("8.0"),
            predicted_points=30.0,
        )
    )
    return tuple(players)


def _plan():
    return select_initial_squad(_universe(), Decimal("100.0"), RULES)


def test_plan_to_dict_is_json_serialisable_and_keeps_key_values() -> None:
    plan = _plan()

    payload = plan_to_dict(plan)

    assert json.loads(json.dumps(payload)) == payload
    assert len(payload["squad"]) == 15
    assert len(payload["starting_xi"]) == 11
    assert len(payload["bench"]) == 4
    assert payload["captain"] == plan.captain_id
    assert payload["vice_captain"] == plan.vice_captain_id
    assert payload["bank_after"] == str(plan.bank_after)
    assert payload["hits"] == plan.hits
    assert payload["formation"] == list(plan.formation)
    assert payload["transfers"] == []


def test_plan_to_dict_serialises_transfers() -> None:
    plan = _plan()
    from fpl.prototype.optimiser import Plan, Transfer

    transferred = Plan(
        transfers=(
            Transfer(
                out_player_id=1,
                in_player_id=16,
                out_name="Out",
                in_name="In",
            ),
        ),
        squad=plan.squad,
        starting_xi_ids=plan.starting_xi_ids,
        bench_ids=plan.bench_ids,
        captain_id=plan.captain_id,
        vice_captain_id=plan.vice_captain_id,
        formation=plan.formation,
        expected_points=plan.expected_points,
        hits=0,
        net_expected_points=plan.net_expected_points,
        bank_after=plan.bank_after,
    )

    payload = plan_to_dict(transferred)

    assert payload["transfers"] == [
        {
            "out_player_id": 1,
            "in_player_id": 16,
            "out_name": "Out",
            "in_name": "In",
        }
    ]


def test_chip_recommendations_cover_every_chip_and_use_plan_values() -> None:
    plan = _plan()
    points = {player.player_id: player.predicted_points for player in plan.squad}

    recommendations = chip_recommendations(
        plan, triple_captain_threshold=8.0, bench_boost_threshold=12.0
    )

    assert {recommendation.chip for recommendation in recommendations} == {
        "triple_captain",
        "bench_boost",
        "free_hit",
        "wildcard",
    }
    by_chip = {
        recommendation.chip: recommendation for recommendation in recommendations
    }
    assert by_chip["triple_captain"].recommended is (points[plan.captain_id] >= 8.0)
    assert by_chip["bench_boost"].recommended is (
        sum(points[player_id] for player_id in plan.bench_ids) >= 12.0
    )
    assert by_chip["free_hit"].recommended is False
    assert by_chip["wildcard"].recommended is False
    assert all(recommendation.reason for recommendation in recommendations)


def test_backtest_to_dict_rounds_and_lists_every_gameweek() -> None:
    summary = summarise(
        (
            GameweekBacktest(
                season="2026-27",
                gameweek=1,
                predicted_xi_ids=(1, 2, 3),
                captain_id=3,
                predicted_total=50.1234,
                best_possible_total=60.6789,
                mae=2.3456,
                rmse=3.4567,
            ),
            GameweekBacktest(
                season="2026-27",
                gameweek=2,
                predicted_xi_ids=(4, 5, 6),
                captain_id=6,
                predicted_total=40.0,
                best_possible_total=50.0,
                mae=1.0,
                rmse=2.0,
            ),
        )
    )

    payload = backtest_to_dict(summary)

    assert json.loads(json.dumps(payload)) == payload
    assert len(payload["gameweeks"]) == 2
    assert payload["gameweeks"][0]["gameweek"] == 1
    assert payload["gameweeks"][0]["predicted_total"] == pytest.approx(50.123, abs=1e-3)
    assert payload["gameweeks"][0]["gap"] == pytest.approx(10.5555, abs=1e-3)
    assert payload["mean_mae"] == pytest.approx((2.3456 + 1.0) / 2, abs=1e-3)
    assert payload["efficiency"] == pytest.approx(90.1234 / 110.6789, abs=1e-3)

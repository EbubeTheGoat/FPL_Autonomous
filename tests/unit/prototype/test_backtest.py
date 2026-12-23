from __future__ import annotations

import pytest

from fpl.prototype.backtest import (
    ActualPlayer,
    BacktestError,
    backtest_gameweek,
    select_best_xi,
)
from fpl.prototype.optimiser import PrototypeRules

RULES = PrototypeRules()


def _players() -> tuple[ActualPlayer, ...]:
    players: list[ActualPlayer] = []
    player_id = 1
    for position, values in (
        ("GK", [5.0, 1.0]),
        ("DEF", [10.0, 9.0, 8.0, 7.0, 6.0]),
        ("MID", [12.0, 11.0, 10.0, 9.0, 8.0]),
        ("FWD", [15.0, 14.0, 13.0]),
    ):
        for value in values:
            players.append(
                ActualPlayer(
                    player_id=player_id,
                    name=f"{position}{player_id}",
                    position=position,
                    actual_points=value,
                )
            )
            player_id += 1
    return tuple(players)


def test_select_best_xi_returns_a_legal_formation_and_the_best_players() -> None:
    players = _players()
    scores = {player.player_id: player.actual_points for player in players}

    xi = select_best_xi(players, scores, RULES)

    assert len(xi) == 11
    positions = {player.player_id: player.position for player in xi}
    counts = {
        position: sum(1 for value in positions.values() if value == position)
        for position in ("GK", "DEF", "MID", "FWD")
    }
    assert counts["GK"] == 1
    assert 3 <= counts["DEF"] <= 5
    assert 2 <= counts["MID"] <= 5
    assert 1 <= counts["FWD"] <= 3
    assert counts["DEF"] + counts["MID"] + counts["FWD"] == 10
    # The best legal combination prefers the strongest forwards and midfielders.
    assert counts == {"GK": 1, "DEF": 3, "MID": 4, "FWD": 3}


def test_backtest_gameweek_scores_the_predicted_xi_and_the_oracle() -> None:
    players = _players()
    actual = {player.player_id: player.actual_points for player in players}

    result = backtest_gameweek(
        season="2026-27",
        gameweek=1,
        players=players,
        predicted_points=actual,
        actual_points=actual,
        rules=RULES,
    )

    assert result.predicted_total == pytest.approx(131.0)
    assert result.best_possible_total == pytest.approx(131.0)
    assert result.captain_id == 13
    assert result.mae == pytest.approx(0.0)
    assert result.rmse == pytest.approx(0.0)


def test_backtest_reports_the_gap_when_predictions_are_wrong() -> None:
    players = _players()
    actual = {player.player_id: player.actual_points for player in players}
    predicted = dict(actual)
    # Make the worst forward look like the best player; the selector will pick it.
    predicted[15] = 0.0
    predicted[13] = 30.0

    result = backtest_gameweek(
        season="2026-27",
        gameweek=1,
        players=players,
        predicted_points=predicted,
        actual_points=actual,
        rules=RULES,
    )

    assert result.predicted_total < result.best_possible_total
    assert result.mae > 0
    assert result.captain_id == 13


def test_backtest_rejects_missing_predictions() -> None:
    players = _players()
    actual = {player.player_id: player.actual_points for player in players}
    predicted = dict(actual)
    del predicted[1]

    with pytest.raises(BacktestError, match="prediction"):
        backtest_gameweek(
            season="2026-27",
            gameweek=1,
            players=players,
            predicted_points=predicted,
            actual_points=actual,
            rules=RULES,
        )

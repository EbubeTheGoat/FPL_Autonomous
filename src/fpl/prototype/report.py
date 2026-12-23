"""JSON-ready reporting for prototype plans, chips and backtests.

The report shapes are deliberately plain dictionaries so the CLI can emit them
with :func:`json.dumps` and a reviewer can diff two runs. Chip recommendations
are illustrative prototype heuristics only; they never enter the optimiser and
are not production chip rules.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from fpl.prototype.backtest import BacktestSummary, GameweekBacktest
from fpl.prototype.optimiser import Plan, PlayerOption


@dataclass(frozen=True)
class ChipRecommendation:
    """One advisory chip recommendation with its reasoning."""

    chip: str
    recommended: bool
    reason: str


def _player_to_dict(player: PlayerOption) -> dict[str, Any]:
    return {
        "player_id": player.player_id,
        "name": player.name,
        "position": player.position,
        "club": player.club,
        "price": str(player.price),
        "selling_price": str(player.resolved_selling_price),
        "predicted_points": round(float(player.predicted_points), 3),
    }


def plan_to_dict(plan: Plan) -> dict[str, Any]:
    """Return a JSON-serialisable representation of one proposed plan."""
    if not isinstance(plan, Plan):
        raise TypeError("plan must be a Plan value")
    squad = {player.player_id: player for player in plan.squad}
    return {
        "transfers": [
            {
                "out_player_id": transfer.out_player_id,
                "in_player_id": transfer.in_player_id,
                "out_name": transfer.out_name,
                "in_name": transfer.in_name,
            }
            for transfer in plan.transfers
        ],
        "squad": [_player_to_dict(player) for player in plan.squad],
        "starting_xi": [
            _player_to_dict(squad[player_id]) for player_id in plan.starting_xi_ids
        ],
        "bench": [_player_to_dict(squad[player_id]) for player_id in plan.bench_ids],
        "captain": plan.captain_id,
        "vice_captain": plan.vice_captain_id,
        "formation": list(plan.formation),
        "expected_points": round(plan.expected_points, 3),
        "hits": plan.hits,
        "net_expected_points": round(plan.net_expected_points, 3),
        "bank_after": str(plan.bank_after),
    }


def chip_recommendations(
    plan: Plan,
    *,
    triple_captain_threshold: float = 8.0,
    bench_boost_threshold: float = 12.0,
) -> tuple[ChipRecommendation, ...]:
    """Return advisory chip recommendations for a proposed plan.

    Only Triple Captain and Bench Boost are estimated from the plan itself.
    Free Hit and Wildcard depend on information outside one gameweek's plan, so
    the prototype reports them as not recommended with an explicit reason.
    """
    points = {player.player_id: float(player.predicted_points) for player in plan.squad}
    captain_points = points[plan.captain_id]
    bench_points = sum(points[player_id] for player_id in plan.bench_ids)
    return (
        ChipRecommendation(
            chip="triple_captain",
            recommended=captain_points >= triple_captain_threshold,
            reason=(
                f"Captain projects {captain_points:.1f} points; prototype "
                f"threshold is {triple_captain_threshold:.1f}."
            ),
        ),
        ChipRecommendation(
            chip="bench_boost",
            recommended=bench_points >= bench_boost_threshold,
            reason=(
                f"Bench projects {bench_points:.1f} points; prototype threshold "
                f"is {bench_boost_threshold:.1f}."
            ),
        ),
        ChipRecommendation(
            chip="free_hit",
            recommended=False,
            reason=(
                "Free Hit evaluation needs multi-gameweek fixture and "
                "availability analysis; out of prototype scope."
            ),
        ),
        ChipRecommendation(
            chip="wildcard",
            recommended=False,
            reason=(
                "Wildcard evaluation needs medium-term squad value and fixture "
                "analysis; out of prototype scope."
            ),
        ),
    )


def chip_recommendations_to_dict(
    recommendations: tuple[ChipRecommendation, ...],
) -> list[dict[str, Any]]:
    """Return the JSON-serialisable form of chip recommendations."""
    return [
        {
            "chip": recommendation.chip,
            "recommended": recommendation.recommended,
            "reason": recommendation.reason,
        }
        for recommendation in recommendations
    ]


def _gameweek_to_dict(result: GameweekBacktest) -> dict[str, Any]:
    return {
        "season": result.season,
        "gameweek": result.gameweek,
        "predicted_xi": list(result.predicted_xi_ids),
        "captain": result.captain_id,
        "predicted_total": round(result.predicted_total, 3),
        "best_possible_total": round(result.best_possible_total, 3),
        "gap": round(result.gap, 3),
        "mae": round(result.mae, 3),
        "rmse": round(result.rmse, 3),
    }


def backtest_to_dict(summary: BacktestSummary) -> dict[str, Any]:
    """Return a JSON-serialisable representation of a backtest summary."""
    if not isinstance(summary, BacktestSummary):
        raise TypeError("summary must be a BacktestSummary value")
    return {
        "gameweeks": [_gameweek_to_dict(result) for result in summary.gameweeks],
        "mean_mae": round(summary.mean_mae, 3),
        "mean_rmse": round(summary.mean_rmse, 3),
        "total_predicted": round(summary.total_predicted, 3),
        "total_best_possible": round(summary.total_best_possible, 3),
        "efficiency": round(summary.efficiency, 3),
    }

"""Walk-forward backtest of the prototype predictor and XI selector.

For each completed gameweek the backtest scores the XI and captain chosen from
the model's predictions against the XI an oracle would have chosen with perfect
knowledge of that gameweek's actual points. The gap is a direct measure of
selection quality, while MAE and RMSE measure prediction accuracy.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isfinite, sqrt

from fpl.prototype.optimiser import POSITIONS, PrototypeRules

DEFAULT_RULES = PrototypeRules()


class BacktestError(Exception):
    """Raised when a backtest input is incomplete or invalid."""


@dataclass(frozen=True)
class ActualPlayer:
    """A player's realised points in one completed gameweek."""

    player_id: int
    name: str
    position: str
    actual_points: float

    def __post_init__(self) -> None:
        if self.position not in POSITIONS:
            raise BacktestError(f"unknown position: {self.position}")
        if not isfinite(self.actual_points):
            raise BacktestError("actual points must be finite")


@dataclass(frozen=True)
class GameweekBacktest:
    """The observable result of one gameweek backtest."""

    season: str
    gameweek: int
    predicted_xi_ids: tuple[int, ...]
    captain_id: int
    predicted_total: float
    best_possible_total: float
    mae: float
    rmse: float

    @property
    def gap(self) -> float:
        return self.best_possible_total - self.predicted_total


def _validate_scores(
    players: tuple[ActualPlayer, ...],
    scores: Mapping[int, float],
    label: str,
) -> None:
    if not players:
        raise BacktestError("backtest requires players")
    for player in players:
        if player.player_id not in scores:
            raise BacktestError(f"missing {label} for player {player.player_id}")
        if not isfinite(float(scores[player.player_id])):
            raise BacktestError(f"{label} for player {player.player_id} must be finite")


def select_best_xi(
    players: tuple[ActualPlayer, ...],
    scores: Mapping[int, float],
    rules: PrototypeRules = DEFAULT_RULES,
) -> tuple[ActualPlayer, ...]:
    """Return the optimal legal XI for a score mapping.

    Because club and budget constraints do not apply to a pure selection, the
    optimum is found exactly by enumerating every legal formation and taking
    the highest-scoring players in each position.
    """
    _validate_scores(players, scores, "score")
    by_position: dict[str, list[ActualPlayer]] = {
        position: sorted(
            (player for player in players if player.position == position),
            key=lambda player: (-float(scores[player.player_id]), player.player_id),
        )
        for position in POSITIONS
    }
    if not by_position["GK"]:
        raise BacktestError("backtest requires at least one goalkeeper")

    best: list[ActualPlayer] | None = None
    best_score = float("-inf")
    for defenders in range(rules.defender_min, rules.defender_max + 1):
        for midfielders in range(rules.midfielder_min, rules.midfielder_max + 1):
            forwards = rules.starters - 1 - defenders - midfielders
            if not (rules.forward_min <= forwards <= rules.forward_max):
                continue
            if (
                len(by_position["DEF"]) < defenders
                or len(by_position["MID"]) < midfielders
                or len(by_position["FWD"]) < forwards
            ):
                continue
            selection = [
                by_position["GK"][0],
                *by_position["DEF"][:defenders],
                *by_position["MID"][:midfielders],
                *by_position["FWD"][:forwards],
            ]
            total = sum(float(scores[player.player_id]) for player in selection)
            if total > best_score:
                best_score = total
                best = selection
    if best is None:
        raise BacktestError("no legal XI exists for the supplied players")
    return tuple(
        sorted(
            best,
            key=lambda player: (POSITIONS.index(player.position), player.player_id),
        )
    )


def backtest_gameweek(
    *,
    season: str,
    gameweek: int,
    players: tuple[ActualPlayer, ...],
    predicted_points: Mapping[int, float],
    actual_points: Mapping[int, float],
    rules: PrototypeRules = DEFAULT_RULES,
) -> GameweekBacktest:
    """Score one gameweek's predicted XI against the oracle XI."""
    if isinstance(gameweek, bool) or not isinstance(gameweek, int) or gameweek < 1:
        raise BacktestError("gameweek must be a positive integer")
    _validate_scores(players, predicted_points, "prediction")
    _validate_scores(players, actual_points, "actual points")

    predicted_xi = select_best_xi(players, predicted_points, rules)
    actual_xi = select_best_xi(players, actual_points, rules)

    captain = max(
        predicted_xi,
        key=lambda player: (
            float(predicted_points[player.player_id]),
            -player.player_id,
        ),
    )
    oracle_captain = max(
        actual_xi,
        key=lambda player: (float(actual_points[player.player_id]), -player.player_id),
    )

    predicted_total = sum(
        float(actual_points[player.player_id]) for player in predicted_xi
    ) + float(actual_points[captain.player_id])
    best_possible_total = sum(
        float(actual_points[player.player_id]) for player in actual_xi
    ) + float(actual_points[oracle_captain.player_id])

    errors = [
        float(predicted_points[player.player_id])
        - float(actual_points[player.player_id])
        for player in players
    ]
    mae = sum(abs(error) for error in errors) / len(errors)
    rmse = sqrt(sum(error * error for error in errors) / len(errors))

    return GameweekBacktest(
        season=season,
        gameweek=gameweek,
        predicted_xi_ids=tuple(player.player_id for player in predicted_xi),
        captain_id=captain.player_id,
        predicted_total=predicted_total,
        best_possible_total=best_possible_total,
        mae=mae,
        rmse=rmse,
    )


@dataclass(frozen=True)
class BacktestSummary:
    """Aggregated results across the evaluated gameweeks."""

    gameweeks: tuple[GameweekBacktest, ...]

    @property
    def mean_mae(self) -> float:
        return _mean(result.mae for result in self.gameweeks)

    @property
    def mean_rmse(self) -> float:
        return _mean(result.rmse for result in self.gameweeks)

    @property
    def total_predicted(self) -> float:
        return sum(result.predicted_total for result in self.gameweeks)

    @property
    def total_best_possible(self) -> float:
        return sum(result.best_possible_total for result in self.gameweeks)

    @property
    def efficiency(self) -> float:
        if self.total_best_possible == 0:
            return 0.0
        return self.total_predicted / self.total_best_possible


def _mean(values: Iterable[float]) -> float:
    materialised = list(values)
    if not materialised:
        return 0.0
    return sum(materialised) / len(materialised)


def summarise(results: tuple[GameweekBacktest, ...]) -> BacktestSummary:
    """Aggregate per-gameweek results into a summary."""
    return BacktestSummary(gameweeks=tuple(results))

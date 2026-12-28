"""Training and walk-forward backtest drivers for the prototype.

These functions keep the prototype's data flow in one place:

* training uses only the agreed historical seasons and never the evaluation
  season;
* the backtest builds features once, predicts each evaluation gameweek from
  strictly prior rows, and scores the predicted XI against an oracle XI.

Player identity in the backtest is the player *name*, matching the reviewed
notebook's grouping. A name must identify at most one player in a gameweek;
the official per-season data satisfies this for the prototype window.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pandas as pd

from fpl.prototype.backtest import (
    ActualPlayer,
    BacktestSummary,
    backtest_gameweek,
    summarise,
)
from fpl.prototype.features import build_feature_rows, enrich_opponent_context
from fpl.prototype.history import load_history
from fpl.prototype.model import TrainingResult, predict_frame, train_and_save
from fpl.prototype.optimiser import PrototypeRules


class PipelineError(Exception):
    """Raised when the prototype data flow cannot produce a valid result."""


def training_frame(
    frame: pd.DataFrame,
    *,
    first_season: str,
    last_season: str,
) -> pd.DataFrame:
    """Return rows for the inclusive training season window."""
    if frame.empty:
        raise PipelineError("the assembled feature frame is empty")
    started = cast(pd.DataFrame, frame[frame["season"] >= first_season])
    window = cast(pd.DataFrame, started[started["season"] <= last_season])
    with_target = cast(
        pd.DataFrame,
        window[window["total_points"].notna()],
    )
    if with_target.empty:
        raise PipelineError(
            f"no training rows have a target between {first_season} and {last_season}"
        )
    return with_target


def evaluation_frame(
    frame: pd.DataFrame,
    *,
    season: str,
    first_gw: int,
    last_gw: int,
) -> pd.DataFrame:
    """Return completed rows for an inclusive evaluation gameweek window."""
    if first_gw < 1 or last_gw < first_gw:
        raise PipelineError("gameweek window is invalid")
    rows = cast(
        pd.DataFrame,
        frame[
            (frame["season"] == season)
            & (frame["GW"] >= first_gw)
            & (frame["GW"] <= last_gw)
            & frame["total_points"].notna()
        ],
    )
    if rows.empty:
        raise PipelineError(
            f"no completed rows for {season} gameweeks {first_gw}-{last_gw}"
        )
    return rows


def train_from_history(
    history_dir: str | Path,
    artifact_path: str | Path,
    *,
    first_season: str = "2022-23",
    last_season: str = "2025-26",
    params: dict[str, Any] | None = None,
) -> TrainingResult:
    """Assemble features, train on the window and save the artifact."""
    frame, schema = build_feature_rows(load_history(history_dir))
    training = training_frame(
        frame,
        first_season=first_season,
        last_season=last_season,
    )
    return train_and_save(training, schema, artifact_path, params=params)


def backtest_from_history(
    history_dir: str | Path,
    artifact_path: str | Path,
    *,
    season: str,
    first_gw: int,
    last_gw: int,
    rules: PrototypeRules | None = None,
) -> BacktestSummary:
    """Run a walk-forward backtest on completed gameweeks."""
    frame, schema = build_feature_rows(load_history(history_dir))
    evaluation = evaluation_frame(
        frame,
        season=season,
        first_gw=first_gw,
        last_gw=last_gw,
    )
    predictions = predict_frame(artifact_path, evaluation, schema)
    resolved_rules = rules or PrototypeRules()

    results = []
    for gameweek in sorted(int(value) for value in evaluation["GW"].unique()):
        rows = evaluation[evaluation["GW"] == gameweek]
        names = list(rows["name"])
        if len(set(names)) != len(names):
            raise PipelineError(
                f"player names are not unique in {season} gameweek {gameweek}"
            )
        player_ids = {name: number for number, name in enumerate(names, start=1)}
        players = tuple(
            ActualPlayer(
                player_id=player_ids[name],
                name=name,
                position=str(position),
                actual_points=float(total_points),
            )
            for name, position, total_points in zip(
                rows["name"],
                rows["position"],
                rows["total_points"],
                strict=True,
            )
        )
        predicted_points = {
            player_ids[name]: float(value)
            for name, value in zip(
                rows["name"], predictions.loc[rows.index], strict=True
            )
        }
        actual_points = {
            player_ids[name]: float(value)
            for name, value in zip(rows["name"], rows["total_points"], strict=True)
        }
        results.append(
            backtest_gameweek(
                season=season,
                gameweek=gameweek,
                players=players,
                predicted_points=predicted_points,
                actual_points=actual_points,
                rules=resolved_rules,
            )
        )
    return summarise(tuple(results))

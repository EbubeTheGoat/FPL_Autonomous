"""Feature assembly shared by prototype training, inference and backtesting.

The definitions mirror the reviewed notebook's feature engineering, with two
deliberate prototype refinements recorded in ADR 007:

* double-gameweek rows are aggregated into one row per ``(name, season, GW)``
  before lag features are computed, so a player's second fixture in the same
  gameweek cannot leak into that gameweek's features; and
* the one-hot categories come from an explicit :class:`FeatureSchema` rather
  than from whichever teams happen to appear in a frame, so training and live
  inference always produce the same ordered feature matrix.

The current gameweek's statistics are never used as features. Every lag,
rolling and exponentially weighted feature is computed from strictly earlier
gameweeks for the same player name.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import cast

import numpy as np
import pandas as pd

ROLLBACK_COLUMNS: tuple[str, ...] = (
    "assists",
    "bonus",
    "bps",
    "clean_sheets",
    "creativity",
    "goals_conceded",
    "total_points",
    "goals_scored",
    "ict_index",
    "influence",
    "own_goals",
    "penalties_missed",
    "penalties_saved",
    "red_cards",
    "saves",
    "threat",
    "yellow_cards",
    "expected_assists",
    "expected_goal_involvements",
    "expected_goals",
    "expected_goals_conceded",
    "starts",
)

EWM_COLUMNS: tuple[str, ...] = (
    "total_points",
    "expected_goals",
    "expected_assists",
)

POSITIONS: tuple[str, ...] = ("DEF", "FWD", "GK", "MID")

# The official FPL API abbreviates goalkeeper as GKP; the historical dataset
# uses GK. Both map to the canonical domain code.
POSITION_ALIASES: dict[str, str] = {"GKP": "GK"}

# Historical vaastav seasons do not always use the current official club name.
TEAM_ALIASES: dict[str, str] = {"Ipswich": "Ipswich Town"}

# Union of every club that appears in the prototype history and in the live
# 2026/27 bootstrap payload, after applying TEAM_ALIASES. Keeping promoted
# clubs in the schema means live inference always has a column to write to.
CANONICAL_TEAMS: tuple[str, ...] = (
    "Arsenal",
    "Aston Villa",
    "Bournemouth",
    "Brentford",
    "Brighton",
    "Burnley",
    "Chelsea",
    "Coventry City",
    "Crystal Palace",
    "Everton",
    "Fulham",
    "Hull City",
    "Ipswich Town",
    "Leeds",
    "Leicester",
    "Liverpool",
    "Luton",
    "Man City",
    "Man Utd",
    "Newcastle",
    "Nott'm Forest",
    "Sheffield Utd",
    "Southampton",
    "Spurs",
    "Sunderland",
    "West Ham",
    "Wolves",
)

SOURCE_COLUMNS: tuple[str, ...] = (
    "name",
    "position",
    "team",
    "was_home",
    "GW",
    "season",
    "minutes",
    *ROLLBACK_COLUMNS,
)

_REQUIRED_SOURCE_COLUMNS = frozenset(SOURCE_COLUMNS)

_METADATA_COLUMNS: tuple[str, ...] = (
    "name",
    "season",
    "GW",
    "position",
    "team",
    "was_home",
    "minutes",
)


@dataclass(frozen=True)
class FeatureSchema:
    """The ordered one-hot categories and derived feature names."""

    teams: tuple[str, ...] = CANONICAL_TEAMS
    positions: tuple[str, ...] = POSITIONS
    was_home_values: tuple[bool, bool] = (False, True)

    def __post_init__(self) -> None:
        if not self.teams:
            raise ValueError("Feature schema must declare at least one team")
        if len(set(self.teams)) != len(self.teams):
            raise ValueError("Feature schema team names must be unique")
        if any(not team.strip() for team in self.teams):
            raise ValueError("Feature schema team names must not be blank")
        if not self.positions:
            raise ValueError("Feature schema must declare at least one position")
        if len(set(self.positions)) != len(self.positions):
            raise ValueError("Feature schema position names must be unique")
        if any(position not in POSITIONS for position in self.positions):
            raise ValueError("Feature schema contains an unknown position")
        if set(self.was_home_values) != {False, True}:
            raise ValueError("Feature schema must contain both home and away values")


def normalise_team(value: object) -> str:
    """Return the canonical club name for a historical or live team value."""
    text = str(value).strip()
    return TEAM_ALIASES.get(text, text)


def normalise_position(value: object) -> str:
    """Return the canonical position code for a historical or live value."""
    text = str(value).strip()
    return POSITION_ALIASES.get(text, text)


def _as_series(value: object) -> pd.Series:
    """Narrow a pandas result to a Series for static type checking."""
    return cast(pd.Series, value)


def feature_names(schema: FeatureSchema | None = None) -> tuple[str, ...]:
    """Return the ordered feature names for a schema.

    The order is fixed: lag/rolling features in rollback-column order, then the
    exponentially weighted features, then the per-90 value, then the one-hot
    position, team and home/away columns.
    """
    resolved = schema or FeatureSchema()
    names: list[str] = []
    for column in ROLLBACK_COLUMNS:
        names.extend(
            (
                f"{column}_l1",
                f"{column}_r3",
                f"{column}_r5",
                f"{column}_s3",
                f"{column}_s5",
            )
        )
    for column in EWM_COLUMNS:
        names.append(f"{column}_ewm")
    names.append("pts_per_90_r5")
    names.extend(f"position_{position}" for position in resolved.positions)
    names.extend(f"team_{team}" for team in resolved.teams)
    names.extend(f"was_home_{value}" for value in resolved.was_home_values)
    return tuple(names)


def _validate_source(frame: pd.DataFrame) -> None:
    missing = sorted(_REQUIRED_SOURCE_COLUMNS - set(frame.columns))
    if missing:
        raise ValueError(
            "Feature assembly is missing required column(s): " + ", ".join(missing)
        )


def _as_bool(series: pd.Series) -> pd.Series:
    return series.map(
        lambda value: (
            value if isinstance(value, bool) else str(value).strip().lower() == "true"
        )
    ).astype(bool)


def _aggregate_double_gameweeks(frame: pd.DataFrame) -> pd.DataFrame:
    """Sum a player's fixtures in the same gameweek into one row."""
    numeric_columns = [*ROLLBACK_COLUMNS, "minutes"]
    aggregation: dict[str, object] = {
        column: (lambda values: values.sum(min_count=1)) for column in numeric_columns
    }
    aggregation["was_home"] = "max"
    aggregation["team"] = "first"
    aggregation["position"] = "first"
    grouped = frame.groupby(
        ["name", "season", "GW"],
        as_index=False,
        sort=False,
    ).agg(aggregation)
    return cast(pd.DataFrame, grouped)


def _derived_features(frame: pd.DataFrame) -> pd.DataFrame:
    grouped = frame.groupby("name", sort=False)
    columns: dict[str, pd.Series] = {}
    for column in ROLLBACK_COLUMNS:
        source = _as_series(grouped[column])
        columns[f"{column}_l1"] = _as_series(source.shift(1))
        columns[f"{column}_r3"] = _as_series(
            source.transform(
                lambda values: values.shift(1).rolling(window=3, min_periods=1).mean()
            )
        )
        columns[f"{column}_r5"] = _as_series(
            source.transform(
                lambda values: values.shift(1).rolling(window=5, min_periods=1).mean()
            )
        )
        columns[f"{column}_s3"] = _as_series(
            source.transform(
                lambda values: values.shift(1).rolling(window=3, min_periods=1).sum()
            )
        )
        columns[f"{column}_s5"] = _as_series(
            source.transform(
                lambda values: values.shift(1).rolling(window=5, min_periods=1).sum()
            )
        )

    for column in EWM_COLUMNS:
        source = _as_series(grouped[column])
        columns[f"{column}_ewm"] = _as_series(
            source.transform(
                lambda values: values.shift(1).ewm(span=4, adjust=False).mean()
            )
        )

    minutes = _as_series(grouped["minutes"])
    points = _as_series(grouped["total_points"])
    minutes_sum_5 = _as_series(
        minutes.transform(
            lambda values: values.shift(1).rolling(window=5, min_periods=1).sum()
        )
    )
    points_sum_5 = _as_series(
        points.transform(
            lambda values: values.shift(1).rolling(window=5, min_periods=1).sum()
        )
    )
    columns["pts_per_90_r5"] = pd.Series(
        np.where(
            minutes_sum_5 > 0,
            (points_sum_5 / minutes_sum_5) * 90.0,
            0.0,
        ),
        index=frame.index,
    )
    return pd.DataFrame(columns, index=frame.index)


def _one_hot_features(frame: pd.DataFrame, schema: FeatureSchema) -> pd.DataFrame:
    columns: dict[str, pd.Series] = {}
    positions = _as_series(frame["position"])
    teams = _as_series(frame["team"])
    was_home = _as_series(frame["was_home"])
    for position in schema.positions:
        columns[f"position_{position}"] = _as_series(
            (positions == position).astype("int64")
        )
    for team in schema.teams:
        columns[f"team_{team}"] = _as_series((teams == team).astype("int64"))
    for value in schema.was_home_values:
        columns[f"was_home_{value}"] = _as_series((was_home == value).astype("int64"))
    return pd.DataFrame(columns, index=frame.index)


def build_feature_rows(
    raw: pd.DataFrame,
    schema: FeatureSchema | None = None,
) -> tuple[pd.DataFrame, FeatureSchema]:
    """Return feature rows and the schema used to build them.

    ``raw`` must contain the canonical source columns. The returned frame keeps
    the metadata columns, the derived features and the ``total_points`` target;
    :func:`feature_names` lists exactly the model input columns.
    """
    if not isinstance(raw, pd.DataFrame):
        raise TypeError("raw must be a pandas DataFrame")
    _validate_source(raw)
    resolved = schema or FeatureSchema()

    frame = raw.loc[:, list(SOURCE_COLUMNS)].copy()
    frame["team"] = _as_series(frame["team"]).map(normalise_team)
    frame["position"] = _as_series(frame["position"]).map(normalise_position)
    frame["was_home"] = _as_bool(_as_series(frame["was_home"]))
    gameweek = _as_series(pd.to_numeric(_as_series(frame["GW"]), errors="coerce"))
    frame["GW"] = gameweek
    frame = cast(pd.DataFrame, frame[gameweek.notna()]).copy()
    frame["GW"] = _as_series(frame["GW"]).astype("int64")

    # Match the reviewed notebook: assistant-manager rows and seasons without
    # expected-assist data are excluded.
    frame = cast(
        pd.DataFrame,
        frame[_as_series(frame["position"]).isin(resolved.positions)],
    )
    frame = cast(
        pd.DataFrame,
        frame[_as_series(frame["expected_assists"]).notna()],
    )

    frame = frame.sort_values(
        ["name", "season", "GW"],
        kind="mergesort",
    ).reset_index(drop=True)
    frame = _aggregate_double_gameweeks(frame)
    frame = frame.sort_values(
        ["name", "season", "GW"],
        kind="mergesort",
    ).reset_index(drop=True)

    for column in [*ROLLBACK_COLUMNS, "minutes"]:
        values = pd.to_numeric(_as_series(frame[column]), errors="coerce")
        frame[column] = _as_series(values).astype("float64")

    derived = _derived_features(frame)
    one_hot = _one_hot_features(frame, resolved)
    frame = pd.concat([frame, derived, one_hot], axis=1)

    feature_columns = list(feature_names(resolved))
    metadata_columns = list(_METADATA_COLUMNS)
    ordered = metadata_columns + feature_columns + ["total_points"]
    return frame.loc[:, ordered], resolved


def ordered_feature_frame(
    frame: pd.DataFrame,
    schema: FeatureSchema,
) -> pd.DataFrame:
    """Select and zero-fill exactly the model input columns in schema order."""
    columns = list(feature_names(schema))
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError("Feature frame is missing column(s): " + ", ".join(missing))
    return frame.loc[:, columns].fillna(0.0).astype("float64")

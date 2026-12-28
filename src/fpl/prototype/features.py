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

# Opponent/context features are known before the target gameweek and are not
# rolled/lagged (they describe the upcoming fixture, not past player output).
# Values come from verified FPL bootstrap/fixture data (live) or are derived
# from recorded match scores (history). Missing values default to 0.0 so older
# history files without opponent columns remain loadable.
CONTEXT_COLUMNS: tuple[str, ...] = (
    "opponent_strength",
    "opponent_strength_attack",
    "opponent_strength_defence",
    "opponent_goals_scored",
    "opponent_goals_conceded",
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

# Optional per-row context columns (opponent strength/stats). They are kept
# out of the strict source requirement so older/partial history files still
# load; missing values are filled with 0.0 during assembly.
OPTIONAL_CONTEXT_COLUMNS: tuple[str, ...] = CONTEXT_COLUMNS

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


def feature_names(
    schema: FeatureSchema | None = None,
    *,
    include_context: bool = True,
) -> tuple[str, ...]:
    """Return the ordered feature names for a schema.

    The order is fixed: lag/rolling features in rollback-column order, then the
    exponentially weighted features, then the per-90 value, then opponent/context
    features (known for the target fixture), then one-hot position, team and
    home/away columns.

    ``include_context`` exists for backward compatibility with model artifacts
    trained before opponent-context features were added.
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
    if include_context:
        names.extend(CONTEXT_COLUMNS)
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
    # Context describes the upcoming/opponent fixture; for a DGW keep the first
    # (consistent with the existing was_home='max' simplification).
    for column in CONTEXT_COLUMNS:
        aggregation[column] = "first"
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


def _team_match_rows(frame: pd.DataFrame) -> pd.DataFrame:
    """Return one row per (season, team, GW) with goals for/against when known."""
    needed = {"season", "team", "GW", "was_home", "team_h_score", "team_a_score"}
    if not needed.issubset({str(column) for column in frame.columns}):
        return pd.DataFrame(
            columns=["season", "team", "GW", "goals_for", "goals_against"]
        )
    work = frame.loc[
        :, ["season", "team", "GW", "was_home", "team_h_score", "team_a_score"]
    ].copy()
    work["team"] = _as_series(work["team"]).map(normalise_team)
    work["GW"] = pd.to_numeric(_as_series(work["GW"]), errors="coerce")
    work = work.dropna(subset=["GW"])
    work["GW"] = _as_series(work["GW"]).astype("int64")
    work["team_h_score"] = pd.to_numeric(
        _as_series(work["team_h_score"]), errors="coerce"
    )
    work["team_a_score"] = pd.to_numeric(
        _as_series(work["team_a_score"]), errors="coerce"
    )
    # one record per team match
    work = work.drop_duplicates(subset=["season", "team", "GW"])
    home = _as_bool(_as_series(work["was_home"]))
    goals_for = pd.Series(
        np.where(home, work["team_h_score"], work["team_a_score"]),
        index=work.index,
        dtype="float64",
    )
    goals_against = pd.Series(
        np.where(home, work["team_a_score"], work["team_h_score"]),
        index=work.index,
        dtype="float64",
    )
    out = work.loc[:, ["season", "team", "GW"]].copy()
    out["goals_for"] = goals_for
    out["goals_against"] = goals_against
    out = out.dropna(subset=["goals_for", "goals_against"])
    return out.reset_index(drop=True)


def _opponent_name_map(matches: pd.DataFrame) -> pd.DataFrame:
    """Map each (season, team, GW) to opponent team name using match scores."""
    if matches.empty:
        return pd.DataFrame(columns=["season", "team", "GW", "opponent_team_name"])
    # Build home/away rows
    # We don't have was_home here, but we can infer by pairing teams in same season/GW
    # with complementary goals (A for == B against and A against == B for).
    rows: list[dict[str, object]] = []
    for group_key, grp in matches.groupby(["season", "GW"], sort=False):
        season, gw = cast("tuple[str, int]", group_key)
        g = grp.reset_index(drop=True)
        used: set[int] = set()
        for i in range(len(g)):
            if i in used:
                continue
            for j in range(i + 1, len(g)):
                if j in used:
                    continue
                if (
                    g.loc[i, "goals_for"] == g.loc[j, "goals_against"]
                    and g.loc[i, "goals_against"] == g.loc[j, "goals_for"]
                ):
                    ti = str(g.loc[i, "team"])
                    tj = str(g.loc[j, "team"])
                    rows.append(
                        {
                            "season": season,
                            "team": ti,
                            "GW": int(gw),
                            "opponent_team_name": tj,
                        }
                    )
                    rows.append(
                        {
                            "season": season,
                            "team": tj,
                            "GW": int(gw),
                            "opponent_team_name": ti,
                        }
                    )
                    used.add(i)
                    used.add(j)
                    break
    return pd.DataFrame(rows, columns=["season", "team", "GW", "opponent_team_name"])


def enrich_opponent_context(raw: pd.DataFrame) -> pd.DataFrame:
    """Add opponent strength/goals context columns when they can be derived.

    Uses only pre-gameweek information (rolling averages shifted by 1 GW) so
    the current gameweek's result never leaks into its own features. When the
    required columns are unavailable (e.g. older history without scores), the
    context columns are left as 0.0.
    """
    if not isinstance(raw, pd.DataFrame):
        return raw
    frame = raw.copy()
    for column in CONTEXT_COLUMNS:
        if column not in frame.columns:
            frame[column] = 0.0

    matches = _team_match_rows(frame)
    if matches.empty:
        return frame

    # Pre-game team averages (no leakage): shift(1) then expanding mean.
    matches = matches.sort_values(["season", "team", "GW"], kind="mergesort")
    grp = matches.groupby(["season", "team"], sort=False)
    matches["team_goals_scored_pg"] = grp["goals_for"].transform(
        lambda s: s.shift(1).expanding(min_periods=1).mean()
    )
    matches["team_goals_conceded_pg"] = grp["goals_against"].transform(
        lambda s: s.shift(1).expanding(min_periods=1).mean()
    )
    team_stats = matches.loc[
        :, ["season", "team", "GW", "team_goals_scored_pg", "team_goals_conceded_pg"]
    ]

    opp_map = _opponent_name_map(
        matches.loc[:, ["season", "team", "GW", "goals_for", "goals_against"]]
    )
    if opp_map.empty:
        # Can't identify opponent; still no leakage-safe opponent stats.
        return frame

    # Attach opponent name to each row
    frame["_team_norm"] = _as_series(frame["team"]).map(normalise_team)
    frame["_gw_num"] = pd.to_numeric(_as_series(frame["GW"]), errors="coerce")
    opp_map = opp_map.rename(columns={"team": "_team_norm", "GW": "_gw_num"})
    merged = frame.merge(opp_map, on=["season", "_team_norm", "_gw_num"], how="left")

    # Attach opponent's pre-game averages
    opp_stats = team_stats.rename(
        columns={
            "team": "opponent_team_name",
            "GW": "_gw_num",
            "team_goals_scored_pg": "_opp_gs_pg",
            "team_goals_conceded_pg": "_opp_gc_pg",
        }
    )
    merged = merged.merge(
        opp_stats[
            ["season", "opponent_team_name", "_gw_num", "_opp_gs_pg", "_opp_gc_pg"]
        ],
        on=["season", "opponent_team_name", "_gw_num"],
        how="left",
    )

    # Fill context columns only where we computed a value; keep existing non-zero.
    for dst, src in (
        ("opponent_goals_scored", "_opp_gs_pg"),
        ("opponent_goals_conceded", "_opp_gc_pg"),
    ):
        computed = _as_series(pd.to_numeric(_as_series(merged[src]), errors="coerce"))
        existing = _as_series(
            pd.to_numeric(_as_series(merged[dst]), errors="coerce")
        ).fillna(0.0)
        # prefer computed when available
        merged[dst] = np.where(computed.notna(), computed, existing)

    # Strength proxy from opponent pre-game averages (available for history too).
    # Higher attack/overall when opponent scores more; higher defensive strength
    # when opponent concedes fewer. This is a deterministic, verified-stat-derived
    # proxy (not FPL's proprietary rating) so it works for training history.
    gs = _as_series(
        pd.to_numeric(_as_series(merged["opponent_goals_scored"]), errors="coerce")
    ).fillna(0.0)
    gc = _as_series(
        pd.to_numeric(_as_series(merged["opponent_goals_conceded"]), errors="coerce")
    ).fillna(0.0)
    # only derive proxy where we actually have opponent goal data
    has = (gs > 0) | (gc > 0)
    existing_att = _as_series(
        pd.to_numeric(_as_series(merged["opponent_strength_attack"]), errors="coerce")
    ).fillna(0.0)
    existing_def = _as_series(
        pd.to_numeric(_as_series(merged["opponent_strength_defence"]), errors="coerce")
    ).fillna(0.0)
    existing_ovr = _as_series(
        pd.to_numeric(_as_series(merged["opponent_strength"]), errors="coerce")
    ).fillna(0.0)
    proxy_att = (gs * 100.0).clip(lower=0.0)
    proxy_def = (gc * 100.0).clip(lower=0.0)
    proxy_ovr = ((gs + gc) * 50.0).clip(lower=0.0)
    merged["opponent_strength_attack"] = np.where(
        has & (existing_att == 0.0), proxy_att, existing_att
    )
    merged["opponent_strength_defence"] = np.where(
        has & (existing_def == 0.0), proxy_def, existing_def
    )
    merged["opponent_strength"] = np.where(
        has & (existing_ovr == 0.0), proxy_ovr, existing_ovr
    )

    merged = merged.drop(
        columns=[
            "_team_norm",
            "_gw_num",
            "opponent_team_name",
            "_opp_gs_pg",
            "_opp_gc_pg",
        ],
        errors="ignore",
    )
    return merged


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

    enriched = enrich_opponent_context(raw)
    frame = enriched.loc[:, list(SOURCE_COLUMNS)].copy()
    for column in CONTEXT_COLUMNS:
        if column in enriched.columns:
            frame[column] = enriched[column]
        else:
            frame[column] = 0.0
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

    for column in [*ROLLBACK_COLUMNS, "minutes", *CONTEXT_COLUMNS]:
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

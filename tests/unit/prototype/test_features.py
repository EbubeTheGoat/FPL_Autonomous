from __future__ import annotations

import pandas as pd
import pytest

from fpl.prototype.features import (
    CANONICAL_TEAMS,
    FeatureSchema,
    build_feature_rows,
    feature_names,
    normalise_position,
    normalise_team,
)

SOURCE_COLUMNS = [
    "name",
    "position",
    "team",
    "was_home",
    "GW",
    "season",
    "minutes",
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
]


def _row(
    name: str,
    gw: int,
    points: float,
    *,
    minutes: float = 90,
    team: str = "Arsenal",
    position: str = "MID",
    was_home: bool = True,
    season: str = "2025-26",
    expected_assists: float = 0.2,
) -> dict[str, object]:
    row: dict[str, object] = {column: 0.0 for column in SOURCE_COLUMNS}
    row.update(
        {
            "name": name,
            "position": position,
            "team": team,
            "was_home": was_home,
            "GW": gw,
            "season": season,
            "minutes": minutes,
            "total_points": points,
            "expected_assists": expected_assists,
        }
    )
    return row


def _schema() -> FeatureSchema:
    return FeatureSchema(
        teams=("Arsenal", "Chelsea"),
        positions=("DEF", "FWD", "GK", "MID"),
        was_home_values=(False, True),
    )


def test_normalise_team_aliases_ipswich_and_keeps_known_names() -> None:
    assert normalise_team("Ipswich") == "Ipswich Town"
    assert normalise_team("Ipswich Town") == "Ipswich Town"
    assert normalise_team("Man Utd") == "Man Utd"
    assert normalise_team("  Arsenal  ") == "Arsenal"


def test_normalise_position_maps_official_goalkeeper_code() -> None:
    assert normalise_position("GKP") == "GK"
    assert normalise_position("DEF") == "DEF"
    assert normalise_position("MID") == "MID"
    assert normalise_position("FWD") == "FWD"
    assert normalise_position("AM") == "AM"


def test_canonical_teams_include_every_known_season_team() -> None:
    assert "Ipswich Town" in CANONICAL_TEAMS
    assert "Ipswich" not in CANONICAL_TEAMS
    assert "Coventry City" in CANONICAL_TEAMS
    assert "Hull City" in CANONICAL_TEAMS
    assert len(CANONICAL_TEAMS) == len(set(CANONICAL_TEAMS))


def test_feature_schema_is_deterministic_and_excludes_target() -> None:
    schema = _schema()
    names = feature_names(schema)
    assert "total_points" not in names
    assert "name" not in names
    assert "GW" not in names
    assert "season" not in names
    assert "pts_per_90_r5" in names
    assert "team_Arsenal" in names
    assert "team_Chelsea" in names
    assert "position_GK" in names
    assert "was_home_True" in names
    assert names.count("total_points_r5") == 1
    assert len(names) == len(set(names))


def test_build_aggregates_double_gameweek_and_computes_lags() -> None:
    rows = [
        _row("Alice", 1, 10),
        _row("Alice", 2, 20),
        _row("Alice", 3, 30),
        # Bob plays twice in GW2: a double gameweek that must be summed.
        _row("Bob", 1, 2),
        _row("Bob", 2, 5, minutes=60),
        _row("Bob", 2, 7, minutes=30, was_home=False),
        _row("Bob", 3, 4),
    ]
    frame, schema = build_feature_rows(pd.DataFrame(rows), _schema())

    bob_gw2 = frame[(frame["name"] == "Bob") & (frame["GW"] == 2)].iloc[0]
    assert bob_gw2["total_points"] == 12
    assert bob_gw2["minutes"] == 90

    alice = frame[frame["name"] == "Alice"].reset_index(drop=True)
    assert alice.loc[1, "total_points_l1"] == 10
    assert alice.loc[1, "total_points_r3"] == 10
    assert alice.loc[1, "total_points_s5"] == 10
    assert alice.loc[1, "total_points_ewm"] == 10

    assert alice.loc[2, "total_points_l1"] == 20
    assert alice.loc[2, "total_points_r3"] == 15
    assert alice.loc[2, "total_points_r5"] == 15
    assert alice.loc[2, "total_points_s3"] == 30
    assert alice.loc[2, "total_points_s5"] == 30
    assert alice.loc[2, "total_points_ewm"] == pytest.approx(14.0)
    assert alice.loc[2, "pts_per_90_r5"] == pytest.approx(15.0)


def test_build_uses_only_prior_gameweeks_for_the_target_row() -> None:
    rows = [
        _row("Alice", 1, 10),
        _row("Alice", 2, 20),
        # A target GW3 placeholder carries no current-gameweek statistics.
        _row("Alice", 3, 0, minutes=0, expected_assists=0.0),
    ]
    frame, _ = build_feature_rows(pd.DataFrame(rows), _schema())
    target = frame[(frame["name"] == "Alice") & (frame["GW"] == 3)].iloc[0]
    assert target["total_points_l1"] == 20
    assert target["total_points_r3"] == 15
    assert target["total_points_ewm"] == pytest.approx(14.0)


def test_build_creates_one_hot_columns_from_the_schema_only() -> None:
    rows = [
        _row("Alice", 1, 10, team="Ipswich", position="GKP", was_home=False),
    ]
    frame, schema = build_feature_rows(pd.DataFrame(rows), _schema())
    row = frame.iloc[0]
    assert "team_Ipswich" not in frame.columns
    assert row["team_Arsenal"] == 0
    assert row["team_Chelsea"] == 0
    assert row["position_GK"] == 1
    assert row["position_MID"] == 0
    assert row["was_home_False"] == 1
    assert row["was_home_True"] == 0
    assert schema == _schema()


def test_build_drops_assistant_manager_and_missing_expected_assists() -> None:
    rows = [
        _row("Alice", 1, 10),
        _row("Manager", 1, 4, position="AM"),
        _row("Bob", 1, 3, expected_assists=float("nan")),
    ]
    frame, _ = build_feature_rows(pd.DataFrame(rows), _schema())
    assert set(frame["name"]) == {"Alice"}


def test_build_does_not_mutate_the_input_frame() -> None:
    raw = pd.DataFrame([_row("Alice", 1, 10), _row("Alice", 2, 20)])
    original = raw.copy(deep=True)
    build_feature_rows(raw, _schema())
    pd.testing.assert_frame_equal(raw, original)


def test_build_requires_the_target_gameweek_and_prior_rows() -> None:
    rows = [_row("Alice", 1, 10)]
    frame, _ = build_feature_rows(pd.DataFrame(rows), _schema())
    assert pd.isna(frame.loc[0, "total_points_l1"])


def test_build_rejects_missing_source_columns() -> None:
    raw = pd.DataFrame([{"name": "Alice", "GW": 1}])
    with pytest.raises(ValueError, match="missing required column"):
        build_feature_rows(raw, _schema())


def test_build_is_immutable_with_respect_to_schema_team_order() -> None:
    rows = [_row("Alice", 1, 10, team="Chelsea")]
    frame, schema = build_feature_rows(pd.DataFrame(rows), _schema())
    assert schema.teams == _schema().teams
    assert list(frame.columns).index("team_Arsenal") < list(frame.columns).index(
        "team_Chelsea"
    )

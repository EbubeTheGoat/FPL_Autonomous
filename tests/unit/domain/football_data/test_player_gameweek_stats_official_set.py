from __future__ import annotations

from dataclasses import fields
from decimal import Decimal
from uuid import uuid4

import pytest

from fpl.domain.football_data import (
    InvalidPlayerGameweekStats,
    PlayerGameweekStats,
)

OFFICIAL_PERFORMANCE_FIELDS = {
    "id",
    "player_season_id",
    "gameweek_id",
    "total_points",
    "minutes_played",
    "goals",
    "assists",
    "clean_sheets",
    "goals_conceded",
    "own_goals",
    "penalties_saved",
    "penalties_missed",
    "yellow_cards",
    "red_cards",
    "saves",
    "bonus",
    "bps",
    "influence",
    "creativity",
    "threat",
    "ict_index",
    "starts",
    "expected_goals",
    "expected_assists",
    "expected_goal_involvements",
    "expected_goals_conceded",
    "defensive_contribution",
}

NON_NEGATIVE_COUNT_FIELDS = (
    "minutes_played",
    "goals",
    "assists",
    "clean_sheets",
    "goals_conceded",
    "own_goals",
    "penalties_saved",
    "penalties_missed",
    "yellow_cards",
    "red_cards",
    "saves",
    "bonus",
    "starts",
    "defensive_contribution",
)

NON_NEGATIVE_DECIMAL_FIELDS = (
    "expected_goals",
    "expected_assists",
    "expected_goal_involvements",
    "expected_goals_conceded",
)

SIGNED_DECIMAL_FIELDS = (
    "influence",
    "creativity",
    "threat",
    "ict_index",
)


def make_stats(**overrides: object) -> PlayerGameweekStats:
    values: dict[str, object] = {
        "id": uuid4(),
        "player_season_id": uuid4(),
        "gameweek_id": uuid4(),
        "minutes_played": 90,
        "goals": 1,
        "assists": 0,
        "expected_goals": Decimal("0.7"),
        "expected_assists": Decimal("0.2"),
    }
    values.update(overrides)
    return PlayerGameweekStats(**values)  # type: ignore[arg-type]


def test_models_the_complete_official_performance_set() -> None:
    assert {field.name for field in fields(PlayerGameweekStats)} == (
        OFFICIAL_PERFORMANCE_FIELDS
    )


def test_omitted_official_fields_default_to_zero_for_compatibility() -> None:
    stats = make_stats()

    assert stats.total_points == 0
    assert stats.clean_sheets == 0
    assert stats.goals_conceded == 0
    assert stats.own_goals == 0
    assert stats.penalties_saved == 0
    assert stats.penalties_missed == 0
    assert stats.yellow_cards == 0
    assert stats.red_cards == 0
    assert stats.saves == 0
    assert stats.bonus == 0
    assert stats.bps == 0
    assert stats.influence == Decimal("0")
    assert stats.creativity == Decimal("0")
    assert stats.threat == Decimal("0")
    assert stats.ict_index == Decimal("0")
    assert stats.starts == 0
    assert stats.expected_goal_involvements == Decimal("0")
    assert stats.expected_goals_conceded == Decimal("0")
    assert stats.defensive_contribution == 0


def test_stores_every_official_performance_value() -> None:
    stats = make_stats(
        total_points=14,
        clean_sheets=1,
        goals_conceded=0,
        own_goals=0,
        penalties_saved=1,
        penalties_missed=0,
        yellow_cards=1,
        red_cards=0,
        saves=3,
        bonus=2,
        bps=34,
        influence=Decimal("42.6"),
        creativity=Decimal("18.4"),
        threat=Decimal("55.1"),
        ict_index=Decimal("11.6"),
        starts=1,
        expected_goal_involvements=Decimal("1.3"),
        expected_goals_conceded=Decimal("0.8"),
        defensive_contribution=12,
    )

    assert stats.total_points == 14
    assert stats.clean_sheets == 1
    assert stats.goals_conceded == 0
    assert stats.own_goals == 0
    assert stats.penalties_saved == 1
    assert stats.penalties_missed == 0
    assert stats.yellow_cards == 1
    assert stats.red_cards == 0
    assert stats.saves == 3
    assert stats.bonus == 2
    assert stats.bps == 34
    assert stats.influence == Decimal("42.6")
    assert stats.creativity == Decimal("18.4")
    assert stats.threat == Decimal("55.1")
    assert stats.ict_index == Decimal("11.6")
    assert stats.starts == 1
    assert stats.expected_goal_involvements == Decimal("1.3")
    assert stats.expected_goals_conceded == Decimal("0.8")
    assert stats.defensive_contribution == 12


@pytest.mark.parametrize("field", NON_NEGATIVE_COUNT_FIELDS)
def test_count_fields_must_not_be_negative(field: str) -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(**{field: -1})


@pytest.mark.parametrize("field", NON_NEGATIVE_COUNT_FIELDS)
def test_count_fields_must_be_integers(field: str) -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(**{field: 1.5})


@pytest.mark.parametrize("field", NON_NEGATIVE_COUNT_FIELDS)
def test_count_fields_reject_booleans(field: str) -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(**{field: True})


@pytest.mark.parametrize("field", NON_NEGATIVE_DECIMAL_FIELDS)
def test_expected_value_fields_must_not_be_negative(field: str) -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(**{field: Decimal("-0.1")})


@pytest.mark.parametrize(
    "field",
    (*NON_NEGATIVE_DECIMAL_FIELDS, *SIGNED_DECIMAL_FIELDS),
)
def test_decimal_fields_must_be_finite(field: str) -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(**{field: Decimal("NaN")})

    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(**{field: Decimal("Infinity")})


@pytest.mark.parametrize("field", SIGNED_DECIMAL_FIELDS)
def test_ict_fields_may_be_negative(field: str) -> None:
    stats = make_stats(**{field: Decimal("-1.5")})

    assert getattr(stats, field) == Decimal("-1.5")


@pytest.mark.parametrize("field", ["total_points", "bps"])
def test_score_fields_may_be_negative(field: str) -> None:
    stats = make_stats(**{field: -1})

    assert getattr(stats, field) == -1

from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from fpl.domain.football_data import (
    InvalidPlayerGameweekStats,
    PlayerGameweekStats,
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


def test_stats_belong_to_one_player_season_and_one_gameweek() -> None:
    player_season_id = uuid4()
    gameweek_id = uuid4()

    stats = make_stats(
        player_season_id=player_season_id,
        gameweek_id=gameweek_id,
    )

    assert stats.player_season_id == player_season_id
    assert stats.gameweek_id == gameweek_id
    assert stats.minutes_played == 90
    assert stats.goals == 1
    assert stats.assists == 0
    assert stats.expected_goals == Decimal("0.7")
    assert stats.expected_assists == Decimal("0.2")


def test_stats_key_identifies_one_player_season_and_gameweek() -> None:
    player_season_id = uuid4()
    gameweek_id = uuid4()
    stats = make_stats(
        player_season_id=player_season_id,
        gameweek_id=gameweek_id,
    )

    assert stats.key == (player_season_id, gameweek_id)


def test_minutes_from_a_double_gameweek_may_exceed_ninety() -> None:
    stats = make_stats(minutes_played=180)

    assert stats.minutes_played == 180


@pytest.mark.parametrize(
    "field",
    ["minutes_played", "goals", "assists"],
)
def test_counts_must_not_be_negative(field: str) -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(**{field: -1})


def test_expected_goals_must_be_finite() -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(expected_goals=Decimal("Infinity"))


def test_expected_assists_must_not_be_negative() -> None:
    with pytest.raises(InvalidPlayerGameweekStats):
        make_stats(expected_assists=Decimal("-0.1"))

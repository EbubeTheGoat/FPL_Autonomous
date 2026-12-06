from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from fpl.domain.football_data import PlayerSeason, Position
from fpl.domain.predictions import InvalidPrediction, PlayerPrediction


def make_player_season(**overrides: object) -> PlayerSeason:
    values: dict[str, object] = {
        "id": uuid4(),
        "player_id": uuid4(),
        "season_id": uuid4(),
        "club_id": uuid4(),
        "position": Position.MIDFIELDER,
        "price": Decimal("7.5"),
    }
    values.update(overrides)
    return PlayerSeason(**values)  # type: ignore[arg-type]


def test_player_identity_is_derived_from_the_player_season() -> None:
    player_season = make_player_season()
    prediction = PlayerPrediction(
        player_season_id=player_season.id,
        gameweek_id=uuid4(),
        predicted_points=4.5,
    )

    assert prediction.resolve_player_id(player_season) == player_season.player_id


def test_a_mismatched_player_season_cannot_supply_player_identity() -> None:
    prediction = PlayerPrediction(
        player_season_id=uuid4(),
        gameweek_id=uuid4(),
        predicted_points=4.5,
    )
    other_player_season = make_player_season()

    with pytest.raises(InvalidPrediction):
        prediction.resolve_player_id(other_player_season)


def test_player_identity_remains_stable_after_a_season_specific_change() -> None:
    player_season = make_player_season()
    prediction = PlayerPrediction(
        player_season_id=player_season.id,
        gameweek_id=uuid4(),
        predicted_points=2.0,
    )

    updated = player_season.change_price(
        Decimal("7.6"),
        datetime(2026, 10, 1, 12, 0, tzinfo=UTC),
    )

    assert prediction.resolve_player_id(updated) == player_season.player_id

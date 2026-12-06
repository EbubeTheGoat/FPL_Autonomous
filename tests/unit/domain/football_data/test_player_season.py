from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from fpl.domain.football_data import (
    InvalidPlayerSeason,
    PlayerSeason,
    Position,
)


def change_time() -> datetime:
    return datetime(2026, 10, 1, 12, 0, tzinfo=UTC)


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


def test_player_season_belongs_to_one_player_and_one_season() -> None:
    player_id = uuid4()
    season_id = uuid4()
    club_id = uuid4()

    player_season = make_player_season(
        player_id=player_id,
        season_id=season_id,
        club_id=club_id,
    )

    assert player_season.player_id == player_id
    assert player_season.season_id == season_id
    assert player_season.club_id == club_id
    assert player_season.position is Position.MIDFIELDER
    assert player_season.price == Decimal("7.5")
    assert player_season.changes == ()


def test_player_season_price_must_not_be_negative() -> None:
    with pytest.raises(InvalidPlayerSeason):
        make_player_season(price=Decimal("-0.1"))


def test_player_season_price_must_be_finite() -> None:
    with pytest.raises(InvalidPlayerSeason):
        make_player_season(price=Decimal("NaN"))


def test_player_season_price_change_updates_the_season_and_preserves_history() -> None:
    original = make_player_season(price=Decimal("7.5"))
    changed = original.change_price(Decimal("7.6"), change_time())

    assert changed.id == original.id
    assert changed.player_id == original.player_id
    assert changed.season_id == original.season_id
    assert original.price == Decimal("7.5")
    assert changed.price == Decimal("7.6")
    assert len(changed.changes) == 1
    assert changed.changes[0].previous_price == Decimal("7.5")
    assert changed.changes[0].new_price == Decimal("7.6")
    assert changed.changes[0].changed_at == change_time()


def test_player_season_club_change_preserves_previous_club() -> None:
    original = make_player_season()
    new_club_id = uuid4()

    changed = original.change_club(new_club_id, change_time())

    assert changed.club_id == new_club_id
    assert original.club_id != new_club_id
    assert changed.changes[0].previous_club_id == original.club_id
    assert changed.changes[0].new_club_id == new_club_id


def test_player_season_position_change_preserves_previous_position() -> None:
    original = make_player_season(position=Position.MIDFIELDER)

    changed = original.change_position(Position.FORWARD, change_time())

    assert changed.position is Position.FORWARD
    assert original.position is Position.MIDFIELDER
    assert changed.changes[0].previous_position is Position.MIDFIELDER
    assert changed.changes[0].new_position is Position.FORWARD


def test_player_season_change_requires_a_timezone_aware_timestamp() -> None:
    original = make_player_season()

    with pytest.raises(InvalidPlayerSeason):
        original.change_price(
            Decimal("7.6"),
            datetime(2026, 10, 1, 12, 0),
        )


def test_player_season_changes_accumulate_in_order() -> None:
    original = make_player_season(price=Decimal("7.5"))

    first = original.change_price(Decimal("7.6"), change_time())
    second = first.change_club(uuid4(), change_time())

    assert len(second.changes) == 2
    assert second.changes[0].new_price == Decimal("7.6")
    assert second.changes[1].previous_price == Decimal("7.6")

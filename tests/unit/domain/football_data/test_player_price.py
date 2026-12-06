from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import pytest

from fpl.domain.football_data import (
    InvalidPlayerSeason,
    PlayerSeason,
    Position,
    price_from_api_now_cost,
    price_to_api_now_cost,
)


def make_player_season(price: Decimal = Decimal("7.5")) -> PlayerSeason:
    return PlayerSeason(
        id=uuid4(),
        player_id=uuid4(),
        season_id=uuid4(),
        club_id=uuid4(),
        position=Position.MIDFIELDER,
        price=price,
    )


def test_price_from_api_now_cost_converts_tenths_to_millions() -> None:
    assert price_from_api_now_cost(75) == Decimal("7.5")
    assert price_from_api_now_cost(40) == Decimal("4.0")
    assert price_from_api_now_cost(1) == Decimal("0.1")


def test_price_from_api_now_cost_is_quantised_to_one_decimal_place() -> None:
    price = price_from_api_now_cost(40)

    assert price.as_tuple().exponent == -1


@pytest.mark.parametrize("value", [True, False, 75.0, "75", None])
def test_price_from_api_now_cost_rejects_non_integers(value: object) -> None:
    with pytest.raises(InvalidPlayerSeason):
        price_from_api_now_cost(value)  # type: ignore[arg-type]


@pytest.mark.parametrize("value", [0, -1, -75])
def test_price_from_api_now_cost_rejects_non_positive_costs(value: int) -> None:
    with pytest.raises(InvalidPlayerSeason):
        price_from_api_now_cost(value)


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        (Decimal("7.5"), 75),
        (Decimal("7.50"), 75),
        (Decimal("7"), 70),
        (Decimal("0.1"), 1),
    ],
)
def test_price_to_api_now_cost_converts_exact_tenths(
    price: Decimal, expected: int
) -> None:
    assert price_to_api_now_cost(price) == expected


@pytest.mark.parametrize("value", [7.5, 7, "7.5", None, True])
def test_price_to_api_now_cost_rejects_non_decimal_values(value: object) -> None:
    with pytest.raises(InvalidPlayerSeason):
        price_to_api_now_cost(value)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "price",
    [
        Decimal("0"),
        Decimal("-0.1"),
        Decimal("0.05"),
        Decimal("7.55"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ],
)
def test_price_to_api_now_cost_rejects_invalid_prices(price: Decimal) -> None:
    with pytest.raises(InvalidPlayerSeason):
        price_to_api_now_cost(price)


@pytest.mark.parametrize(
    "price",
    [
        Decimal("0.1"),
        Decimal("4.0"),
        Decimal("7.5"),
        Decimal("7.6"),
        Decimal("15.0"),
    ],
)
def test_api_price_round_trip_preserves_exact_tenths(price: Decimal) -> None:
    assert price_from_api_now_cost(price_to_api_now_cost(price)) == price


def test_player_season_normalises_price_to_one_decimal_place() -> None:
    player_season = make_player_season(price=Decimal("7"))

    assert player_season.price == Decimal("7.0")
    assert player_season.price.as_tuple().exponent == -1


@pytest.mark.parametrize(
    "price",
    [
        Decimal("0"),
        Decimal("-0.1"),
        Decimal("0.05"),
        Decimal("7.55"),
        Decimal("NaN"),
        Decimal("Infinity"),
    ],
)
def test_player_season_rejects_invalid_prices(price: Decimal) -> None:
    with pytest.raises(InvalidPlayerSeason):
        make_player_season(price=price)


def test_player_season_change_price_rejects_invalid_prices_without_mutating() -> None:
    original = make_player_season(price=Decimal("7.5"))

    with pytest.raises(InvalidPlayerSeason):
        original.change_price(Decimal("7.55"), datetime(2026, 10, 1, 12, 0, tzinfo=UTC))

    assert original.price == Decimal("7.5")
    assert original.changes == ()

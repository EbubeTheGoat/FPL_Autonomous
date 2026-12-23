from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from fpl.prototype.optimiser import (
    InfeasiblePlan,
    InvalidOptimisationInput,
    OptimisationRequest,
    PlayerOption,
    PrototypeRules,
    optimise_plan,
    select_initial_squad,
)

RULES = PrototypeRules()


def _player(
    player_id: int,
    name: str,
    position: str,
    club: str,
    points: float,
    *,
    price: str = "5.0",
    in_squad: bool = False,
) -> PlayerOption:
    return PlayerOption(
        player_id=player_id,
        name=name,
        position=position,
        club=club,
        price=Decimal(price),
        predicted_points=points,
        in_squad=in_squad,
    )


def _squad() -> list[PlayerOption]:
    players: list[PlayerOption] = []
    next_id = 1
    clubs = iter(
        [
            "Arsenal",
            "Chelsea",
            "Liverpool",
            "Man City",
            "Man Utd",
            "Newcastle",
            "Spurs",
            "Everton",
            "Fulham",
            "Brentford",
            "Brighton",
            "Wolves",
            "Leeds",
            "Burnley",
            "Sunderland",
        ]
    )
    for position, count, base in (
        ("GK", 2, 4.0),
        ("DEF", 5, 4.0),
        ("MID", 5, 5.0),
        ("FWD", 3, 6.0),
    ):
        for index in range(count):
            players.append(
                _player(
                    next_id,
                    f"{position}{index}",
                    position,
                    next(clubs),
                    base + index,
                    in_squad=True,
                )
            )
            next_id += 1
    return players


def _request(
    extra: list[PlayerOption],
    *,
    bank: str = "0.5",
    free_transfers: int = 1,
    max_transfers: int | None = None,
) -> OptimisationRequest:
    return OptimisationRequest(
        players=tuple(_squad() + extra),
        bank=Decimal(bank),
        free_transfers=free_transfers,
        max_transfers=max_transfers,
        rules=RULES,
    )


def test_optimiser_uses_a_free_transfer_for_a_clear_upgrade() -> None:
    new_star = _player(100, "New Star", "FWD", "Coventry City", 25.0)
    plan = optimise_plan(_request([new_star]))

    assert len(plan.transfers) == 1
    assert plan.transfers[0].in_player_id == 100
    assert plan.transfers[0].out_player_id == 13
    assert plan.hits == 0
    assert plan.captain_id == 100
    assert plan.vice_captain_id != plan.captain_id
    assert plan.starting_xi_ids.count(100) == 1
    assert len(plan.starting_xi_ids) == 11
    assert len(plan.bench_ids) == 4
    assert plan.formation == (4, 4, 3) or sum(plan.formation) == 10


def test_optimiser_charges_four_points_for_a_transfer_over_the_free_limit() -> None:
    new_star = _player(100, "New Star", "FWD", "Coventry City", 25.0)
    plan = optimise_plan(_request([new_star], free_transfers=0))

    assert len(plan.transfers) == 1
    assert plan.hits == 4
    assert plan.net_expected_points == pytest.approx(plan.expected_points - 4)


def test_optimiser_can_make_two_upgrades_and_pay_the_hit() -> None:
    extra = [
        _player(100, "New Forward", "FWD", "Coventry City", 25.0),
        _player(101, "New Defender", "DEF", "Hull City", 20.0),
    ]
    plan = optimise_plan(_request(extra, free_transfers=0))

    assert len(plan.transfers) == 2
    assert plan.hits == 8
    assert plan.net_expected_points == pytest.approx(plan.expected_points - 8)


def test_optimiser_does_not_exceed_the_bank() -> None:
    expensive = _player(100, "Expensive", "FWD", "Coventry City", 25.0, price="10.0")
    plan = optimise_plan(_request([expensive]))

    assert all(transfer.in_player_id != 100 for transfer in plan.transfers)
    assert plan.bank_after >= Decimal("0")


def test_optimiser_respects_the_three_players_per_club_limit() -> None:
    extra = [
        _player(100 + index, f"City {index}", "DEF", "Coventry City", 30.0)
        for index in range(5)
    ]
    plan = optimise_plan(_request(extra, free_transfers=5))

    assert sum(1 for player in plan.squad if player.club == "Coventry City") <= 3


def test_optimiser_rejects_an_incomplete_current_squad() -> None:
    players = [player for player in _squad() if player.position != "FWD"]
    extra_midfielders = [
        _player(
            200 + index,
            f"Extra MID {index}",
            "MID",
            f"Extra Club {index}",
            1.0,
            in_squad=True,
        )
        for index in range(3)
    ]
    request = OptimisationRequest(
        players=tuple(players + extra_midfielders),
        bank=Decimal("0"),
        free_transfers=1,
        rules=RULES,
    )
    with pytest.raises(InfeasiblePlan):
        optimise_plan(request)


def test_optimiser_orders_the_bench_goalkeeper_first() -> None:
    plan = optimise_plan(_request([]))
    bench_positions = {player.player_id: player.position for player in plan.squad}
    assert bench_positions[plan.bench_ids[0]] == "GK"
    assert all(bench_positions[player_id] != "GK" for player_id in plan.bench_ids[1:])


def test_optimiser_respects_a_transfer_cap() -> None:
    extra = [
        _player(100, "New Forward", "FWD", "Coventry City", 25.0),
        _player(101, "New Defender", "DEF", "Hull City", 20.0),
    ]
    plan = optimise_plan(_request(extra, free_transfers=0, max_transfers=1))
    assert len(plan.transfers) == 1


def test_optimiser_keeps_the_squad_when_no_upgrade_is_available() -> None:
    plan = optimise_plan(_request([]))
    assert plan.transfers == ()
    assert plan.squad_ids == tuple(range(1, 16))
    assert plan.hits == 0


def test_select_initial_squad_builds_a_legal_squad_within_budget() -> None:
    universe: list[PlayerOption] = []
    next_id = 100
    for position, count in (("GK", 2), ("DEF", 5), ("MID", 5), ("FWD", 3)):
        for index in range(count):
            universe.append(
                _player(
                    next_id,
                    f"{position} choice {index}",
                    position,
                    f"Club {next_id}",
                    10.0 - index,
                    price="4.0",
                )
            )
            next_id += 1
    universe.append(_player(next_id, "Star", "FWD", "Star Club", 30.0, price="8.0"))

    plan = select_initial_squad(tuple(universe), Decimal("100.0"), RULES)

    assert len(plan.squad) == 15
    assert plan.starting_xi_ids
    assert sum(player.price for player in plan.squad) <= Decimal("100.0")
    assert plan.captain_id in plan.starting_xi_ids
    assert plan.transfers == ()


def test_player_option_validates_position_and_price() -> None:
    with pytest.raises(InvalidOptimisationInput, match="position"):
        _player(1, "Bad", "AM", "Arsenal", 1.0)
    with pytest.raises(InvalidOptimisationInput, match="Decimal"):
        PlayerOption(  # type: ignore[arg-type]
            player_id=1,
            name="Bad",
            position="MID",
            club="Arsenal",
            price=5.0,  # type: ignore[arg-type]
            predicted_points=1.0,
        )


def test_request_rejects_duplicate_players() -> None:
    squad = _squad()
    with pytest.raises(InvalidOptimisationInput, match="duplicate"):
        OptimisationRequest(
            players=tuple(squad + [replace(squad[0], in_squad=False)]),
            bank=Decimal("0"),
            free_transfers=1,
            rules=RULES,
        )


def test_request_rejects_a_negative_bank() -> None:
    with pytest.raises(InvalidOptimisationInput, match="bank"):
        OptimisationRequest(
            players=tuple(_squad()),
            bank=Decimal("-0.1"),
            free_transfers=1,
            rules=RULES,
        )

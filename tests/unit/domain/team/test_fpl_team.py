from __future__ import annotations

from dataclasses import FrozenInstanceError
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from tests.unit.domain.team.helpers import (
    make_chip_state,
    make_valid_entries,
    make_valid_lineup,
    make_valid_team,
)

from fpl.domain.football_data import SeasonRules
from fpl.domain.team import (
    Budget,
    FPLTeam,
    FreeTransferBalance,
    InvalidFPLTeam,
    Squad,
)


def test_fpl_team_accepts_valid_state(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    team = make_valid_team(season_id, season_rules)

    assert team.season_id == season_id
    assert len(team.squad.entries) == 15
    assert team.free_transfers.available == 1


def test_fpl_team_rejects_wrong_season_rules(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    other_rules = SeasonRules(season_id=uuid4(), version=1, rules=season_rules.rules)
    squad, lineup = make_valid_lineup(season_id)

    with pytest.raises(InvalidFPLTeam):
        FPLTeam(
            id=uuid4(),
            season_id=season_id,
            squad=squad,
            lineup=lineup,
            budget=Budget(bank=Decimal("0.5")),
            free_transfers=FreeTransferBalance(available=1),
            chips=make_chip_state(),
        ).validated(other_rules)


def test_fpl_team_rejects_lineup_player_not_in_squad(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, lineup = make_valid_lineup(season_id)
    other_squad = Squad(entries=make_valid_entries(season_id))

    with pytest.raises(InvalidFPLTeam):
        FPLTeam(
            id=uuid4(),
            season_id=season_id,
            squad=other_squad,
            lineup=lineup,
            budget=Budget(bank=Decimal("0.5")),
            free_transfers=FreeTransferBalance(available=1),
            chips=make_chip_state(),
        ).validated(season_rules)


def test_fpl_team_is_immutable(season_id: UUID, season_rules: SeasonRules) -> None:
    team = make_valid_team(season_id, season_rules)

    with pytest.raises(FrozenInstanceError):
        team.season_id = uuid4()  # type: ignore[misc]


def test_fpl_team_copy_update_revalidates(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    team = make_valid_team(season_id, season_rules)

    updated = team.update_free_transfers(FreeTransferBalance(available=2), season_rules)

    assert updated.free_transfers.available == 2
    assert team.free_transfers.available == 1


def test_fpl_team_rejects_invalid_update(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    team = make_valid_team(season_id, season_rules)

    with pytest.raises(InvalidFPLTeam):
        team.update_free_transfers(FreeTransferBalance(available=99), season_rules)

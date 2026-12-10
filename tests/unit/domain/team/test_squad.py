from __future__ import annotations

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from fpl.domain.football_data import Position, SeasonRules
from fpl.domain.team import InvalidSquad, Squad
from tests.unit.domain.team.helpers import make_entry, make_valid_entries


def test_squad_entry_preserves_owner_prices(season_id: UUID) -> None:
    entry = make_entry(
        season_id=season_id,
        position=Position.MIDFIELDER,
        price="7.5",
        purchase="7.0",
        selling="7.3",
    )

    assert entry.purchase_price == Decimal("7.0")
    assert entry.selling_price == Decimal("7.3")
    assert entry.position == Position.MIDFIELDER


def test_squad_entry_rejects_non_tenth_price(season_id: UUID) -> None:
    with pytest.raises(InvalidSquad):
        make_entry(season_id=season_id, position=Position.GOALKEEPER, purchase="7.05")


def test_squad_entry_rejects_non_positive_selling_price(season_id: UUID) -> None:
    with pytest.raises(InvalidSquad):
        make_entry(season_id=season_id, position=Position.GOALKEEPER, selling="0.0")


def test_squad_accepts_valid_composition(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad = Squad(entries=make_valid_entries(season_id))

    squad.validate_against(season_rules.rules.squad, season_id)

    assert len(squad.entries) == 15


def test_squad_rejects_duplicate_player_season(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    entries = list(make_valid_entries(season_id))
    entries[1] = make_entry(
        season_id=season_id,
        position=Position.GOALKEEPER,
        player_season_id=entries[0].player_season_id,
        player_id=uuid4(),
        club_id=uuid4(),
    )

    with pytest.raises(InvalidSquad):
        Squad(entries=tuple(entries)).validate_against(
            season_rules.rules.squad, season_id
        )


def test_squad_rejects_duplicate_player(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    entries = list(make_valid_entries(season_id))
    entries[1] = make_entry(
        season_id=season_id,
        position=Position.GOALKEEPER,
        player_id=entries[0].player_id,
        club_id=uuid4(),
    )

    with pytest.raises(InvalidSquad):
        Squad(entries=tuple(entries)).validate_against(
            season_rules.rules.squad, season_id
        )


def test_squad_rejects_wrong_size(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    with pytest.raises(InvalidSquad):
        Squad(entries=make_valid_entries(season_id)[:-1]).validate_against(
            season_rules.rules.squad, season_id
        )


def test_squad_rejects_wrong_position_composition(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    entries = list(make_valid_entries(season_id))
    entries[-1] = make_entry(
        season_id=season_id,
        position=Position.MIDFIELDER,
        club_id=uuid4(),
    )

    with pytest.raises(InvalidSquad):
        Squad(entries=tuple(entries)).validate_against(
            season_rules.rules.squad, season_id
        )


def test_squad_rejects_too_many_players_from_one_club(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    same_club = uuid4()
    clubs = [uuid4() for _ in range(7)]
    plan = [
        (Position.GOALKEEPER, same_club),
        (Position.GOALKEEPER, clubs[0]),
        (Position.DEFENDER, same_club),
        (Position.DEFENDER, clubs[1]),
        (Position.DEFENDER, clubs[2]),
        (Position.DEFENDER, clubs[3]),
        (Position.DEFENDER, clubs[4]),
        (Position.MIDFIELDER, same_club),
        (Position.MIDFIELDER, clubs[2]),
        (Position.MIDFIELDER, clubs[5]),
        (Position.MIDFIELDER, clubs[6]),
        (Position.MIDFIELDER, clubs[0]),
        (Position.FORWARD, same_club),
        (Position.FORWARD, clubs[5]),
        (Position.FORWARD, clubs[6]),
    ]
    entries = tuple(
        make_entry(season_id=season_id, position=position, club_id=club)
        for position, club in plan
    )

    with pytest.raises(InvalidSquad):
        Squad(entries=entries).validate_against(season_rules.rules.squad, season_id)


def test_squad_rejects_entry_from_other_season(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    entries = list(make_valid_entries(season_id))
    entries[0] = make_entry(season_id=uuid4(), position=Position.GOALKEEPER)

    with pytest.raises(InvalidSquad):
        Squad(entries=tuple(entries)).validate_against(
            season_rules.rules.squad, season_id
        )

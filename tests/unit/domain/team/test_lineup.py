from __future__ import annotations

from uuid import UUID, uuid4

import pytest

from fpl.domain.football_data import SeasonRules
from fpl.domain.team import Formation, InvalidLineup, Lineup
from tests.unit.domain.team.helpers import build_squad_and_selection, make_valid_lineup


def test_lineup_accepts_valid_state(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, lineup = make_valid_lineup(season_id)

    lineup.validate_against(squad, season_rules.rules.lineup)

    assert lineup.formation == Formation(defenders=4, midfielders=4, forwards=2)
    assert len(lineup.starting_xi) == 11
    assert len(lineup.bench) == 4


def test_formation_rejects_impossible_shape() -> None:
    with pytest.raises(InvalidLineup):
        Formation(defenders=2, midfielders=4, forwards=2)


def test_lineup_rejects_formation_not_matching_starting_xi(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, vice = build_squad_and_selection(season_id)
    lineup = Lineup(
        formation=Formation(defenders=3, midfielders=5, forwards=2),
        starting_xi=starting,
        bench=bench,
        captain_player_season_id=captain,
        vice_captain_player_season_id=vice,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_duplicate_player_in_xi(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, vice = build_squad_and_selection(season_id)
    bad_starting = list(starting)
    bad_starting[2] = bad_starting[1]
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=tuple(bad_starting),
        bench=bench,
        captain_player_season_id=captain,
        vice_captain_player_season_id=vice,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_player_in_both_xi_and_bench(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, vice = build_squad_and_selection(season_id)
    bad_bench = list(bench)
    bad_bench[1] = starting[1]
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=starting,
        bench=tuple(bad_bench),
        captain_player_season_id=captain,
        vice_captain_player_season_id=vice,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_goalkeeper_not_first_on_bench(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, vice = build_squad_and_selection(season_id)
    bad_bench = (bench[1], bench[0], bench[2], bench[3])
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=starting,
        bench=bad_bench,
        captain_player_season_id=captain,
        vice_captain_player_season_id=vice,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_wrong_bench_composition(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, vice = build_squad_and_selection(season_id)
    outfield_from_xi = starting[1]
    bench_gk = bench[0]
    bad_starting = list(starting)
    bad_starting[1] = bench_gk
    bad_bench = list(bench)
    bad_bench[0] = outfield_from_xi
    bad_vice = vice if vice != outfield_from_xi else bad_starting[2]
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=tuple(bad_starting),
        bench=tuple(bad_bench),
        captain_player_season_id=captain,
        vice_captain_player_season_id=bad_vice,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_captain_not_in_starting_xi(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, _, vice = build_squad_and_selection(season_id)
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=starting,
        bench=bench,
        captain_player_season_id=bench[1],
        vice_captain_player_season_id=vice,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_vice_captain_not_in_starting_xi(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, _ = build_squad_and_selection(season_id)
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=starting,
        bench=bench,
        captain_player_season_id=captain,
        vice_captain_player_season_id=bench[2],
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_same_captain_and_vice(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, _ = build_squad_and_selection(season_id)
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=starting,
        bench=bench,
        captain_player_season_id=captain,
        vice_captain_player_season_id=captain,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)


def test_lineup_rejects_player_not_in_squad(
    season_id: UUID, season_rules: SeasonRules
) -> None:
    squad, starting, bench, captain, vice = build_squad_and_selection(season_id)
    bad_starting = list(starting)
    bad_starting[9] = uuid4()
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=tuple(bad_starting),
        bench=bench,
        captain_player_season_id=captain,
        vice_captain_player_season_id=vice,
    )

    with pytest.raises(InvalidLineup):
        lineup.validate_against(squad, season_rules.rules.lineup)

from __future__ import annotations

from decimal import Decimal
from uuid import UUID, uuid4

from fpl.domain.football_data import (
    ChipRules,
    LineupRules,
    PlayerSeason,
    Position,
    ScoringRules,
    SeasonRules,
    SeasonRuleSet,
    SquadRules,
    TransferRules,
)
from fpl.domain.team import (
    Budget,
    ChipState,
    ChipStatus,
    ChipType,
    Formation,
    FPLTeam,
    FreeTransferBalance,
    Lineup,
    Squad,
    SquadEntry,
)


def rules_2026_27() -> SeasonRuleSet:
    return SeasonRuleSet(
        squad=SquadRules(
            size=15,
            goalkeepers=2,
            defenders=5,
            midfielders=5,
            forwards=3,
            max_players_per_club=3,
            temporary_over_limit_after_real_transfer=True,
        ),
        lineup=LineupRules(
            starting_size=11,
            goalkeeper_min=1,
            goalkeeper_max=1,
            defender_min=3,
            defender_max=5,
            midfielder_min=2,
            midfielder_max=5,
            forward_min=1,
            forward_max=3,
            bench_size=4,
            bench_goalkeepers=1,
            bench_outfield=3,
            captain_multiplier=2,
            vice_captain_fallback=True,
        ),
        transfers=TransferRules(
            unlimited_before_first_deadline=True,
            free_per_gameweek=1,
            max_saved=5,
            extra_transfer_cost=4,
            max_per_gameweek=20,
            chips_exempt_from_maximum=True,
        ),
        chips=ChipRules(
            sets_per_season=2,
            wildcard_per_set=1,
            free_hit_per_set=1,
            triple_captain_per_set=1,
            bench_boost_per_set=1,
            only_one_per_gameweek=True,
            free_hit_not_consecutive=True,
            triple_captain_multiplier=3,
            triple_captain_vice_captain_fallback=True,
            triple_captain_refunded_if_unused=False,
        ),
        scoring=ScoringRules(
            appearance_under_60=1,
            appearance_60_or_more=2,
            goal_goalkeeper=10,
            goal_defender=6,
            goal_midfielder=5,
            goal_forward=4,
            assist=3,
            clean_sheet_goalkeeper=4,
            clean_sheet_defender=4,
            clean_sheet_midfielder=1,
            clean_sheet_forward=0,
            saves_per_point=3,
            penalty_save=5,
            penalty_miss=-2,
            goals_conceded_per_deduction=2,
            yellow_card=-1,
            red_card=-3,
            red_card_includes_yellow_card=True,
            own_goal=-2,
            defensive_contribution_defender_threshold=10,
            defensive_contribution_midfielder_forward_threshold=12,
            defensive_contribution_points=2,
            defensive_contribution_capped=True,
        ),
    )


def make_season_rules(season_id: UUID) -> SeasonRules:
    return SeasonRules(season_id=season_id, version=1, rules=rules_2026_27())


def make_player_season(
    *,
    season_id: UUID,
    club_id: UUID | None = None,
    position: Position,
    price: Decimal = Decimal("5.0"),
    player_id: UUID | None = None,
    player_season_id: UUID | None = None,
) -> PlayerSeason:
    return PlayerSeason(
        id=player_season_id or uuid4(),
        player_id=player_id or uuid4(),
        season_id=season_id,
        club_id=club_id or uuid4(),
        position=position,
        price=price,
    )


def _price(value: str) -> Decimal:
    return Decimal(value)


def make_entry(
    *,
    season_id: UUID,
    position: Position,
    club_id: UUID | None = None,
    player_id: UUID | None = None,
    player_season_id: UUID | None = None,
    price: str = "5.0",
    purchase: str | None = None,
    selling: str | None = None,
) -> SquadEntry:
    player_season = make_player_season(
        season_id=season_id,
        club_id=club_id,
        position=position,
        price=_price(price),
        player_id=player_id,
        player_season_id=player_season_id,
    )
    return SquadEntry(
        player_season_id=player_season.id,
        player_id=player_season.player_id,
        season_id=player_season.season_id,
        club_id=player_season.club_id,
        position=player_season.position,
        purchase_price=_price(purchase or price),
        selling_price=_price(selling or price),
    )


def make_valid_entries(season_id: UUID) -> tuple[SquadEntry, ...]:
    clubs = [uuid4() for _ in range(8)]
    plan = [
        (Position.GOALKEEPER, clubs[0]),
        (Position.GOALKEEPER, clubs[1]),
        (Position.DEFENDER, clubs[0]),
        (Position.DEFENDER, clubs[1]),
        (Position.DEFENDER, clubs[2]),
        (Position.DEFENDER, clubs[3]),
        (Position.DEFENDER, clubs[4]),
        (Position.MIDFIELDER, clubs[0]),
        (Position.MIDFIELDER, clubs[2]),
        (Position.MIDFIELDER, clubs[5]),
        (Position.MIDFIELDER, clubs[6]),
        (Position.MIDFIELDER, clubs[7]),
        (Position.FORWARD, clubs[3]),
        (Position.FORWARD, clubs[5]),
        (Position.FORWARD, clubs[6]),
    ]
    return tuple(
        make_entry(season_id=season_id, position=position, club_id=club)
        for position, club in plan
    )


def build_squad_and_selection(
    season_id: UUID,
) -> tuple[Squad, tuple[UUID, ...], tuple[UUID, ...], UUID, UUID]:
    entries = make_valid_entries(season_id)
    squad = Squad(entries=entries)
    by_pos: dict[Position, list[UUID]] = {
        Position.GOALKEEPER: [],
        Position.DEFENDER: [],
        Position.MIDFIELDER: [],
        Position.FORWARD: [],
    }
    for entry in entries:
        by_pos[entry.position].append(entry.player_season_id)

    starting = tuple(
        by_pos[Position.GOALKEEPER][:1]
        + by_pos[Position.DEFENDER][:4]
        + by_pos[Position.MIDFIELDER][:4]
        + by_pos[Position.FORWARD][:2]
    )
    bench = tuple(
        by_pos[Position.GOALKEEPER][1:]
        + [by_pos[Position.DEFENDER][4]]
        + [by_pos[Position.MIDFIELDER][4]]
        + [by_pos[Position.FORWARD][2]]
    )
    captain = starting[5]
    vice = starting[1]
    return squad, starting, bench, captain, vice


def make_valid_lineup(season_id: UUID) -> tuple[Squad, Lineup]:
    squad, starting, bench, captain, vice = build_squad_and_selection(season_id)
    lineup = Lineup(
        formation=Formation(defenders=4, midfielders=4, forwards=2),
        starting_xi=starting,
        bench=bench,
        captain_player_season_id=captain,
        vice_captain_player_season_id=vice,
    )
    return squad, lineup


def make_chip_state() -> ChipState:
    return ChipState(
        statuses=tuple(
            ChipStatus(chip_type=chip, available=1, used=0, active=False)
            for chip in ChipType
        )
    )


def make_valid_team(season_id: UUID, season_rules: SeasonRules) -> FPLTeam:
    squad, lineup = make_valid_lineup(season_id)
    return FPLTeam(
        id=uuid4(),
        season_id=season_id,
        squad=squad,
        lineup=lineup,
        budget=Budget(bank=Decimal("0.5")),
        free_transfers=FreeTransferBalance(available=1),
        chips=make_chip_state(),
    ).validated(season_rules)

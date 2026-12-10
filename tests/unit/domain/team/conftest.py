from __future__ import annotations

from decimal import Decimal
from uuid import UUID, uuid4

import pytest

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


@pytest.fixture
def season_id() -> UUID:
    return uuid4()


@pytest.fixture
def season_rules(season_id: UUID) -> SeasonRules:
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

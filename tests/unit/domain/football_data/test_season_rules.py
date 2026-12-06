from __future__ import annotations

from dataclasses import FrozenInstanceError, replace
from typing import cast
from uuid import UUID, uuid4

import pytest

from fpl.domain.football_data import (
    ChipRules,
    InvalidSeasonRules,
    LineupRules,
    ScoringRules,
    SeasonRules,
    SeasonRuleSet,
    SeasonRulesHistory,
    SeasonRulesNotFound,
    SeasonRulesReference,
    SeasonRulesVersionConflict,
    SquadRules,
    TransferRules,
)


def rules_2026_27() -> SeasonRuleSet:
    """Verified core rules for the supported 2026/27 season.

    Live deadlines are deliberately excluded. They belong to the official API
    and gameweek records rather than to a fixed rules snapshot.
    """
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


def make_rules(season_id: UUID, version: int = 1) -> SeasonRules:
    return SeasonRules(season_id=season_id, version=version, rules=rules_2026_27())


def test_season_rules_preserve_season_version_and_snapshot() -> None:
    season_id = uuid4()
    rules = make_rules(season_id)

    assert rules.season_id == season_id
    assert rules.version == 1
    assert rules.rules == rules_2026_27()


def test_season_rules_expose_a_historical_reference() -> None:
    season_id = uuid4()
    rules = make_rules(season_id)

    assert rules.reference == SeasonRulesReference(season_id=season_id, version=1)


@pytest.mark.parametrize("version", [0, -1, 1.5, True])
def test_season_rules_version_must_be_a_positive_integer(version: object) -> None:
    with pytest.raises(InvalidSeasonRules):
        SeasonRules(
            season_id=uuid4(),
            version=cast(int, version),
            rules=rules_2026_27(),
        )


def test_season_rules_reject_a_non_rule_set_payload() -> None:
    with pytest.raises(InvalidSeasonRules):
        SeasonRules(
            season_id=uuid4(),
            version=1,
            rules=cast(SeasonRuleSet, object()),
        )


def test_season_rules_are_immutable() -> None:
    rules = make_rules(uuid4())

    with pytest.raises(FrozenInstanceError):
        rules.version = 2  # pyright: ignore[reportAttributeAccessIssue]


def test_nested_rule_snapshots_are_immutable() -> None:
    rules = make_rules(uuid4())

    with pytest.raises(FrozenInstanceError):
        rules.rules.squad.size = 16  # pyright: ignore[reportAttributeAccessIssue]


def test_season_rules_history_starts_with_version_one() -> None:
    season_id = uuid4()
    original = make_rules(season_id)

    history = SeasonRulesHistory.start(original)

    assert history.season_id == season_id
    assert history.latest == original
    assert history.get(1) == original


def test_season_rules_history_rejects_an_initial_version_other_than_one() -> None:
    with pytest.raises(InvalidSeasonRules):
        SeasonRulesHistory.start(make_rules(uuid4(), version=2))


def test_correction_creates_the_next_version_and_preserves_history() -> None:
    season_id = uuid4()
    original = make_rules(season_id)
    history = SeasonRulesHistory.start(original)
    corrected_rules = replace(
        rules_2026_27(),
        transfers=replace(
            rules_2026_27().transfers,
            extra_transfer_cost=5,
        ),
    )

    corrected = history.correct(corrected_rules)

    assert corrected.latest.version == 2
    assert corrected.latest.season_id == season_id
    assert corrected.latest.rules == corrected_rules
    assert corrected.get(1) == original
    assert history.latest == original


def test_publishing_a_non_next_version_is_rejected() -> None:
    season_id = uuid4()
    history = SeasonRulesHistory.start(make_rules(season_id))

    with pytest.raises(SeasonRulesVersionConflict):
        history.publish(make_rules(season_id, version=3))


def test_an_existing_version_cannot_be_overwritten() -> None:
    season_id = uuid4()
    history = SeasonRulesHistory.start(make_rules(season_id))

    with pytest.raises(SeasonRulesVersionConflict):
        history.publish(make_rules(season_id, version=1))


def test_publishing_rules_for_another_season_is_rejected() -> None:
    history = SeasonRulesHistory.start(make_rules(uuid4()))

    with pytest.raises(InvalidSeasonRules):
        history.publish(make_rules(uuid4(), version=2))


def test_a_reference_resolves_the_exact_historical_snapshot() -> None:
    season_id = uuid4()
    original = make_rules(season_id)
    history = SeasonRulesHistory.start(original)
    corrected = history.correct(
        replace(
            rules_2026_27(),
            squad=replace(rules_2026_27().squad, max_players_per_club=4),
        )
    )

    reference = SeasonRulesReference(season_id=season_id, version=1)
    resolved = corrected.get(reference)

    assert resolved == original
    assert resolved.reference == reference


def test_a_reference_from_another_season_is_rejected() -> None:
    history = SeasonRulesHistory.start(make_rules(uuid4()))

    with pytest.raises(SeasonRulesNotFound):
        history.get(SeasonRulesReference(season_id=uuid4(), version=1))


def test_an_unknown_version_is_rejected() -> None:
    season_id = uuid4()
    history = SeasonRulesHistory.start(make_rules(season_id))

    with pytest.raises(SeasonRulesNotFound):
        history.get(SeasonRulesReference(season_id=season_id, version=99))


@pytest.mark.parametrize("version", [0, -1, 1.5, True])
def test_reference_version_must_be_a_positive_integer(version: object) -> None:
    with pytest.raises(InvalidSeasonRules):
        SeasonRulesReference(season_id=uuid4(), version=cast(int, version))


def test_squad_rules_reject_position_counts_that_do_not_sum_to_size() -> None:
    with pytest.raises(InvalidSeasonRules):
        SquadRules(
            size=15,
            goalkeepers=2,
            defenders=5,
            midfielders=5,
            forwards=2,
            max_players_per_club=3,
            temporary_over_limit_after_real_transfer=True,
        )


def test_lineup_rules_reject_inverted_position_bounds() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(
            rules_2026_27().lineup,
            defender_min=6,
            defender_max=5,
        )


def test_lineup_rules_reject_bench_composition_that_does_not_match() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(
            rules_2026_27().lineup,
            bench_goalkeepers=1,
            bench_outfield=2,
        )


def test_season_rule_set_rejects_lineup_that_does_not_match_the_squad() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(
            rules_2026_27(),
            lineup=replace(
                rules_2026_27().lineup,
                starting_size=10,
            ),
        )


def test_transfer_rules_reject_saved_transfers_below_the_free_allowance() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(
            rules_2026_27().transfers,
            free_per_gameweek=1,
            max_saved=0,
        )


def test_scoring_rules_reject_non_positive_saves_per_point() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(
            rules_2026_27().scoring,
            saves_per_point=0,
        )


def test_chip_rules_reject_negative_chip_counts() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(
            rules_2026_27().chips,
            wildcard_per_set=-1,
        )

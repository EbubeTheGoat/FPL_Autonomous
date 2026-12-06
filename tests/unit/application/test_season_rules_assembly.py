from __future__ import annotations

from collections.abc import Mapping
from typing import cast

import pytest
from tests.unit.domain.football_data.test_season_rules_metadata import (
    rules_2026_27,
)

from fpl.application.season_rules import (
    ConflictingSeasonRuleValues,
    UnknownSeasonRuleField,
    assemble_season_rules,
)
from fpl.domain.football_data import RuleValueSource


def matching_api_values() -> dict[str, object]:
    return {
        "squad.size": 15,
        "squad.max_players_per_club": 3,
        "lineup.starting_size": 11,
        "lineup.vice_captain_fallback": True,
        "transfers.max_per_gameweek": 20,
        "scoring.appearance_under_60": 1,
        "scoring.appearance_60_or_more": 2,
        "scoring.goal_goalkeeper": 10,
        "scoring.goal_defender": 6,
        "scoring.goal_midfielder": 5,
        "scoring.goal_forward": 4,
        "scoring.assist": 3,
        "scoring.clean_sheet_goalkeeper": 4,
        "scoring.clean_sheet_defender": 4,
        "scoring.clean_sheet_midfielder": 1,
        "scoring.clean_sheet_forward": 0,
        "scoring.penalty_save": 5,
        "scoring.penalty_miss": -2,
        "scoring.yellow_card": -1,
        "scoring.red_card": -3,
        "scoring.own_goal": -2,
        "scoring.defensive_contribution_points": 2,
    }


def test_api_values_are_recorded_with_api_provenance() -> None:
    assembled = assemble_season_rules(rules_2026_27(), matching_api_values())

    api_fields = {
        entry.field
        for entry in assembled.provenance
        if entry.source is RuleValueSource.OFFICIAL_FPL_API
    }
    assert api_fields == set(matching_api_values())

    by_field = {entry.field: entry.source for entry in assembled.provenance}
    for field in matching_api_values():
        assert by_field[field] is RuleValueSource.OFFICIAL_FPL_API


def test_every_rule_field_has_exactly_one_provenance_entry() -> None:
    assembled = assemble_season_rules(rules_2026_27(), matching_api_values())

    fields = [entry.field for entry in assembled.provenance]
    assert len(fields) == len(set(fields))
    assert "squad.goalkeepers" in fields
    assert "chips.sets_per_season" in fields
    assert "scoring.goals_conceded_per_deduction" in fields


def test_fields_not_exposed_by_the_api_are_recorded_as_supplement() -> None:
    assembled = assemble_season_rules(rules_2026_27(), matching_api_values())

    by_field = {entry.field: entry.source for entry in assembled.provenance}
    assert by_field["squad.goalkeepers"] is RuleValueSource.VERIFIED_SUPPLEMENT
    assert (
        by_field["transfers.extra_transfer_cost"] is RuleValueSource.VERIFIED_SUPPLEMENT
    )
    assert (
        by_field["scoring.goals_conceded_per_deduction"]
        is RuleValueSource.VERIFIED_SUPPLEMENT
    )


def test_provenance_is_ordered_by_rule_group_and_field_definition() -> None:
    assembled = assemble_season_rules(rules_2026_27(), matching_api_values())

    fields = tuple(entry.field for entry in assembled.provenance)
    assert fields[:5] == (
        "squad.size",
        "squad.goalkeepers",
        "squad.defenders",
        "squad.midfielders",
        "squad.forwards",
    )
    assert fields[-1] == "scoring.defensive_contribution_capped"


def test_the_assembled_rules_are_the_validated_supplement() -> None:
    supplement = rules_2026_27()

    assembled = assemble_season_rules(supplement, matching_api_values())

    assert assembled.rules == supplement


def test_a_conflicting_api_value_is_rejected() -> None:
    values = matching_api_values()
    values["squad.size"] = 14

    with pytest.raises(ConflictingSeasonRuleValues) as raised:
        assemble_season_rules(rules_2026_27(), values)

    assert raised.value.field == "squad.size"
    assert raised.value.api_value == 14
    assert raised.value.supplement_value == 15


def test_a_conflicting_boolean_is_rejected() -> None:
    values = matching_api_values()
    values["lineup.vice_captain_fallback"] = False

    with pytest.raises(ConflictingSeasonRuleValues):
        assemble_season_rules(rules_2026_27(), values)


def test_an_unknown_rule_field_is_rejected() -> None:
    values = matching_api_values()
    values["squad.unknown_rule"] = 1

    with pytest.raises(UnknownSeasonRuleField) as raised:
        assemble_season_rules(rules_2026_27(), values)

    assert raised.value.field == "squad.unknown_rule"


def test_a_blank_rule_field_is_rejected() -> None:
    values = matching_api_values()
    values["   "] = 1

    with pytest.raises(UnknownSeasonRuleField):
        assemble_season_rules(rules_2026_27(), values)


def test_a_non_mapping_value_collection_is_rejected() -> None:
    with pytest.raises(TypeError):
        assemble_season_rules(
            rules_2026_27(),
            cast(Mapping[str, object], ["squad.size", 15]),
        )


def test_an_empty_api_value_collection_marks_every_field_as_supplement() -> None:
    assembled = assemble_season_rules(rules_2026_27(), {})

    assert all(
        entry.source is RuleValueSource.VERIFIED_SUPPLEMENT
        for entry in assembled.provenance
    )

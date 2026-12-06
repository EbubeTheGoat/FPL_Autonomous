from __future__ import annotations

from typing import Any

import pytest

from fpl.infrastructure.providers.fpl_api import (
    FplApiPayloadError,
    extract_api_rule_values,
)


def sample_payload() -> dict[str, Any]:
    return {
        "game_config": {
            "rules": {
                "squad_squadplay": 11,
                "squad_squadsize": 15,
                "squad_team_limit": 3,
                "transfers_cap": 20,
                "sys_vice_captain_enabled": True,
            },
            "scoring": {
                "long_play": 2,
                "short_play": 1,
                "goals_conceded": {"DEF": -1, "FWD": 0, "GKP": -1, "MID": 0},
                "saves": 1,
                "goals_scored": {"DEF": 6, "FWD": 4, "GKP": 10, "MID": 5},
                "assists": 3,
                "clean_sheets": {"DEF": 4, "FWD": 0, "GKP": 4, "MID": 1},
                "penalties_saved": 5,
                "penalties_missed": -2,
                "yellow_cards": -1,
                "red_cards": -3,
                "own_goals": -2,
                "defensive_contribution": {
                    "DEF": 2,
                    "FWD": 2,
                    "GKP": 0,
                    "MID": 2,
                },
            },
        }
    }


def test_extracts_api_exposed_rule_values() -> None:
    assert extract_api_rule_values(sample_payload()) == {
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


def test_requires_a_game_config_section() -> None:
    payload = sample_payload()
    del payload["game_config"]

    with pytest.raises(FplApiPayloadError) as raised:
        extract_api_rule_values(payload)

    assert "game_config" in str(raised.value)


def test_requires_a_rules_section() -> None:
    payload = sample_payload()
    del payload["game_config"]["rules"]

    with pytest.raises(FplApiPayloadError):
        extract_api_rule_values(payload)


def test_requires_a_scoring_section() -> None:
    payload = sample_payload()
    del payload["game_config"]["scoring"]

    with pytest.raises(FplApiPayloadError):
        extract_api_rule_values(payload)


def test_reports_the_missing_rule_key_path() -> None:
    payload = sample_payload()
    del payload["game_config"]["rules"]["squad_squadsize"]

    with pytest.raises(FplApiPayloadError) as raised:
        extract_api_rule_values(payload)

    assert "squad_squadsize" in str(raised.value)


def test_rejects_a_non_integer_rule_value() -> None:
    payload = sample_payload()
    payload["game_config"]["rules"]["squad_squadsize"] = "15"

    with pytest.raises(FplApiPayloadError) as raised:
        extract_api_rule_values(payload)

    assert "squad_squadsize" in str(raised.value)


def test_rejects_a_boolean_where_an_integer_is_required() -> None:
    payload = sample_payload()
    payload["game_config"]["rules"]["squad_squadsize"] = True

    with pytest.raises(FplApiPayloadError):
        extract_api_rule_values(payload)


def test_rejects_a_non_boolean_flag() -> None:
    payload = sample_payload()
    payload["game_config"]["rules"]["sys_vice_captain_enabled"] = 1

    with pytest.raises(FplApiPayloadError):
        extract_api_rule_values(payload)


def test_rejects_non_mapping_sections() -> None:
    payload = sample_payload()
    payload["game_config"]["scoring"] = []

    with pytest.raises(FplApiPayloadError):
        extract_api_rule_values(payload)


def test_rejects_position_specific_defensive_contribution_points() -> None:
    payload = sample_payload()
    payload["game_config"]["scoring"]["defensive_contribution"]["MID"] = 3

    with pytest.raises(FplApiPayloadError) as raised:
        extract_api_rule_values(payload)

    assert "defensive_contribution" in str(raised.value)


def test_extraction_is_independent_of_unrelated_payload_fields() -> None:
    payload = sample_payload()
    payload["events"] = [{"id": 1}]
    payload["teams"] = [{"id": 1}]

    values = extract_api_rule_values(payload)

    assert values["squad.size"] == 15

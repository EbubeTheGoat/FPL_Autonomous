from __future__ import annotations

from dataclasses import replace

import pytest
from tests.unit.domain.football_data.test_season_rules_metadata import (
    make_rules,
    rules_2026_27,
)

from fpl.domain.football_data import (
    InvalidSeasonRules,
    RuleFieldProvenance,
    RuleValueSource,
    SeasonRules,
    rule_change_summary,
)


def provenance() -> tuple[RuleFieldProvenance, ...]:
    return (
        RuleFieldProvenance(
            field="squad.size",
            source=RuleValueSource.OFFICIAL_FPL_API,
        ),
        RuleFieldProvenance(
            field="scoring.saves_per_point",
            source=RuleValueSource.VERIFIED_SUPPLEMENT,
        ),
    )


def test_a_snapshot_records_field_provenance() -> None:
    rules = make_rules(provenance=provenance())

    assert rules.provenance == provenance()


def test_provenance_fields_must_be_unique() -> None:
    with pytest.raises(InvalidSeasonRules):
        make_rules(
            provenance=(
                RuleFieldProvenance(
                    field="squad.size",
                    source=RuleValueSource.OFFICIAL_FPL_API,
                ),
                RuleFieldProvenance(
                    field="squad.size",
                    source=RuleValueSource.VERIFIED_SUPPLEMENT,
                ),
            )
        )


def test_provenance_fields_must_not_be_blank() -> None:
    with pytest.raises(InvalidSeasonRules):
        RuleFieldProvenance(
            field="  ",
            source=RuleValueSource.OFFICIAL_FPL_API,
        )


def test_provenance_source_must_be_known() -> None:
    with pytest.raises(InvalidSeasonRules):
        RuleFieldProvenance(
            field="squad.size",
            source="official-fpl-api",  # pyright: ignore[reportArgumentType]
        )


def test_change_summary_is_empty_for_identical_rules() -> None:
    assert rule_change_summary(rules_2026_27(), rules_2026_27()) == ()


def test_change_summary_reports_a_changed_field() -> None:
    current = rules_2026_27()
    changed = replace(
        current,
        transfers=replace(current.transfers, extra_transfer_cost=5),
    )

    assert rule_change_summary(current, changed) == (
        "transfers.extra_transfer_cost: 4 -> 5",
    )


def test_change_summary_reports_nested_changes_in_field_order() -> None:
    current = rules_2026_27()
    changed = replace(
        current,
        squad=replace(current.squad, max_players_per_club=4),
        scoring=replace(current.scoring, assist=4),
    )

    assert rule_change_summary(current, changed) == (
        "squad.max_players_per_club: 3 -> 4",
        "scoring.assist: 3 -> 4",
    )


def test_snapshot_provenance_is_immutable() -> None:
    rules = make_rules(provenance=provenance())

    with pytest.raises(AttributeError):
        rules.provenance[0].source = RuleValueSource.VERIFIED_SUPPLEMENT  # pyright: ignore[reportAttributeAccessIssue]


def test_snapshot_accepts_an_empty_provenance_tuple() -> None:
    rules = SeasonRules(
        season_id=make_rules().season_id, version=1, rules=rules_2026_27()
    )

    assert rules.provenance == ()

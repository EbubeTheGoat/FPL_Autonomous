from __future__ import annotations

from collections.abc import Sequence
from dataclasses import FrozenInstanceError, replace
from datetime import UTC, datetime, timedelta, timezone
from typing import cast
from uuid import uuid4

import pytest

from fpl.domain.football_data import (
    ChipRules,
    InvalidSeasonRules,
    LineupRules,
    RuleFieldProvenance,
    ScoringRules,
    SeasonRules,
    SeasonRuleSet,
    SeasonRulesSource,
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


def source(
    retrieved_at: datetime | None = None,
) -> SeasonRulesSource:
    return SeasonRulesSource(
        provider="official-fpl-api",
        endpoint="https://fantasy.premierleague.com/api/bootstrap-static/",
        retrieved_at=retrieved_at or datetime(2026, 12, 4, 20, 0, tzinfo=UTC),
    )


def make_rules(
    source: SeasonRulesSource | None = None,
    effective_from: datetime | None = None,
    effective_until: datetime | None = None,
    change_summary: Sequence[str] = (),
    provenance: Sequence[RuleFieldProvenance] = (),
) -> SeasonRules:
    return SeasonRules(
        season_id=uuid4(),
        version=1,
        rules=rules_2026_27(),
        source=source,
        effective_from=effective_from,
        effective_until=effective_until,
        change_summary=cast(tuple[str, ...], change_summary),
        provenance=cast(tuple[RuleFieldProvenance, ...], provenance),
    )


def test_snapshot_accepts_source_and_effective_period() -> None:
    effective_from = datetime(2026, 8, 1, tzinfo=UTC)
    effective_until = datetime(2027, 6, 1, tzinfo=UTC)
    change_summary = ("Initial retrieval for the 2026/27 season.",)

    rules = make_rules(
        source=source(),
        effective_from=effective_from,
        effective_until=effective_until,
        change_summary=change_summary,
    )

    assert rules.source == source()
    assert rules.effective_from == effective_from
    assert rules.effective_until == effective_until
    assert rules.change_summary == change_summary


def test_snapshot_normalises_metadata_timestamps_to_utc() -> None:
    lagos = timezone(timedelta(hours=1))
    local_retrieval = datetime(2026, 12, 4, 21, 0, tzinfo=lagos)
    local_effective = datetime(2026, 8, 1, 1, 0, tzinfo=lagos)

    rules = make_rules(
        source=source(local_retrieval),
        effective_from=local_effective,
    )

    assert rules.source is not None
    assert rules.source.retrieved_at == datetime(2026, 12, 4, 20, 0, tzinfo=UTC)
    assert rules.source.retrieved_at.tzinfo is UTC
    assert rules.effective_from == datetime(2026, 8, 1, 0, 0, tzinfo=UTC)
    assert rules.effective_from is not None
    assert rules.effective_from.tzinfo is UTC


def test_source_rejects_a_blank_provider() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(source(), provider="   ")


def test_source_rejects_a_blank_endpoint() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(source(), endpoint="")


def test_source_rejects_a_naive_retrieval_timestamp() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(source(), retrieved_at=datetime(2026, 12, 4, 20, 0))


def test_source_rejects_a_blank_payload_version() -> None:
    with pytest.raises(InvalidSeasonRules):
        replace(source(), payload_version="  ")


def test_snapshot_rejects_a_naive_effective_timestamp() -> None:
    with pytest.raises(InvalidSeasonRules):
        make_rules(effective_from=datetime(2026, 8, 1))


def test_snapshot_rejects_an_effective_period_that_ends_before_it_starts() -> None:
    with pytest.raises(InvalidSeasonRules):
        make_rules(
            effective_from=datetime(2027, 6, 1, tzinfo=UTC),
            effective_until=datetime(2026, 8, 1, tzinfo=UTC),
        )


def test_snapshot_rejects_an_empty_change_summary_entry() -> None:
    with pytest.raises(InvalidSeasonRules):
        make_rules(change_summary=("Initial retrieval.", "  "))


def test_snapshot_stores_the_change_summary_as_a_tuple() -> None:
    rules = make_rules(change_summary=["Initial retrieval."])

    assert rules.change_summary == ("Initial retrieval.",)


def test_snapshot_metadata_is_immutable() -> None:
    rules = make_rules(source=source())

    with pytest.raises(FrozenInstanceError):
        rules.source = None  # pyright: ignore[reportAttributeAccessIssue]


def test_rules_without_metadata_remain_supported() -> None:
    rules = make_rules()

    assert rules.source is None
    assert rules.effective_from is None
    assert rules.effective_until is None
    assert rules.change_summary == ()

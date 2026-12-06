from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from fpl.application.ports.season_rules import SeasonRulesValidationFailure
from fpl.domain.football_data import (
    ChipRules,
    InvalidSeasonRules,
    LineupRules,
    ScoringRules,
    SeasonRules,
    SeasonRuleSet,
    SeasonRulesNotFound,
    SeasonRulesReference,
    SeasonRulesSource,
    SeasonRulesVersionConflict,
    SquadRules,
    TransferRules,
)
from fpl.infrastructure.persistence.memory import (
    InMemoryDatabase,
    InMemoryUnitOfWork,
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


def make_rules(season_id: UUID | None = None, version: int = 1) -> SeasonRules:
    return SeasonRules(
        season_id=season_id or uuid4(),
        version=version,
        rules=rules_2026_27(),
    )


def make_source() -> SeasonRulesSource:
    return SeasonRulesSource(
        provider="official-fpl-api",
        endpoint="https://fantasy.premierleague.com/api/bootstrap-static/",
        retrieved_at=datetime(2026, 12, 4, 20, 0, tzinfo=UTC),
    )


def test_add_and_get_an_exact_snapshot() -> None:
    database = InMemoryDatabase()
    rules = make_rules()

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(rules)
        unit_of_work.commit()

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.get(rules.reference) == rules


def test_latest_returns_the_highest_version() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    first = make_rules(season_id, version=1)
    second = make_rules(season_id, version=2)

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(first)
        unit_of_work.season_rules.add(second)
        unit_of_work.commit()

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.latest(season_id) == second


def test_an_existing_version_cannot_be_overwritten() -> None:
    database = InMemoryDatabase()
    rules = make_rules()

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(rules)
        unit_of_work.commit()

    with InMemoryUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesVersionConflict):
            unit_of_work.season_rules.add(make_rules(rules.season_id, version=1))

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.list_versions(rules.season_id) == (rules,)


def test_a_non_contiguous_version_is_rejected() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesVersionConflict):
            unit_of_work.season_rules.add(make_rules(season_id, version=2))


def test_the_first_version_must_be_one() -> None:
    database = InMemoryDatabase()

    with InMemoryUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesVersionConflict):
            unit_of_work.season_rules.add(make_rules(version=3))


def test_versions_are_isolated_by_season() -> None:
    database = InMemoryDatabase()
    first_season = uuid4()
    second_season = uuid4()
    first = make_rules(first_season)
    second = make_rules(second_season)

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(first)
        unit_of_work.season_rules.add(second)
        unit_of_work.commit()

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.latest(first_season) == first
        assert unit_of_work.season_rules.latest(second_season) == second
        with pytest.raises(SeasonRulesNotFound):
            unit_of_work.season_rules.get(
                SeasonRulesReference(season_id=first_season, version=2)
            )


def test_list_versions_is_ordered() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    versions = [make_rules(season_id, version=number) for number in (1, 2, 3)]

    with InMemoryUnitOfWork(database) as unit_of_work:
        for rules in versions:
            unit_of_work.season_rules.add(rules)
        unit_of_work.commit()

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.list_versions(season_id) == tuple(versions)


def test_an_unknown_reference_is_rejected() -> None:
    database = InMemoryDatabase()

    with InMemoryUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesNotFound):
            unit_of_work.season_rules.get(
                SeasonRulesReference(season_id=uuid4(), version=1)
            )


def test_commit_persists_changes() -> None:
    database = InMemoryDatabase()
    rules = make_rules()

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(rules)
        unit_of_work.commit()

    assert database.rules[rules.season_id] == [rules]


def test_rollback_discards_changes() -> None:
    database = InMemoryDatabase()
    rules = make_rules()

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(rules)
        unit_of_work.rollback()

    assert database.rules == {}


def test_leaving_without_commit_discards_changes() -> None:
    database = InMemoryDatabase()
    rules = make_rules()

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(rules)

    assert database.rules == {}


def test_an_exception_in_the_context_discards_changes() -> None:
    database = InMemoryDatabase()
    rules = make_rules()

    with pytest.raises(RuntimeError):
        with InMemoryUnitOfWork(database) as unit_of_work:
            unit_of_work.season_rules.add(rules)
            raise RuntimeError("operation failed")

    assert database.rules == {}


def test_a_committed_change_is_visible_to_a_new_unit_of_work() -> None:
    database = InMemoryDatabase()
    rules = make_rules()

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(rules)
        unit_of_work.commit()

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.latest(rules.season_id) == rules


def test_validation_failures_are_committed() -> None:
    database = InMemoryDatabase()
    failure = SeasonRulesValidationFailure(
        season_id=uuid4(),
        source=make_source(),
        reason="The retrieved scoring values were incomplete.",
        attempted_version=2,
    )

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.validation_failures.add(failure)
        unit_of_work.commit()

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.validation_failures.list_for_season(failure.season_id) == (
            failure,
        )


def test_validation_failures_are_discarded_on_rollback() -> None:
    database = InMemoryDatabase()
    failure = SeasonRulesValidationFailure(
        season_id=uuid4(),
        source=make_source(),
        reason="The retrieved rules were incomplete.",
    )

    with InMemoryUnitOfWork(database) as unit_of_work:
        unit_of_work.validation_failures.add(failure)
        unit_of_work.rollback()

    assert database.validation_failures == []


def test_a_validation_failure_requires_a_reason() -> None:
    with pytest.raises(InvalidSeasonRules):
        SeasonRulesValidationFailure(
            season_id=uuid4(),
            source=make_source(),
            reason="   ",
        )

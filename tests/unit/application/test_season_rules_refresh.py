from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from uuid import uuid4

from tests.unit.application.test_season_rules_assembly import matching_api_values
from tests.unit.domain.football_data.test_season_rules_metadata import (
    rules_2026_27,
)

from fpl.application.season_rules import (
    SeasonRulesRefreshStatus,
    refresh_season_rules,
)
from fpl.domain.football_data import SeasonRulesSource
from fpl.infrastructure.persistence.memory import (
    InMemoryDatabase,
    InMemoryUnitOfWork,
)


def make_source() -> SeasonRulesSource:
    return SeasonRulesSource(
        provider="official-fpl-api",
        endpoint="https://fantasy.premierleague.com/api/bootstrap-static/",
        retrieved_at=datetime(2026, 12, 4, 20, 0, tzinfo=UTC),
    )


def test_the_first_successful_refresh_publishes_version_one() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )

    assert result.status is SeasonRulesRefreshStatus.PUBLISHED
    assert result.snapshot is not None
    assert result.snapshot.version == 1
    assert result.snapshot.change_summary == ()


def test_a_published_snapshot_records_source_and_provenance() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )

    assert result.snapshot is not None
    assert result.snapshot.source == make_source()
    assert result.snapshot.provenance


def test_an_unchanged_refresh_creates_no_new_version() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        first = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )
    with InMemoryUnitOfWork(database) as unit_of_work:
        second = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )

    assert second.status is SeasonRulesRefreshStatus.UNCHANGED
    assert second.snapshot is not None
    assert second.snapshot.version == 1
    assert first.snapshot is not None

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert len(unit_of_work.season_rules.list_versions(season_id)) == 1


def test_a_meaningful_change_publishes_the_next_version() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )

    changed = replace(
        rules_2026_27(),
        scoring=replace(rules_2026_27().scoring, assist=4),
    )
    changed_api = matching_api_values()
    changed_api["scoring.assist"] = 4

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=changed,
            api_values=changed_api,
            source=make_source(),
        )

    assert result.status is SeasonRulesRefreshStatus.PUBLISHED
    assert result.snapshot is not None
    assert result.snapshot.version == 2
    assert result.snapshot.change_summary == ("scoring.assist: 3 -> 4",)


def test_a_rejected_retrieval_preserves_the_last_valid_snapshot() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        first = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )

    conflicting = matching_api_values()
    conflicting["squad.size"] = 14

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=conflicting,
            source=make_source(),
        )

    assert result.status is SeasonRulesRefreshStatus.REJECTED
    assert result.snapshot is None
    assert result.failure is not None
    assert first.snapshot is not None

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.latest(season_id) == first.snapshot
        assert len(unit_of_work.season_rules.list_versions(season_id)) == 1


def test_a_rejected_retrieval_is_recorded_with_the_attempted_version() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )

    conflicting = matching_api_values()
    conflicting["scoring.assist"] = 9

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=conflicting,
            source=make_source(),
        )

    assert result.failure is not None
    assert result.failure.attempted_version == 2
    assert result.failure.reason

    with InMemoryUnitOfWork(database) as unit_of_work:
        failures = unit_of_work.validation_failures.list_for_season(season_id)
    assert failures == (result.failure,)


def test_a_rejected_first_retrieval_records_version_one_and_no_snapshot() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    conflicting = matching_api_values()
    conflicting["squad.size"] = 99

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=conflicting,
            source=make_source(),
        )

    assert result.status is SeasonRulesRefreshStatus.REJECTED
    assert result.failure is not None
    assert result.failure.attempted_version == 1

    with InMemoryUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.list_versions(season_id) == ()


def test_the_effective_period_is_preserved() -> None:
    database = InMemoryDatabase()
    season_id = uuid4()
    effective_from = datetime(2026, 8, 1, tzinfo=UTC)
    effective_until = datetime(2027, 6, 1, tzinfo=UTC)

    with InMemoryUnitOfWork(database) as unit_of_work:
        result = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=season_id,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
            effective_from=effective_from,
            effective_until=effective_until,
        )

    assert result.snapshot is not None
    assert result.snapshot.effective_from == effective_from
    assert result.snapshot.effective_until == effective_until


def test_versions_are_isolated_by_season() -> None:
    database = InMemoryDatabase()
    first_season = uuid4()
    second_season = uuid4()

    with InMemoryUnitOfWork(database) as unit_of_work:
        first = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=first_season,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )
        second = refresh_season_rules(
            unit_of_work=unit_of_work,
            season_id=second_season,
            supplement=rules_2026_27(),
            api_values=matching_api_values(),
            source=make_source(),
        )

    assert first.snapshot is not None
    assert second.snapshot is not None
    assert first.snapshot.season_id == first_season
    assert second.snapshot.season_id == second_season
    assert first.snapshot.version == second.snapshot.version == 1

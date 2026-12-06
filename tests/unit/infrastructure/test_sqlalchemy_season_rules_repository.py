from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from tests.unit.application.test_season_rules_assembly import matching_api_values
from tests.unit.domain.football_data.test_season_rules_metadata import (
    rules_2026_27,
)

from fpl.application.ports.season_rules import SeasonRulesValidationFailure
from fpl.application.season_rules import assemble_season_rules
from fpl.domain.football_data import (
    SeasonRules,
    SeasonRulesNotFound,
    SeasonRulesReference,
    SeasonRulesSource,
    SeasonRulesVersionConflict,
)
from fpl.infrastructure.database import SqlAlchemyDatabase, SqlAlchemyUnitOfWork


def make_engine() -> Engine:
    return create_engine(
        "sqlite+pysqlite:///:memory:",
        poolclass=StaticPool,
        connect_args={"check_same_thread": False},
    )


def make_database() -> SqlAlchemyDatabase:
    database = SqlAlchemyDatabase(make_engine())
    database.create_schema()
    return database


def make_source() -> SeasonRulesSource:
    return SeasonRulesSource(
        provider="official-fpl-api",
        endpoint="https://fantasy.premierleague.com/api/bootstrap-static/",
        retrieved_at=datetime(2026, 12, 5, 12, 0, tzinfo=UTC),
        payload_version="2026-12-05",
    )


def make_rules(
    season_id: UUID,
    *,
    version: int = 1,
    **overrides: object,
) -> SeasonRules:
    assembled = assemble_season_rules(rules_2026_27(), matching_api_values())
    values: dict[str, Any] = {
        "season_id": season_id,
        "version": version,
        "rules": assembled.rules,
        "source": make_source(),
        "effective_from": datetime(2026, 8, 1, tzinfo=UTC),
        "effective_until": datetime(2027, 6, 1, tzinfo=UTC),
        "change_summary": (),
        "provenance": assembled.provenance,
    }
    values.update(overrides)
    return SeasonRules(**values)


def make_failure(
    season_id: UUID,
    **overrides: object,
) -> SeasonRulesValidationFailure:
    values: dict[str, Any] = {
        "season_id": season_id,
        "source": make_source(),
        "reason": "squad.size: 14 != 15",
        "attempted_version": 2,
        "payload_fingerprint": "sha256:abc",
    }
    values.update(overrides)
    return SeasonRulesValidationFailure(**values)


def test_a_committed_snapshot_is_readable_from_a_new_unit_of_work() -> None:
    database = make_database()
    snapshot = make_rules(uuid4())

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(snapshot)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.get(
            SeasonRulesReference(season_id=snapshot.season_id, version=1)
        )

    assert loaded == snapshot


def test_all_snapshot_metadata_and_provenance_round_trip() -> None:
    database = make_database()
    snapshot = make_rules(uuid4())

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(snapshot)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.latest(snapshot.season_id)

    assert loaded.rules == snapshot.rules
    assert loaded.source == snapshot.source
    assert loaded.effective_from == snapshot.effective_from
    assert loaded.effective_until == snapshot.effective_until
    assert loaded.change_summary == snapshot.change_summary
    assert loaded.provenance == snapshot.provenance


def test_optional_metadata_round_trips_as_absent() -> None:
    database = make_database()
    snapshot = make_rules(
        uuid4(),
        source=None,
        effective_from=None,
        effective_until=None,
        provenance=(),
    )

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(snapshot)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.get(
            SeasonRulesReference(season_id=snapshot.season_id, version=1)
        )

    assert loaded == snapshot
    assert loaded.source is None
    assert loaded.provenance == ()


def test_a_change_summary_round_trips() -> None:
    database = make_database()
    snapshot = make_rules(
        uuid4(),
        change_summary=("scoring.assist: 3 -> 4", "squad.size: 15 -> 16"),
    )

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(snapshot)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.latest(snapshot.season_id)

    assert loaded.change_summary == (
        "scoring.assist: 3 -> 4",
        "squad.size: 15 -> 16",
    )


def test_uncommitted_changes_are_not_visible() -> None:
    database = make_database()
    season_id = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_rules(season_id))

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesNotFound):
            unit_of_work.season_rules.latest(season_id)


def test_an_exception_rolls_back_the_transaction() -> None:
    database = make_database()
    season_id = uuid4()

    with pytest.raises(RuntimeError):
        with SqlAlchemyUnitOfWork(database) as unit_of_work:
            unit_of_work.season_rules.add(make_rules(season_id))
            raise RuntimeError("workflow failed")

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesNotFound):
            unit_of_work.season_rules.latest(season_id)


def test_an_explicit_rollback_discards_changes() -> None:
    database = make_database()
    season_id = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_rules(season_id))
        unit_of_work.rollback()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesNotFound):
            unit_of_work.season_rules.latest(season_id)


def test_get_returns_the_exact_requested_version() -> None:
    database = make_database()
    season_id = uuid4()
    first = make_rules(season_id, version=1)
    second = make_rules(season_id, version=2)

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(first)
        unit_of_work.season_rules.add(second)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.get(
            SeasonRulesReference(season_id=season_id, version=1)
        )

    assert loaded == first


def test_get_raises_for_an_unknown_version() -> None:
    database = make_database()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesNotFound):
            unit_of_work.season_rules.get(
                SeasonRulesReference(season_id=uuid4(), version=1)
            )


def test_latest_raises_when_no_snapshot_exists() -> None:
    database = make_database()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesNotFound):
            unit_of_work.season_rules.latest(uuid4())


def test_latest_returns_the_highest_version() -> None:
    database = make_database()
    season_id = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_rules(season_id, version=1))
        unit_of_work.season_rules.add(make_rules(season_id, version=2))
        unit_of_work.season_rules.add(make_rules(season_id, version=3))
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.season_rules.latest(season_id)

    assert loaded.version == 3


def test_list_versions_is_ordered_by_version() -> None:
    database = make_database()
    season_id = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_rules(season_id, version=1))
        unit_of_work.season_rules.add(make_rules(season_id, version=2))
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        versions = unit_of_work.season_rules.list_versions(season_id)

    assert [rules.version for rules in versions] == [1, 2]


def test_add_rejects_a_duplicate_version() -> None:
    database = make_database()
    season_id = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_rules(season_id, version=1))
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesVersionConflict):
            unit_of_work.season_rules.add(make_rules(season_id, version=1))


def test_add_rejects_a_skipped_version() -> None:
    database = make_database()
    season_id = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_rules(season_id, version=1))
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(SeasonRulesVersionConflict):
            unit_of_work.season_rules.add(make_rules(season_id, version=3))


def test_add_rejects_a_non_snapshot_value() -> None:
    database = make_database()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(TypeError):
            unit_of_work.season_rules.add(object())  # pyright: ignore[reportArgumentType]


def test_versions_are_isolated_by_season() -> None:
    database = make_database()
    first_season = uuid4()
    second_season = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.season_rules.add(make_rules(first_season, version=1))
        unit_of_work.season_rules.add(make_rules(second_season, version=1))
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        assert unit_of_work.season_rules.latest(first_season).season_id == first_season
        assert (
            unit_of_work.season_rules.latest(second_season).season_id == second_season
        )


def test_validation_failures_are_recorded_in_insertion_order() -> None:
    database = make_database()
    season_id = uuid4()
    first = make_failure(season_id, reason="first")
    second = make_failure(season_id, reason="second")

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.validation_failures.add(first)
        unit_of_work.validation_failures.add(second)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        failures = unit_of_work.validation_failures.list_for_season(season_id)

    assert tuple(failure.reason for failure in failures) == ("first", "second")


def test_a_validation_failure_round_trips_its_fields() -> None:
    database = make_database()
    failure = make_failure(uuid4())

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.validation_failures.add(failure)
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        loaded = unit_of_work.validation_failures.list_for_season(failure.season_id)

    assert loaded == (failure,)


def test_validation_failures_are_isolated_by_season() -> None:
    database = make_database()
    first_season = uuid4()
    second_season = uuid4()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.validation_failures.add(make_failure(first_season))
        unit_of_work.validation_failures.add(make_failure(second_season))
        unit_of_work.commit()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        failures = unit_of_work.validation_failures.list_for_season(first_season)

    assert len(failures) == 1
    assert failures[0].season_id == first_season


def test_an_uncommitted_validation_failure_is_not_visible() -> None:
    database = make_database()
    failure = make_failure(uuid4())

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        unit_of_work.validation_failures.add(failure)

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        assert unit_of_work.validation_failures.list_for_season(failure.season_id) == ()


def test_commit_and_rollback_require_an_active_unit_of_work() -> None:
    database = make_database()
    unit_of_work = SqlAlchemyUnitOfWork(database)

    with pytest.raises(RuntimeError):
        unit_of_work.commit()
    with pytest.raises(RuntimeError):
        unit_of_work.rollback()


def test_a_unit_of_work_cannot_be_entered_twice() -> None:
    database = make_database()

    with SqlAlchemyUnitOfWork(database) as unit_of_work:
        with pytest.raises(RuntimeError):
            unit_of_work.__enter__()

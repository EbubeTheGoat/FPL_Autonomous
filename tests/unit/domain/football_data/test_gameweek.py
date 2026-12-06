from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from fpl.domain.football_data import Gameweek, InvalidGameweek


def utc_datetime(hour: int = 12) -> datetime:
    return datetime(2026, 8, 1, hour, 0, tzinfo=UTC)


def test_gameweek_belongs_to_one_season_and_has_a_deadline() -> None:
    gameweek_id = uuid4()
    season_id = uuid4()
    deadline = utc_datetime()

    gameweek = Gameweek(
        id=gameweek_id,
        season_id=season_id,
        number=1,
        deadline=deadline,
    )

    assert gameweek.id == gameweek_id
    assert gameweek.season_id == season_id
    assert gameweek.number == 1
    assert gameweek.deadline == deadline
    assert gameweek.deadline_changes == ()


def test_same_gameweek_number_in_different_seasons_is_distinct() -> None:
    first = Gameweek(
        id=uuid4(),
        season_id=uuid4(),
        number=1,
        deadline=utc_datetime(),
    )
    second = Gameweek(
        id=uuid4(),
        season_id=uuid4(),
        number=1,
        deadline=utc_datetime(),
    )

    assert first.number == second.number
    assert first.id != second.id
    assert first.season_id != second.season_id


def test_gameweek_number_must_be_positive() -> None:
    with pytest.raises(InvalidGameweek):
        Gameweek(id=uuid4(), season_id=uuid4(), number=0, deadline=utc_datetime())


def test_gameweek_deadline_must_be_timezone_aware() -> None:
    with pytest.raises(InvalidGameweek):
        Gameweek(
            id=uuid4(),
            season_id=uuid4(),
            number=1,
            deadline=datetime(2026, 8, 1, 12, 0),
        )


def test_gameweek_deadline_is_normalised_to_utc() -> None:
    local_time = datetime(
        2026,
        8,
        1,
        14,
        0,
        tzinfo=timezone(timedelta(hours=2)),
    )

    gameweek = Gameweek(
        id=uuid4(),
        season_id=uuid4(),
        number=1,
        deadline=local_time,
    )

    assert gameweek.deadline == datetime(2026, 8, 1, 12, 0, tzinfo=UTC)
    assert gameweek.deadline.utcoffset() == timedelta(0)


def test_rescheduling_preserves_the_previous_deadline_and_adds_history() -> None:
    original = Gameweek(
        id=uuid4(),
        season_id=uuid4(),
        number=1,
        deadline=utc_datetime(12),
    )
    new_deadline = utc_datetime(18)
    changed_at = utc_datetime(9)

    rescheduled = original.reschedule(new_deadline, changed_at)

    assert original.deadline == utc_datetime(12)
    assert original.deadline_changes == ()
    assert rescheduled.id == original.id
    assert rescheduled.deadline == new_deadline
    assert len(rescheduled.deadline_changes) == 1
    change = rescheduled.deadline_changes[0]
    assert change.previous_deadline == utc_datetime(12)
    assert change.new_deadline == new_deadline
    assert change.changed_at == changed_at


def test_repeated_rescheduling_keeps_every_prior_deadline() -> None:
    gameweek = Gameweek(
        id=uuid4(),
        season_id=uuid4(),
        number=1,
        deadline=utc_datetime(12),
    )

    first = gameweek.reschedule(utc_datetime(13), utc_datetime(9))
    second = first.reschedule(utc_datetime(14), utc_datetime(10))

    assert len(second.deadline_changes) == 2
    assert [change.new_deadline for change in second.deadline_changes] == [
        utc_datetime(13),
        utc_datetime(14),
    ]


def test_rescheduling_requires_a_timezone_aware_deadline() -> None:
    gameweek = Gameweek(
        id=uuid4(),
        season_id=uuid4(),
        number=1,
        deadline=utc_datetime(),
    )

    with pytest.raises(InvalidGameweek):
        gameweek.reschedule(datetime(2026, 8, 2, 12, 0), utc_datetime(9))


def test_rescheduling_requires_a_timezone_aware_change_timestamp() -> None:
    gameweek = Gameweek(
        id=uuid4(),
        season_id=uuid4(),
        number=1,
        deadline=utc_datetime(),
    )

    with pytest.raises(InvalidGameweek):
        gameweek.reschedule(utc_datetime(18), datetime(2026, 8, 1, 9, 0))

from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from fpl.domain.football_data import Fixture, InvalidFixture


def utc_datetime() -> datetime:
    return datetime(2026, 8, 15, 14, 0, tzinfo=UTC)


def make_fixture(**overrides: object) -> Fixture:
    values: dict[str, object] = {
        "id": uuid4(),
        "gameweek_id": uuid4(),
        "home_club_id": uuid4(),
        "away_club_id": uuid4(),
        "kickoff": utc_datetime(),
    }
    values.update(overrides)
    return Fixture(**values)  # type: ignore[arg-type]


def test_fixture_references_its_gameweek_and_both_clubs() -> None:
    gameweek_id = uuid4()
    home_club_id = uuid4()
    away_club_id = uuid4()

    fixture = make_fixture(
        gameweek_id=gameweek_id,
        home_club_id=home_club_id,
        away_club_id=away_club_id,
    )

    assert fixture.gameweek_id == gameweek_id
    assert fixture.home_club_id == home_club_id
    assert fixture.away_club_id == away_club_id
    assert fixture.kickoff == utc_datetime()


def test_two_fixtures_in_the_same_gameweek_have_distinct_identity() -> None:
    gameweek_id = uuid4()
    first = make_fixture(gameweek_id=gameweek_id)
    second = make_fixture(gameweek_id=gameweek_id)

    assert first.gameweek_id == second.gameweek_id
    assert first.id != second.id


def test_a_club_cannot_play_itself() -> None:
    club_id = uuid4()

    with pytest.raises(InvalidFixture):
        make_fixture(home_club_id=club_id, away_club_id=club_id)


def test_kickoff_must_be_timezone_aware_when_present() -> None:
    with pytest.raises(InvalidFixture):
        make_fixture(kickoff=datetime(2026, 8, 15, 14, 0))


def test_kickoff_is_normalised_to_utc() -> None:
    local_kickoff = datetime(
        2026,
        8,
        15,
        16,
        0,
        tzinfo=timezone(timedelta(hours=2)),
    )

    fixture = make_fixture(kickoff=local_kickoff)

    assert fixture.kickoff == datetime(2026, 8, 15, 14, 0, tzinfo=UTC)


def test_kickoff_may_be_unknown() -> None:
    fixture = make_fixture(kickoff=None)

    assert fixture.kickoff is None

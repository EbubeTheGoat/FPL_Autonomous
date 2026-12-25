from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from fpl.prototype.notify_schedule import (
    is_due_for_send,
    next_deadline,
    next_gameweek,
    should_send_now,
)


def test_should_send_true_within_window() -> None:
    deadline = datetime(2026, 12, 19, 11, 0, tzinfo=UTC)
    now = deadline - timedelta(hours=24) + timedelta(minutes=5)
    assert should_send_now(deadline=deadline, now_utc=now, window_minutes=15) is True


def test_should_send_false_outside_window() -> None:
    deadline = datetime(2026, 12, 19, 11, 0, tzinfo=UTC)
    now = deadline - timedelta(hours=24) - timedelta(minutes=20)
    assert should_send_now(deadline=deadline, now_utc=now, window_minutes=15) is False


def test_should_send_false_if_deadline_missing() -> None:
    result = should_send_now(
        deadline=None, now_utc=datetime.now(UTC), window_minutes=15
    )
    assert result is False


def test_should_send_supports_custom_lead() -> None:
    deadline = datetime(2026, 12, 19, 11, 0, tzinfo=UTC)
    now = deadline - timedelta(minutes=90)
    result = should_send_now(
        deadline=deadline,
        now_utc=now,
        window_minutes=15,
        lead=timedelta(minutes=90),
    )
    assert result is True


def test_next_deadline_uses_is_next_event() -> None:
    payload = {
        "events": [
            {
                "id": 16,
                "is_next": True,
                "finished": False,
                "deadline_time": "2026-12-19T11:00:00Z",
            },
            {
                "id": 17,
                "is_next": False,
                "finished": False,
                "deadline_time": "2026-12-26T11:00:00Z",
            },
        ]
    }
    assert next_deadline(payload) == datetime(2026, 12, 19, 11, 0, tzinfo=UTC)


def test_next_deadline_falls_back_to_first_unfinished() -> None:
    payload = {
        "events": [
            {
                "id": 15,
                "is_next": False,
                "finished": True,
                "deadline_time": "2026-12-12T11:00:00Z",
            },
            {
                "id": 16,
                "is_next": False,
                "finished": False,
                "deadline_time": "2026-12-19T11:00:00Z",
            },
        ]
    }
    assert next_deadline(payload) == datetime(2026, 12, 19, 11, 0, tzinfo=UTC)


def test_next_deadline_none_when_no_unfinished_event() -> None:
    payload = {
        "events": [
            {
                "id": 38,
                "is_next": False,
                "finished": True,
                "deadline_time": "2027-05-24T15:00:00Z",
            },
        ]
    }
    assert next_deadline(payload) is None


def test_next_gameweek_uses_is_next_event() -> None:
    payload = {
        "events": [
            {"id": 16, "is_next": True, "finished": False},
            {"id": 17, "is_next": False, "finished": False},
        ]
    }
    assert next_gameweek(payload) == 16


def test_next_gameweek_falls_back_to_first_unfinished() -> None:
    payload = {
        "events": [
            {"id": 15, "is_next": False, "finished": True},
            {"id": 16, "is_next": False, "finished": False},
        ]
    }
    assert next_gameweek(payload) == 16


def test_next_gameweek_none_when_no_unfinished_event() -> None:
    payload = {"events": [{"id": 38, "is_next": False, "finished": True}]}
    assert next_gameweek(payload) is None


def test_is_due_before_lead_window_is_false() -> None:
    deadline = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    now = deadline - timedelta(hours=30)
    assert is_due_for_send(deadline=deadline, now_utc=now) is False


def test_is_due_at_lead_moment_is_true() -> None:
    deadline = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    now = deadline - timedelta(hours=24)
    assert is_due_for_send(deadline=deadline, now_utc=now) is True


def test_is_due_hours_after_lead_is_true() -> None:
    # The point of the change: a late check (GitHub cron dropped the exact
    # 24h slot) must still send later the same day.
    deadline = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    now = deadline - timedelta(hours=3)
    assert is_due_for_send(deadline=deadline, now_utc=now) is True


def test_is_due_inside_cutoff_is_false() -> None:
    deadline = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    now = deadline - timedelta(minutes=30)
    assert is_due_for_send(deadline=deadline, now_utc=now) is False


def test_is_due_after_deadline_is_false() -> None:
    deadline = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    assert is_due_for_send(deadline=deadline, now_utc=deadline) is False
    assert (
        is_due_for_send(deadline=deadline, now_utc=deadline + timedelta(hours=1))
        is False
    )


def test_is_due_missing_deadline_is_false() -> None:
    assert is_due_for_send(deadline=None) is False


def test_is_due_rejects_cutoff_not_before_lead() -> None:
    deadline = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    with pytest.raises(ValueError, match="cutoff"):
        is_due_for_send(
            deadline=deadline,
            lead=timedelta(hours=1),
            cutoff=timedelta(hours=2),
        )


def test_should_send_rejects_negative_lead() -> None:
    deadline = datetime(2026, 12, 19, 11, 0, tzinfo=UTC)
    with pytest.raises(ValueError, match="lead"):
        should_send_now(deadline=deadline, lead=timedelta(hours=-1))

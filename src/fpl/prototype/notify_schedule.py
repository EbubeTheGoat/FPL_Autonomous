"""Schedule helper: decide whether to send a reminder before the deadline.

The default lead is 24 hours so transfer advice arrives with time to act;
callers can pass a different ``lead`` (e.g. 90 minutes) if they want the
old last-minute reminder instead.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any


def _parse_deadline(deadline: Any) -> datetime | None:
    if deadline is None:
        return None
    if isinstance(deadline, datetime):
        dt = deadline
    else:
        text = str(deadline).strip()
        if not text or text.lower() == "unknown":
            return None
        # Support ISO 8601, including trailing Z
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(text)
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def _next_event(payload: Mapping[str, Any]) -> Mapping[str, Any] | None:
    events = payload.get("events")
    if not isinstance(events, list):
        return None
    candidates = [e for e in events if isinstance(e, Mapping)]
    chosen = next((e for e in candidates if e.get("is_next")), None)
    if chosen is None:
        chosen = next((e for e in candidates if not e.get("finished")), None)
    return chosen


def next_gameweek(payload: Mapping[str, Any]) -> int | None:
    """Return the number of the next gameweek in a bootstrap-static payload.

    Uses the same selection as :func:`next_deadline` (``is_next`` first,
    otherwise first unfinished). Used to check whether a manually supplied
    free-transfer slot is bound to the upcoming gameweek or has expired
    with a previous one. Returns None when no unfinished event exists.
    """
    chosen = _next_event(payload)
    if chosen is None:
        return None
    number = chosen.get("id")
    if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
        return None
    return number


def next_deadline(payload: Mapping[str, Any]) -> datetime | None:
    """Return the deadline of the next gameweek in a bootstrap-static payload.

    Prefers the event flagged ``is_next``; otherwise the first unfinished
    event. Returns None when no unfinished event has a parseable
    ``deadline_time``. Used to gate plan regeneration on the *live* deadline
    rather than a committed plan file.
    """
    chosen = _next_event(payload)
    if chosen is None:
        return None
    return _parse_deadline(chosen.get("deadline_time"))


def is_due_for_send(
    *,
    deadline: datetime | str | None,
    now_utc: datetime | None = None,
    lead: timedelta = timedelta(hours=24),
    cutoff: timedelta = timedelta(hours=1),
) -> bool:
    """Return True from ``deadline-lead`` until ``deadline-cutoff``.

    Unlike :func:`should_send_now`'s symmetric window, this is a one-sided
    window: GitHub's scheduled runs are unreliable (frequently hours late
    or dropped), so a run that fires *after* the ideal send moment must
    still send instead of missing the gameweek entirely. Callers dedupe
    per gameweek (e.g. a cache marker) so later runs don't resend.
    """
    if cutoff < timedelta(0) or lead <= cutoff:
        raise ValueError("cutoff must be before lead and not negative")
    dl = _parse_deadline(deadline)
    if dl is None:
        return False
    now = now_utc or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    now = now.astimezone(UTC)
    return dl - lead <= now < dl - cutoff


def should_send_now(
    *,
    deadline: datetime | str | None,
    now_utc: datetime | None = None,
    window_minutes: int = 15,
    lead: timedelta = timedelta(hours=24),
) -> bool:
    """Return True if now is within (deadline-lead ± window_minutes).

    ``lead`` defaults to 24 hours (transfer advice a day before the
    deadline); a negative lead is rejected.
    """
    if lead < timedelta(0):
        raise ValueError("lead must not be negative")
    dl = _parse_deadline(deadline)
    if dl is None:
        return False
    now = now_utc or datetime.now(UTC)
    if now.tzinfo is None:
        now = now.replace(tzinfo=UTC)
    now = now.astimezone(UTC)
    target = dl - lead
    delta = abs(now - target)
    return delta <= timedelta(minutes=window_minutes)

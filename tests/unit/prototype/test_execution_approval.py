from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from fpl.prototype.execution import (
    ApprovalError,
    ApprovalService,
    TransferAction,
)

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
DEADLINE = datetime(2026, 12, 19, 11, 30, tzinfo=UTC)


def _action(*, in_id: int = 99) -> TransferAction:
    return TransferAction(
        out_id=8,
        in_id=in_id,
        out_name="Charlie",
        in_name="Delta",
        in_position="MID",
        out_selling_price=Decimal("7.5"),
        in_price=Decimal("8.0"),
        hit=0,
    )


def test_issue_and_consume_accepts_the_matching_plan() -> None:
    service = ApprovalService(clock=lambda: NOW)
    action = _action()

    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )
    service.consume(
        token,
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
    )

    assert token.expires_at == DEADLINE - timedelta(minutes=10)
    assert token.actor == "owner"


def test_token_is_single_use() -> None:
    service = ApprovalService(clock=lambda: NOW)
    action = _action()
    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )
    service.consume(token, plan_digest="plan-a", actions=[action], gameweek=16)

    with pytest.raises(ApprovalError, match="already"):
        service.consume(token, plan_digest="plan-a", actions=[action], gameweek=16)


def test_expired_token_is_rejected() -> None:
    now = [NOW]
    service = ApprovalService(clock=lambda: now[0])
    action = _action()
    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )

    now[0] = token.expires_at

    with pytest.raises(ApprovalError, match="expired"):
        service.consume(token, plan_digest="plan-a", actions=[action], gameweek=16)


def test_plan_change_invalidates_the_token() -> None:
    service = ApprovalService(clock=lambda: NOW)
    action = _action()
    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )

    with pytest.raises(ApprovalError, match="plan"):
        service.consume(token, plan_digest="plan-b", actions=[action], gameweek=16)


def test_action_change_invalidates_the_token() -> None:
    service = ApprovalService(clock=lambda: NOW)
    token = service.issue(
        plan_digest="plan-a",
        actions=[_action()],
        gameweek=16,
        deadline=DEADLINE,
    )

    with pytest.raises(ApprovalError, match="actions"):
        service.consume(
            token,
            plan_digest="plan-a",
            actions=[_action(in_id=100)],
            gameweek=16,
        )


def test_gameweek_change_invalidates_the_token() -> None:
    service = ApprovalService(clock=lambda: NOW)
    action = _action()
    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )

    with pytest.raises(ApprovalError, match="gameweek"):
        service.consume(token, plan_digest="plan-a", actions=[action], gameweek=17)


def test_issue_rejects_a_deadline_inside_the_safety_margin() -> None:
    service = ApprovalService(clock=lambda: NOW)

    with pytest.raises(ApprovalError, match="deadline"):
        service.issue(
            plan_digest="plan-a",
            actions=[_action()],
            gameweek=16,
            deadline=NOW + timedelta(minutes=5),
        )


def test_issue_requires_a_deadline() -> None:
    service = ApprovalService(clock=lambda: NOW)

    with pytest.raises(ApprovalError, match="deadline"):
        service.issue(
            plan_digest="plan-a",
            actions=[_action()],
            gameweek=16,
            deadline=None,
        )


def test_issue_rejects_a_naive_deadline() -> None:
    service = ApprovalService(clock=lambda: NOW)

    with pytest.raises(ApprovalError, match="timezone"):
        service.issue(
            plan_digest="plan-a",
            actions=[_action()],
            gameweek=16,
            deadline=datetime(2026, 12, 19, 11, 30),
        )


def test_unknown_token_is_rejected() -> None:
    service = ApprovalService(clock=lambda: NOW)
    action = _action()
    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )
    other = ApprovalService(clock=lambda: NOW)

    with pytest.raises(ApprovalError, match="unknown"):
        other.consume(token, plan_digest="plan-a", actions=[action], gameweek=16)


def test_in_position_change_invalidates_the_token() -> None:
    service = ApprovalService(clock=lambda: NOW)
    action = _action()
    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )

    with pytest.raises(ApprovalError, match="actions"):
        service.consume(
            token,
            plan_digest="plan-a",
            actions=[replace(action, in_position="FWD")],
            gameweek=16,
        )


def test_tampered_token_is_rejected() -> None:
    service = ApprovalService(clock=lambda: NOW)
    action = _action()
    token = service.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=16,
        deadline=DEADLINE,
    )

    with pytest.raises(ApprovalError, match="unknown"):
        service.consume(
            replace(token, gameweek=17),
            plan_digest="plan-a",
            actions=[action],
            gameweek=16,
        )

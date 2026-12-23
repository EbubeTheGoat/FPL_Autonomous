"""Single-use approval tokens bound to one plan version and action list.

An approval is only meaningful for the exact plan the owner saw. Tokens carry
the plan digest, the digest of the ordered action list, the target gameweek and
an expiry before the official deadline. Re-issuing a plan, editing an action or
waiting past the expiry invalidates the token.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from fpl.prototype.execution.contracts import (
    Action,
    ApprovalError,
    actions_digest,
)

DEFAULT_SAFETY_MARGIN = timedelta(minutes=10)


def _utc_now() -> datetime:
    return datetime.now(tz=UTC)


@dataclass(frozen=True)
class ApprovalToken:
    """A single-use approval for one plan version and action list."""

    token_id: str
    plan_digest: str
    actions_digest: str
    gameweek: int
    expires_at: datetime
    actor: str


class ApprovalService:
    """Issues and consumes approval tokens.

    The service keeps the tokens it issued. A token from another service (or a
    reconstructed token with the same identifier) is rejected as unknown, and a
    token can be consumed at most once.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = _utc_now,
        safety_margin: timedelta = DEFAULT_SAFETY_MARGIN,
        actor: str = "owner",
    ) -> None:
        if safety_margin < timedelta(0):
            raise ApprovalError("the approval safety margin must not be negative")
        if not actor:
            raise ApprovalError("an approving actor is required")
        self._clock = clock
        self._safety_margin = safety_margin
        self._actor = actor
        self._issued: dict[str, ApprovalToken] = {}
        self._consumed: set[str] = set()
        self._counter = 0

    def issue(
        self,
        *,
        plan_digest: str,
        actions: Sequence[Action],
        gameweek: int,
        deadline: datetime | None,
    ) -> ApprovalToken:
        """Issue a token for the current plan version and action list."""
        if deadline is None:
            raise ApprovalError("an approval deadline is required")
        if deadline.tzinfo is None:
            raise ApprovalError("the approval deadline must be timezone-aware")
        if not plan_digest:
            raise ApprovalError("a plan digest is required")
        if gameweek < 1:
            raise ApprovalError("the approval gameweek must be positive")
        if not actions:
            raise ApprovalError("an approval must cover at least one action")

        now = self._clock()
        expires_at = deadline - self._safety_margin
        if expires_at <= now:
            raise ApprovalError(
                "the approval deadline is already inside the safety margin"
            )

        self._counter += 1
        token = ApprovalToken(
            token_id=f"approval-{self._counter}",
            plan_digest=plan_digest,
            actions_digest=actions_digest(actions),
            gameweek=gameweek,
            expires_at=expires_at,
            actor=self._actor,
        )
        self._issued[token.token_id] = token
        return token

    def consume(
        self,
        token: ApprovalToken,
        *,
        plan_digest: str,
        actions: Sequence[Action],
        gameweek: int,
    ) -> ApprovalToken:
        """Validate and spend ``token``, returning it when it is valid."""
        if not isinstance(token, ApprovalToken):
            raise ApprovalError("unknown approval token")
        known = self._issued.get(token.token_id)
        if known is None or known != token:
            raise ApprovalError("unknown approval token")
        if token.token_id in self._consumed:
            raise ApprovalError("approval token already consumed")
        if self._clock() >= token.expires_at:
            raise ApprovalError("approval token expired")
        if token.plan_digest != plan_digest:
            raise ApprovalError("approval token was issued for a different plan")
        if token.actions_digest != actions_digest(actions):
            raise ApprovalError("approval token was issued for different actions")
        if token.gameweek != gameweek:
            raise ApprovalError("approval token was issued for a different gameweek")

        self._consumed.add(token.token_id)
        return token

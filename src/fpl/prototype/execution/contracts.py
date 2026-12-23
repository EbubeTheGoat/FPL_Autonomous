"""Contracts and digests for agent-operated FPL execution (ADR 008).

These types are deliberately free of browser, HTTP and FPL specifics. The
browser driver and the agent toolbelt exchange them, and the approval service
hashes them so an approval can be tied to one exact plan version.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

POSITIONS: tuple[str, ...] = ("GK", "DEF", "MID", "FWD")


class ExecutionError(Exception):
    """Base class for execution failures."""


class PreflightError(ExecutionError):
    """Raised when live state does not match the approved plan assumptions."""


class ApprovalError(ExecutionError):
    """Raised when an approval token is missing, stale, altered or reused."""


class ToolbeltError(ExecutionError):
    """Raised when a toolbelt call is out of order or not allowed."""


class DriverRejected(ExecutionError):
    """Raised by a driver when FPL explicitly rejected an action."""


class DriverTimeout(ExecutionError):
    """Raised by a driver when an action's outcome is not proven."""


class ExecutionOutcome(StrEnum):
    """The only outcomes the orchestrator accepts."""

    CONFIRMED = "confirmed"
    FAILED = "failed"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class OwnedPlayer:
    """An owned player with the exact selling price the plan used."""

    element_id: int
    name: str
    position: str
    selling_price: Decimal

    def __post_init__(self) -> None:
        if self.element_id < 1:
            raise ExecutionError("element id must be positive")
        if self.position not in POSITIONS:
            raise ExecutionError(f"unknown position: {self.position}")
        if self.selling_price < 0:
            raise ExecutionError("selling price must not be negative")


@dataclass(frozen=True)
class TeamState:
    """Authenticated team state needed to validate and reconcile execution."""

    gameweek: int
    squad: tuple[OwnedPlayer, ...]
    bank: Decimal
    free_transfers: int
    active_chip: str | None
    deadline: datetime | None

    def __post_init__(self) -> None:
        if self.gameweek < 1:
            raise ExecutionError("gameweek must be positive")
        if self.bank < 0:
            raise ExecutionError("bank must not be negative")
        if self.free_transfers < 0:
            raise ExecutionError("free transfers must not be negative")
        element_ids = [player.element_id for player in self.squad]
        if len(element_ids) != len(set(element_ids)):
            raise ExecutionError("squad contains duplicate element ids")
        if self.deadline is not None and self.deadline.tzinfo is None:
            raise ExecutionError("deadline must be timezone-aware")

    def squad_ids(self) -> frozenset[int]:
        return frozenset(player.element_id for player in self.squad)

    def player(self, element_id: int) -> OwnedPlayer:
        for player in self.squad:
            if player.element_id == element_id:
                return player
        raise ToolbeltError(f"player {element_id} is not in the squad")


@dataclass(frozen=True)
class TransferAction:
    """One planned transfer with the prices the plan was approved with."""

    out_id: int
    in_id: int
    out_name: str
    in_name: str
    in_position: str
    out_selling_price: Decimal
    in_price: Decimal
    hit: int

    def __post_init__(self) -> None:
        if self.out_id == self.in_id:
            raise ExecutionError("a transfer cannot sell and buy the same player")
        if self.in_position not in POSITIONS:
            raise ExecutionError(f"unknown position: {self.in_position}")
        if self.out_selling_price < 0 or self.in_price < 0:
            raise ExecutionError("transfer prices must not be negative")
        if self.hit < 0:
            raise ExecutionError("transfer hit must not be negative")


@dataclass(frozen=True)
class LineupAction:
    """One planned lineup, captain and vice-captain submission."""

    starters: tuple[int, ...]
    captain: int
    vice_captain: int


@dataclass(frozen=True)
class TransferSummary:
    """What the transfer page showed immediately before confirmation."""

    out_id: int
    in_id: int
    out_selling_price: Decimal
    in_price: Decimal
    hit: int
    bank_after: Decimal


@dataclass(frozen=True)
class LineupState:
    """The lineup the team page reported after a submission."""

    starters: tuple[int, ...]
    captain: int
    vice_captain: int


@dataclass(frozen=True)
class ExecutionResult:
    """A recorded outcome. ``UNCERTAIN`` always requires human inspection."""

    outcome: ExecutionOutcome
    detail: str
    observed: TeamState | LineupState | None


Action = TransferAction | LineupAction


def _json_default(value: object) -> object:
    if isinstance(value, Decimal):
        return str(value)
    raise TypeError(f"cannot serialise {type(value).__name__}")


def canonical_digest(payload: object) -> str:
    """Return a stable SHA-256 digest for a JSON-compatible payload."""
    text = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        default=_json_default,
    )
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def action_payload(action: Action) -> dict[str, object]:
    """Return the canonical, hashable representation of one action."""
    if isinstance(action, TransferAction):
        return {
            "kind": "transfer",
            "out_id": action.out_id,
            "in_id": action.in_id,
            "out_name": action.out_name,
            "in_name": action.in_name,
            "in_position": action.in_position,
            "out_selling_price": action.out_selling_price,
            "in_price": action.in_price,
            "hit": action.hit,
        }
    return {
        "kind": "lineup",
        "starters": list(action.starters),
        "captain": action.captain,
        "vice_captain": action.vice_captain,
    }


def actions_digest(actions: Iterable[Action]) -> str:
    """Return the digest of an ordered action list."""
    return canonical_digest([action_payload(action) for action in actions])


def plan_digest(plan: Mapping[str, Any]) -> str:
    """Return the digest of a JSON plan document."""
    return canonical_digest(dict(plan))

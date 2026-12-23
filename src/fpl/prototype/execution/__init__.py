"""Execution contracts for agent-operated FPL changes (ADR 008).

Only the contract, approval service and verification toolbelt are implemented.
There is no browser driver and no live write path: execution remains limited to
the read-only prototype until a driver is added behind an approved decision.
"""

from __future__ import annotations

from fpl.prototype.execution.approval import ApprovalService, ApprovalToken
from fpl.prototype.execution.contracts import (
    Action,
    ApprovalError,
    DriverRejected,
    DriverTimeout,
    ExecutionError,
    ExecutionOutcome,
    ExecutionResult,
    LineupAction,
    LineupState,
    OwnedPlayer,
    PreflightError,
    TeamState,
    ToolbeltError,
    TransferAction,
    TransferSummary,
    action_payload,
    actions_digest,
    canonical_digest,
    plan_digest,
)
from fpl.prototype.execution.toolbelt import (
    DryRunDriver,
    ExecutionDriver,
    ExecutionToolbelt,
)

__all__ = [
    "Action",
    "ApprovalError",
    "ApprovalService",
    "ApprovalToken",
    "DriverRejected",
    "DriverTimeout",
    "DryRunDriver",
    "ExecutionDriver",
    "ExecutionError",
    "ExecutionOutcome",
    "ExecutionResult",
    "ExecutionToolbelt",
    "LineupAction",
    "LineupState",
    "OwnedPlayer",
    "PreflightError",
    "TeamState",
    "ToolbeltError",
    "TransferAction",
    "TransferSummary",
    "action_payload",
    "actions_digest",
    "canonical_digest",
    "plan_digest",
]

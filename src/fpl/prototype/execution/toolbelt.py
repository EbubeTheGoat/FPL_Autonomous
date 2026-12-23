"""Verification toolbelt for agent-operated FPL execution (ADR 008).

The agent decides the sequence of steps; this toolbelt enforces the dangerous
facts: the authenticated state, the exact player and price, the squad balance,
the approval token and the read-back after submission. Any mismatch raises
before the irreversible action, and any ambiguity is reported as ``UNCERTAIN``
without a retry.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Protocol

from fpl.prototype.execution.approval import ApprovalService, ApprovalToken
from fpl.prototype.execution.contracts import (
    DriverRejected,
    DriverTimeout,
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
)
from fpl.prototype.optimiser import PrototypeRules


def _utc_now() -> datetime:
    return datetime.now(tz=UTC)


class ExecutionDriver(Protocol):
    """The browser operations the toolbelt is allowed to perform."""

    def read_team_state(self) -> TeamState: ...

    def open_transfers(self) -> None: ...

    def select_out(self, player_id: int) -> None: ...

    def select_in(self, player_id: int) -> None: ...

    def read_transfer_summary(self) -> TransferSummary: ...

    def confirm_transfer(self) -> None: ...

    def open_lineup(self) -> None: ...

    def set_lineup(
        self,
        starters: tuple[int, ...],
        captain: int,
        vice_captain: int,
    ) -> None: ...

    def submit_lineup(self) -> None: ...

    def read_back_state(self) -> TeamState: ...

    def read_back_lineup(self) -> LineupState: ...

    def screenshot(self, label: str) -> None: ...


class DryRunDriver:
    """A driver that can stage and screenshot but can never perform a write.

    Rehearsals must use this wrapper. It refuses confirmation even when called
    directly, without the toolbelt, so a dry run cannot reach the irreversible
    part of the FPL transfers or pick-team flow.
    """

    def __init__(self, driver: ExecutionDriver) -> None:
        self._driver = driver

    def read_team_state(self) -> TeamState:
        return self._driver.read_team_state()

    def open_transfers(self) -> None:
        self._driver.open_transfers()

    def select_out(self, player_id: int) -> None:
        self._driver.select_out(player_id)

    def select_in(self, player_id: int) -> None:
        self._driver.select_in(player_id)

    def read_transfer_summary(self) -> TransferSummary:
        return self._driver.read_transfer_summary()

    def confirm_transfer(self) -> None:
        raise ToolbeltError("dry-run driver cannot confirm transfers")

    def open_lineup(self) -> None:
        self._driver.open_lineup()

    def set_lineup(
        self,
        starters: tuple[int, ...],
        captain: int,
        vice_captain: int,
    ) -> None:
        self._driver.set_lineup(starters, captain, vice_captain)

    def submit_lineup(self) -> None:
        raise ToolbeltError("dry-run driver cannot submit lineups")

    def read_back_state(self) -> TeamState:
        return self._driver.read_back_state()

    def read_back_lineup(self) -> LineupState:
        return self._driver.read_back_lineup()

    def screenshot(self, label: str) -> None:
        self._driver.screenshot(label)


class ExecutionToolbelt:
    """A bounded set of verified execution steps for one plan run."""

    def __init__(
        self,
        *,
        driver: ExecutionDriver,
        approvals: ApprovalService,
        plan_digest: str,
        expected_state: TeamState,
        clock: Callable[[], datetime] = _utc_now,
        safety_margin: timedelta = timedelta(minutes=10),
        rules: PrototypeRules | None = None,
        dry_run: bool = False,
    ) -> None:
        self._driver = driver
        self._approvals = approvals
        self._plan_digest = plan_digest
        self._expected_state = expected_state
        self._clock = clock
        self._safety_margin = safety_margin
        self._rules = rules or PrototypeRules()
        self._dry_run = dry_run
        self._state: TeamState | None = None
        self._staged_transfer: TransferAction | None = None
        self._staged_lineup: LineupAction | None = None
        self._transfer_attempted = False
        self._lineup_attempted = False

    # -- preflight ---------------------------------------------------------

    def preflight(self) -> TeamState:
        """Read authenticated state and abort on any material mismatch."""
        observed = self._driver.read_team_state()
        expected = self._expected_state

        if observed.gameweek != expected.gameweek:
            raise PreflightError("the gameweek changed since the plan was generated")
        if observed.squad_ids() != expected.squad_ids():
            raise PreflightError("the squad changed since the plan was generated")

        expected_prices = {
            player.element_id: player.selling_price for player in expected.squad
        }
        for player in observed.squad:
            if player.selling_price != expected_prices[player.element_id]:
                raise PreflightError(f"the selling price changed for {player.name}")

        if observed.bank != expected.bank:
            raise PreflightError(
                "the bank balance changed since the plan was generated"
            )
        if observed.free_transfers != expected.free_transfers:
            raise PreflightError(
                "the number of free transfers changed since the plan was generated"
            )
        if observed.deadline is None:
            raise PreflightError("the gameweek deadline is unknown")
        if observed.deadline != expected.deadline:
            raise PreflightError(
                "the gameweek deadline changed since the plan was generated"
            )
        if self._clock() >= observed.deadline - self._safety_margin:
            raise PreflightError("the gameweek deadline is too close to execute safely")
        if observed.active_chip is not None:
            raise PreflightError("an active chip blocks automated execution")

        self._state = observed
        return observed

    # -- transfers ---------------------------------------------------------

    def stage_transfer(self, action: TransferAction) -> TransferSummary:
        """Select the planned players and verify the page summary."""
        state = self._require_state()
        if self._staged_transfer is not None:
            raise ToolbeltError("only one transfer may be staged in a single run")

        out_player = state.player(action.out_id)
        if out_player.selling_price != action.out_selling_price:
            raise ToolbeltError(
                "the outgoing player's selling price does not match the "
                "authenticated team state"
            )
        if action.in_id in state.squad_ids():
            raise ToolbeltError("the incoming player is already in the squad")
        self._check_balance(action)
        if state.bank + action.out_selling_price < action.in_price:
            raise ToolbeltError("the transfer is not affordable")

        self._driver.open_transfers()
        self._driver.select_out(action.out_id)
        self._driver.select_in(action.in_id)
        summary = self._driver.read_transfer_summary()
        self._check_summary(action, summary)
        self._driver.screenshot("transfer-staged")

        self._staged_transfer = action
        return summary

    def execute_transfer(
        self,
        action: TransferAction,
        token: ApprovalToken,
    ) -> ExecutionResult:
        """Confirm the staged transfer once, then read the result back."""
        if self._dry_run:
            raise ToolbeltError("dry-run toolbelt cannot confirm transfers")
        state = self._require_state()
        if self._transfer_attempted:
            raise ToolbeltError("this transfer has already been attempted")
        if self._staged_transfer is None:
            raise ToolbeltError("a transfer must be staged before execution")
        if action != self._staged_transfer:
            raise ToolbeltError("the action does not match the staged transfer")

        self._approvals.consume(
            token,
            plan_digest=self._plan_digest,
            actions=[action],
            gameweek=state.gameweek,
        )
        self._transfer_attempted = True

        expected_after = self._expected_after_transfer(action)
        rejected = False
        detail = ""
        try:
            self._driver.confirm_transfer()
        except DriverRejected as exc:
            rejected = True
            detail = f"the transfer was rejected: {exc}"
        except DriverTimeout as exc:
            detail = f"the confirmation timed out: {exc}"

        observed = self._driver.read_back_state()
        self._driver.screenshot("after-execution")

        if rejected:
            return ExecutionResult(ExecutionOutcome.FAILED, detail, observed)
        if observed == expected_after:
            return ExecutionResult(
                ExecutionOutcome.CONFIRMED,
                detail or "the transfer is confirmed",
                observed,
            )
        return ExecutionResult(
            ExecutionOutcome.UNCERTAIN,
            detail or ("the official squad does not match the expected result"),
            observed,
        )

    def _expected_after_transfer(self, action: TransferAction) -> TeamState:
        state = self._require_state()
        squad = tuple(
            player for player in state.squad if player.element_id != action.out_id
        ) + (
            OwnedPlayer(
                action.in_id,
                action.in_name,
                action.in_position,
                action.in_price,
            ),
        )
        return TeamState(
            gameweek=state.gameweek,
            squad=squad,
            bank=state.bank + action.out_selling_price - action.in_price,
            free_transfers=max(0, state.free_transfers - 1),
            active_chip=state.active_chip,
            deadline=state.deadline,
        )

    def _check_balance(self, action: TransferAction) -> None:
        state = self._require_state()
        counts = Counter(player.position for player in state.squad)
        out_player = state.player(action.out_id)
        counts[out_player.position] -= 1
        counts[action.in_position] += 1
        expected = {
            "GK": self._rules.goalkeepers,
            "DEF": self._rules.defenders,
            "MID": self._rules.midfielders,
            "FWD": self._rules.forwards,
        }
        for position, required in expected.items():
            if counts.get(position, 0) != required:
                raise ToolbeltError("the transfer breaks the squad position balance")

    def _check_summary(
        self,
        action: TransferAction,
        summary: TransferSummary,
    ) -> None:
        state = self._require_state()
        expected_bank = state.bank + action.out_selling_price - action.in_price
        if (
            summary.out_id != action.out_id
            or summary.in_id != action.in_id
            or summary.out_selling_price != action.out_selling_price
            or summary.in_price != action.in_price
            or summary.hit != action.hit
            or summary.bank_after != expected_bank
        ):
            raise ToolbeltError("the transfer summary does not match the approved plan")

    # -- lineups -----------------------------------------------------------

    def stage_lineup(self, action: LineupAction) -> None:
        """Validate the formation and stage the lineup without submitting."""
        self._require_state()
        if self._staged_lineup is not None:
            raise ToolbeltError("only one lineup may be staged in a single run")
        self._check_lineup(action)
        self._driver.open_lineup()
        self._driver.set_lineup(
            action.starters,
            action.captain,
            action.vice_captain,
        )
        self._driver.screenshot("lineup-staged")
        self._staged_lineup = action

    def submit_lineup(self, token: ApprovalToken) -> ExecutionResult:
        """Submit the staged lineup once, then read the result back."""
        if self._dry_run:
            raise ToolbeltError("dry-run toolbelt cannot submit lineups")
        state = self._require_state()
        if self._lineup_attempted:
            raise ToolbeltError("this lineup has already been submitted")
        if self._staged_lineup is None:
            raise ToolbeltError("a lineup must be staged before submission")

        action = self._staged_lineup
        self._approvals.consume(
            token,
            plan_digest=self._plan_digest,
            actions=[action],
            gameweek=state.gameweek,
        )
        self._lineup_attempted = True

        expected_after = LineupState(
            starters=action.starters,
            captain=action.captain,
            vice_captain=action.vice_captain,
        )
        rejected = False
        detail = ""
        try:
            self._driver.submit_lineup()
        except DriverRejected as exc:
            rejected = True
            detail = f"the lineup was rejected: {exc}"
        except DriverTimeout as exc:
            detail = f"the submission timed out: {exc}"

        observed = self._driver.read_back_lineup()
        self._driver.screenshot("after-execution")

        if rejected:
            return ExecutionResult(ExecutionOutcome.FAILED, detail, observed)
        if observed == expected_after:
            return ExecutionResult(
                ExecutionOutcome.CONFIRMED,
                detail or "the lineup is confirmed",
                observed,
            )
        return ExecutionResult(
            ExecutionOutcome.UNCERTAIN,
            detail or ("the official lineup does not match the expected result"),
            observed,
        )

    def _check_lineup(self, action: LineupAction) -> None:
        state = self._require_state()
        starters = action.starters
        if len(starters) != self._rules.starters:
            raise ToolbeltError(
                f"the starting XI must contain {self._rules.starters} players"
            )
        if len(set(starters)) != len(starters):
            raise ToolbeltError("the starting XI contains duplicate players")
        squad_ids = state.squad_ids()
        for player_id in starters:
            if player_id not in squad_ids:
                raise ToolbeltError("the starting XI contains players not in the squad")

        counts = Counter(state.player(player_id).position for player_id in starters)
        if counts.get("GK", 0) != 1:
            raise ToolbeltError("the starting XI must contain exactly one goalkeeper")
        if not (
            self._rules.defender_min <= counts.get("DEF", 0) <= self._rules.defender_max
        ):
            raise ToolbeltError(
                "the starting XI does not have a legal number of defenders"
            )
        if not (
            self._rules.midfielder_min
            <= counts.get("MID", 0)
            <= self._rules.midfielder_max
        ):
            raise ToolbeltError(
                "the starting XI does not have a legal number of midfielders"
            )
        if not (
            self._rules.forward_min <= counts.get("FWD", 0) <= self._rules.forward_max
        ):
            raise ToolbeltError(
                "the starting XI does not have a legal number of forwards"
            )
        if action.captain not in starters:
            raise ToolbeltError("the captain must be in the starting XI")
        if action.vice_captain not in starters:
            raise ToolbeltError("the vice-captain must be in the starting XI")
        if action.captain == action.vice_captain:
            raise ToolbeltError(
                "the captain and vice-captain must be different players"
            )

    # -- helpers -----------------------------------------------------------

    def _require_state(self) -> TeamState:
        if self._state is None:
            raise ToolbeltError("preflight must read authenticated team state first")
        return self._state

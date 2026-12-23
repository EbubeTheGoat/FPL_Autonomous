from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from fpl.prototype.execution import (
    ApprovalError,
    ApprovalService,
    ApprovalToken,
    DriverRejected,
    DriverTimeout,
    DryRunDriver,
    ExecutionOutcome,
    ExecutionToolbelt,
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

NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
DEADLINE = datetime(2026, 12, 19, 11, 30, tzinfo=UTC)


def _squad() -> tuple[OwnedPlayer, ...]:
    players: list[OwnedPlayer] = []
    for element_id in range(1, 16):
        if element_id <= 2:
            position = "GK"
        elif element_id <= 7:
            position = "DEF"
        elif element_id <= 12:
            position = "MID"
        else:
            position = "FWD"
        players.append(
            OwnedPlayer(
                element_id,
                f"P{element_id}",
                position,
                Decimal("5.0"),
            )
        )
    players[7] = OwnedPlayer(8, "P8", "MID", Decimal("7.5"))
    return tuple(players)


def _state(
    *,
    bank: Decimal = Decimal("3.0"),
    free_transfers: int = 1,
    active_chip: str | None = None,
) -> TeamState:
    return TeamState(
        gameweek=16,
        squad=_squad(),
        bank=bank,
        free_transfers=free_transfers,
        active_chip=active_chip,
        deadline=DEADLINE,
    )


def _after_state() -> TeamState:
    squad = tuple(player for player in _squad() if player.element_id != 8) + (
        OwnedPlayer(99, "Delta", "MID", Decimal("8.0")),
    )
    return TeamState(
        gameweek=16,
        squad=squad,
        bank=Decimal("2.5"),
        free_transfers=0,
        active_chip=None,
        deadline=DEADLINE,
    )


def _lineup() -> LineupState:
    return LineupState(
        starters=(1, 3, 4, 5, 6, 8, 9, 10, 11, 13, 14),
        captain=8,
        vice_captain=10,
    )


def _action(*, out_id: int = 8, in_id: int = 99) -> TransferAction:
    out_name = "P8" if out_id == 8 else f"P{out_id}"
    selling = Decimal("7.5") if out_id == 8 else Decimal("5.0")
    return TransferAction(
        out_id=out_id,
        in_id=in_id,
        out_name=out_name,
        in_name="Delta",
        in_position="MID",
        out_selling_price=selling,
        in_price=Decimal("8.0"),
        hit=0,
    )


class FakeDriver:
    def __init__(
        self,
        state: TeamState,
        *,
        after_state: TeamState | None = None,
        lineup: LineupState | None = None,
    ) -> None:
        self.state = state
        self.after_state = after_state or state
        self.lineup = lineup or _lineup()
        self.after_lineup = self.lineup
        self.summary = TransferSummary(
            out_id=8,
            in_id=99,
            out_selling_price=Decimal("7.5"),
            in_price=Decimal("8.0"),
            hit=0,
            bank_after=Decimal("2.5"),
        )
        self.reject_confirmation = False
        self.timeout_confirmation = False
        self.calls: list[str] = []

    def read_team_state(self) -> TeamState:
        self.calls.append("read_team_state")
        return self.state

    def open_transfers(self) -> None:
        self.calls.append("open_transfers")

    def select_out(self, player_id: int) -> None:
        self.calls.append(f"select_out:{player_id}")

    def select_in(self, player_id: int) -> None:
        self.calls.append(f"select_in:{player_id}")

    def read_transfer_summary(self) -> TransferSummary:
        self.calls.append("read_transfer_summary")
        return self.summary

    def confirm_transfer(self) -> None:
        self.calls.append("confirm_transfer")
        if self.timeout_confirmation:
            raise DriverTimeout("confirmation timed out")
        if self.reject_confirmation:
            raise DriverRejected("transfer was rejected")

    def open_lineup(self) -> None:
        self.calls.append("open_lineup")

    def set_lineup(
        self,
        starters: tuple[int, ...],
        captain: int,
        vice_captain: int,
    ) -> None:
        self.calls.append(f"set_lineup:{captain}:{vice_captain}")
        assert len(starters) == 11

    def submit_lineup(self) -> None:
        self.calls.append("submit_lineup")
        if self.timeout_confirmation:
            raise DriverTimeout("submission timed out")
        if self.reject_confirmation:
            raise DriverRejected("lineup was rejected")

    def read_back_state(self) -> TeamState:
        self.calls.append("read_back_state")
        return self.after_state

    def read_back_lineup(self) -> LineupState:
        self.calls.append("read_back_lineup")
        return self.after_lineup

    def screenshot(self, label: str) -> None:
        self.calls.append(f"screenshot:{label}")


def _toolbelt(
    driver: FakeDriver | DryRunDriver,
    state: TeamState,
    *,
    clock: Callable[[], datetime] | None = None,
    dry_run: bool = False,
) -> tuple[ExecutionToolbelt, ApprovalService]:
    now = clock or (lambda: NOW)
    approvals = ApprovalService(clock=now)
    toolbelt = ExecutionToolbelt(
        driver=driver,
        approvals=approvals,
        plan_digest="plan-a",
        expected_state=state,
        clock=now,
        safety_margin=timedelta(minutes=10),
        rules=PrototypeRules(),
        dry_run=dry_run,
    )
    return toolbelt, approvals


def _token(
    approvals: ApprovalService,
    action: TransferAction | LineupAction,
    *,
    gameweek: int = 16,
) -> ApprovalToken:
    return approvals.issue(
        plan_digest="plan-a",
        actions=[action],
        gameweek=gameweek,
        deadline=DEADLINE,
    )


def test_preflight_accepts_matching_state_and_returns_it() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)

    observed = toolbelt.preflight()

    assert observed == state
    assert driver.calls == ["read_team_state"]


def test_preflight_rejects_a_bank_mismatch() -> None:
    state = _state()
    driver = FakeDriver(replace(state, bank=Decimal("2.0")))
    toolbelt, _ = _toolbelt(driver, state)

    with pytest.raises(PreflightError, match="bank"):
        toolbelt.preflight()


def test_preflight_rejects_a_squad_mismatch() -> None:
    state = _state()
    driver = FakeDriver(replace(state, squad=state.squad[:-1]))
    toolbelt, _ = _toolbelt(driver, state)

    with pytest.raises(PreflightError, match="squad"):
        toolbelt.preflight()


def test_preflight_rejects_a_selling_price_mismatch() -> None:
    state = _state()
    squad = tuple(
        OwnedPlayer(8, "P8", "MID", Decimal("7.0"))
        if player.element_id == 8
        else player
        for player in state.squad
    )
    driver = FakeDriver(replace(state, squad=squad))
    toolbelt, _ = _toolbelt(driver, state)

    with pytest.raises(PreflightError, match="selling price"):
        toolbelt.preflight()


def test_preflight_rejects_an_active_chip() -> None:
    state = _state()
    driver = FakeDriver(replace(state, active_chip="wildcard"))
    toolbelt, _ = _toolbelt(driver, state)

    with pytest.raises(PreflightError, match="chip"):
        toolbelt.preflight()


def test_preflight_rejects_a_passed_deadline() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state, clock=lambda: DEADLINE)

    with pytest.raises(PreflightError, match="deadline"):
        toolbelt.preflight()


def test_stage_transfer_verifies_the_page_summary() -> None:
    state = _state()
    driver = FakeDriver(state, after_state=_after_state())
    toolbelt, _ = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    summary = toolbelt.stage_transfer(action)

    assert summary.bank_after == Decimal("2.5")
    assert driver.calls == [
        "read_team_state",
        "open_transfers",
        "select_out:8",
        "select_in:99",
        "read_transfer_summary",
        "screenshot:transfer-staged",
    ]


def test_stage_transfer_rejects_a_stale_selling_price() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)
    action = replace(_action(), out_selling_price=Decimal("7.4"))

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="selling price"):
        toolbelt.stage_transfer(action)
    assert "open_transfers" not in driver.calls


def test_stage_transfer_rejects_an_illegal_position_balance() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)
    action = _action(out_id=3, in_id=99)

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="position"):
        toolbelt.stage_transfer(action)


def test_stage_transfer_rejects_a_page_summary_mismatch() -> None:
    state = _state()
    driver = FakeDriver(state)
    driver.summary = replace(driver.summary, in_price=Decimal("8.5"))
    toolbelt, _ = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="summary"):
        toolbelt.stage_transfer(action)
    assert "confirm_transfer" not in driver.calls


def test_stage_transfer_allows_only_one_transfer_per_run() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)

    toolbelt.preflight()
    toolbelt.stage_transfer(_action())

    with pytest.raises(ToolbeltError, match="one transfer"):
        toolbelt.stage_transfer(_action())


def test_execute_transfer_confirms_the_expected_state() -> None:
    state = _state()
    driver = FakeDriver(state, after_state=_after_state())
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)
    result = toolbelt.execute_transfer(action, _token(approvals, action))

    assert result.outcome is ExecutionOutcome.CONFIRMED
    assert result.observed == _after_state()
    assert driver.calls[-3:] == [
        "confirm_transfer",
        "read_back_state",
        "screenshot:after-execution",
    ]


def test_execute_transfer_reports_a_rejection_as_failed() -> None:
    state = _state()
    driver = FakeDriver(state)
    driver.reject_confirmation = True
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)
    result = toolbelt.execute_transfer(action, _token(approvals, action))

    assert result.outcome is ExecutionOutcome.FAILED
    assert "rejected" in result.detail
    assert driver.calls.count("confirm_transfer") == 1


def test_execute_transfer_reports_a_timeout_without_a_change_as_uncertain() -> None:
    state = _state()
    driver = FakeDriver(state)
    driver.timeout_confirmation = True
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)
    result = toolbelt.execute_transfer(action, _token(approvals, action))

    assert result.outcome is ExecutionOutcome.UNCERTAIN
    assert driver.calls.count("confirm_transfer") == 1


def test_execute_transfer_confirms_a_timeout_that_did_land() -> None:
    state = _state()
    driver = FakeDriver(state, after_state=_after_state())
    driver.timeout_confirmation = True
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)
    result = toolbelt.execute_transfer(action, _token(approvals, action))

    assert result.outcome is ExecutionOutcome.CONFIRMED


def test_execute_transfer_reports_an_unexpected_read_back_as_uncertain() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)
    result = toolbelt.execute_transfer(action, _token(approvals, action))

    assert result.outcome is ExecutionOutcome.UNCERTAIN


def test_execute_transfer_is_attempted_at_most_once() -> None:
    state = _state()
    driver = FakeDriver(state, after_state=_after_state())
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)
    token = _token(approvals, action)
    toolbelt.execute_transfer(action, token)

    with pytest.raises(ToolbeltError, match="already"):
        toolbelt.execute_transfer(action, token)
    assert driver.calls.count("confirm_transfer") == 1


def test_execute_transfer_rejects_a_changed_action_before_confirming() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)

    with pytest.raises(ApprovalError, match="actions"):
        toolbelt.execute_transfer(action, _token(approvals, _action(in_id=100)))
    assert "confirm_transfer" not in driver.calls


def test_execute_transfer_requires_a_staged_transfer() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, approvals = _toolbelt(driver, state)
    action = _action()

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="staged"):
        toolbelt.execute_transfer(action, _token(approvals, action))


def test_stage_lineup_checks_the_formation_and_submits_it() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, approvals = _toolbelt(driver, state)
    action = LineupAction(
        starters=_lineup().starters,
        captain=8,
        vice_captain=10,
    )

    toolbelt.preflight()
    toolbelt.stage_lineup(action)
    result = toolbelt.submit_lineup(_token(approvals, action))

    assert result.outcome is ExecutionOutcome.CONFIRMED
    assert "open_lineup" in driver.calls
    assert "submit_lineup" in driver.calls


def test_stage_lineup_rejects_two_goalkeepers() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)
    action = LineupAction(
        starters=(1, 2, 3, 4, 5, 8, 9, 10, 13, 14, 15),
        captain=8,
        vice_captain=10,
    )

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="goalkeeper"):
        toolbelt.stage_lineup(action)


def test_stage_lineup_rejects_a_captain_outside_the_xi() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)
    action = LineupAction(
        starters=_lineup().starters,
        captain=99,
        vice_captain=10,
    )

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="captain"):
        toolbelt.stage_lineup(action)


def test_submit_lineup_reports_a_changed_page_as_uncertain() -> None:
    state = _state()
    driver = FakeDriver(state)
    driver.after_lineup = replace(_lineup(), captain=9)
    toolbelt, approvals = _toolbelt(driver, state)
    action = LineupAction(
        starters=_lineup().starters,
        captain=8,
        vice_captain=10,
    )

    toolbelt.preflight()
    toolbelt.stage_lineup(action)
    result = toolbelt.submit_lineup(_token(approvals, action))

    assert result.outcome is ExecutionOutcome.UNCERTAIN


def test_submit_lineup_reports_a_rejection_as_failed() -> None:
    state = _state()
    driver = FakeDriver(state)
    driver.reject_confirmation = True
    toolbelt, approvals = _toolbelt(driver, state)
    action = LineupAction(
        starters=_lineup().starters,
        captain=8,
        vice_captain=10,
    )

    toolbelt.preflight()
    toolbelt.stage_lineup(action)
    result = toolbelt.submit_lineup(_token(approvals, action))

    assert result.outcome is ExecutionOutcome.FAILED


def test_staging_requires_preflight() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)

    with pytest.raises(ToolbeltError, match="preflight"):
        toolbelt.stage_transfer(_action())
    assert driver.calls == []


def test_stage_transfer_rejects_a_player_already_in_the_squad() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="already in the squad"):
        toolbelt.stage_transfer(_action(in_id=9))
    assert "open_transfers" not in driver.calls


def test_stage_transfer_rejects_an_unaffordable_transfer() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)
    action = replace(_action(), in_price=Decimal("10.6"))

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="affordable"):
        toolbelt.stage_transfer(action)
    assert "open_transfers" not in driver.calls


def test_stage_lineup_rejects_duplicate_starters() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)
    action = LineupAction(
        starters=(1, 3, 4, 5, 6, 8, 9, 10, 11, 13, 13),
        captain=8,
        vice_captain=10,
    )

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="duplicate"):
        toolbelt.stage_lineup(action)


def test_stage_lineup_rejects_a_vice_captain_outside_the_xi() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, _ = _toolbelt(driver, state)
    action = LineupAction(
        starters=_lineup().starters,
        captain=8,
        vice_captain=99,
    )

    toolbelt.preflight()

    with pytest.raises(ToolbeltError, match="vice-captain"):
        toolbelt.stage_lineup(action)


def test_submit_lineup_is_attempted_at_most_once() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, approvals = _toolbelt(driver, state)
    action = LineupAction(
        starters=_lineup().starters,
        captain=8,
        vice_captain=10,
    )

    toolbelt.preflight()
    toolbelt.stage_lineup(action)
    token = _token(approvals, action)
    toolbelt.submit_lineup(token)

    with pytest.raises(ToolbeltError, match="already"):
        toolbelt.submit_lineup(token)
    assert driver.calls.count("submit_lineup") == 1


def test_dry_run_toolbelt_refuses_transfer_execution() -> None:
    state = _state()
    driver = FakeDriver(state, after_state=_after_state())
    toolbelt, approvals = _toolbelt(driver, state, dry_run=True)
    action = _action()

    toolbelt.preflight()
    toolbelt.stage_transfer(action)

    with pytest.raises(ToolbeltError, match="dry-run"):
        toolbelt.execute_transfer(action, _token(approvals, action))
    assert "confirm_transfer" not in driver.calls
    assert "read_back_state" not in driver.calls


def test_dry_run_toolbelt_refuses_lineup_submission() -> None:
    state = _state()
    driver = FakeDriver(state)
    toolbelt, approvals = _toolbelt(driver, state, dry_run=True)
    action = LineupAction(
        starters=_lineup().starters,
        captain=8,
        vice_captain=10,
    )

    toolbelt.preflight()
    toolbelt.stage_lineup(action)

    with pytest.raises(ToolbeltError, match="dry-run"):
        toolbelt.submit_lineup(_token(approvals, action))
    assert "submit_lineup" not in driver.calls
    assert "read_back_lineup" not in driver.calls


def test_dry_run_driver_blocks_direct_transfer_confirmation() -> None:
    driver = FakeDriver(_state())
    rehearsal = DryRunDriver(driver)

    with pytest.raises(ToolbeltError, match="dry-run"):
        rehearsal.confirm_transfer()
    assert "confirm_transfer" not in driver.calls


def test_dry_run_driver_blocks_direct_lineup_submission() -> None:
    driver = FakeDriver(_state())
    rehearsal = DryRunDriver(driver)

    with pytest.raises(ToolbeltError, match="dry-run"):
        rehearsal.submit_lineup()
    assert "submit_lineup" not in driver.calls


def test_dry_run_driver_stages_a_transfer_without_confirming_it() -> None:
    state = _state()
    driver = FakeDriver(state)
    rehearsal = DryRunDriver(driver)
    toolbelt, _ = _toolbelt(rehearsal, state, dry_run=True)
    action = _action()

    toolbelt.preflight()
    summary = toolbelt.stage_transfer(action)

    assert summary.bank_after == Decimal("2.5")
    assert "confirm_transfer" not in driver.calls
    assert "submit_lineup" not in driver.calls

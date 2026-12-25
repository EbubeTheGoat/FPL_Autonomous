from __future__ import annotations

from datetime import UTC, datetime

import pytest

from fpl.prototype.cli import CliError, _resolve_free_transfers, build_parser
from fpl.prototype.state import AuthenticatedState, StatePick


def _state(free_transfers: int) -> AuthenticatedState:
    return AuthenticatedState(
        version=1,
        team_id=7244337,
        captured_at=datetime(2026, 12, 13, tzinfo=UTC),
        source="test",
        gameweek=15,
        bank_tenths=31,
        free_transfers=free_transfers,
        active_chip=None,
        deadline=datetime(2026, 12, 19, 11, tzinfo=UTC),
        picks=(
            StatePick(
                element_id=350,
                position="GK",
                purchase_price_tenths=55,
                selling_price_tenths=55,
                current_price_tenths=55,
            ),
        ),
    )


def test_parser_requires_a_command() -> None:
    parser = build_parser()
    try:
        parser.parse_args([])
    except SystemExit as exc:
        assert exc.code == 2
    else:  # pragma: no cover - argparse always exits
        raise AssertionError("expected argparse to reject a missing command")


def test_plan_command_requires_a_team_id_and_parses_defaults() -> None:
    parser = build_parser()
    args = parser.parse_args(["plan", "--team-id", "123456"])

    assert args.command == "plan"
    assert args.team_id == 123456
    assert args.free_transfers is None
    assert args.state is None
    assert args.season == "2026-27"


def test_plan_command_accepts_an_explicit_free_transfer_and_state() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "plan",
            "--team-id",
            "123456",
            "--free-transfers",
            "3",
            "--state",
            "capture.json",
        ]
    )

    assert args.free_transfers == 3
    assert args.free_transfers_gameweek is None
    assert args.state == "capture.json"


def test_plan_command_accepts_bound_free_transfers_gameweek() -> None:
    parser = build_parser()
    args = parser.parse_args(
        [
            "plan",
            "--team-id",
            "123456",
            "--free-transfers",
            "5",
            "--free-transfers-gameweek",
            "17",
        ]
    )

    assert args.free_transfers == 5
    assert args.free_transfers_gameweek == 17


def test_free_transfers_fall_back_to_one_when_slot_empty() -> None:
    # Owner correction (2026-12-24): a manually supplied value is bound to
    # one upcoming gameweek only. With no valid slot for the target
    # gameweek, planning falls back to 1 free transfer instead of refusing.
    assert _resolve_free_transfers(None, None, None, 17) == (1, True)


def test_explicit_free_transfers_used_for_its_bound_gameweek() -> None:
    assert _resolve_free_transfers(None, 5, 17, 17) == (5, False)
    assert _resolve_free_transfers(None, 0, 17, 17) == (0, False)


def test_expired_free_transfers_fall_back_to_one() -> None:
    # Bound to GW16 but the target is GW17: the slot expired with GW16.
    assert _resolve_free_transfers(None, 5, 16, 17) == (1, True)
    # Bound to a future gameweek does not apply to this one either.
    assert _resolve_free_transfers(None, 5, 18, 17) == (1, True)


def test_unbound_explicit_free_transfers_used_for_target() -> None:
    # No gameweek binding supplied (e.g. a manual run for this deadline):
    # the explicit value applies to the target gameweek.
    assert _resolve_free_transfers(None, 3, None, 17) == (3, False)


def test_negative_free_transfers_rejected() -> None:
    with pytest.raises(CliError, match="negative"):
        _resolve_free_transfers(None, -1, None, 17)


def test_non_positive_bound_gameweek_rejected() -> None:
    with pytest.raises(CliError, match="gameweek"):
        _resolve_free_transfers(None, 5, 0, 17)


def test_free_transfers_come_from_authenticated_state() -> None:
    state = _state(5)

    assert _resolve_free_transfers(state, None, None, 17) == (5, False)
    assert _resolve_free_transfers(state, 5, 17, 17) == (5, False)


def test_explicit_free_transfers_must_agree_with_authenticated_state() -> None:
    with pytest.raises(CliError, match="conflicts"):
        _resolve_free_transfers(_state(5), 4, None, 17)


def test_backtest_command_requires_a_gameweek_window() -> None:
    parser = build_parser()
    args = parser.parse_args(["backtest", "--first-gw", "1", "--last-gw", "10"])

    assert args.command == "backtest"
    assert args.first_gw == 1
    assert args.last_gw == 10

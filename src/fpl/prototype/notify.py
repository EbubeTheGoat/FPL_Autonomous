"""Format prototype plan JSON into a Telegram-friendly message (advice only)."""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Mapping
from datetime import timedelta
from pathlib import Path
from typing import Any

from fpl.prototype.notify_schedule import should_send_now
from fpl.prototype.telegram import (
    TelegramConfigError,
    TelegramSendError,
    send_telegram_message,
)


def _player_name(plan: Mapping[str, Any], player_id: int) -> str:
    for section in ("squad", "starting_xi", "bench"):
        players = plan.get(section) or []
        for player in players:
            try:
                if int(player.get("player_id")) == player_id:
                    return str(player.get("name") or f"Player {player_id}")
            except (TypeError, ValueError):
                continue
    return f"Player {player_id}"


def format_starting_xi(plan_json: Mapping[str, Any]) -> str:
    """Format the predicted best starting XI from a plan JSON document.

    Each line is ``POS Name (Club) — X.X pts`` with ``(C)``/``(VC)`` markers
    for captain/vice-captain from the plan. Missing predicted points are
    omitted rather than invented; a plan without a starting XI reports that
    explicitly instead of failing.
    """
    plan = plan_json.get("plan") or {}
    if not isinstance(plan, Mapping):
        plan = {}
    xi = plan.get("starting_xi") or []
    lines = ["Starting XI (predicted):"]
    if not xi:
        lines.append("Not in plan.")
        return "\n".join(lines)

    captain_id = plan.get("captain")
    vice_id = plan.get("vice_captain")
    for player in xi:
        if not isinstance(player, Mapping):
            continue
        position = str(player.get("position") or "?")
        name = str(player.get("name") or f"Player {player.get('player_id', '?')}")
        club = player.get("club")
        line = f"- {position} {name}"
        if club:
            line += f" ({club})"
        points = player.get("predicted_points")
        if isinstance(points, (int, float)) and not isinstance(points, bool):
            line += f" — {float(points):.1f} pts"
        player_id = player.get("player_id")
        if captain_id is not None and player_id == captain_id:
            line += " (C)"
        elif vice_id is not None and player_id == vice_id:
            line += " (VC)"
        lines.append(line)
    return "\n".join(lines)


def format_telegram_message(plan_json: Mapping[str, Any]) -> str:
    """Return a short Telegram message describing the plan advice.

    The message is based on prototype plan output (XGBoost + heuristics already
    embedded in the plan/chips fields). It is advice only and does not execute
    any changes on FPL.
    """
    target = plan_json.get("target_gameweek") or {}
    gw_name = target.get("name") or f"Gameweek {target.get('number', '?')}"

    deadline = "unknown"
    auth = plan_json.get("authenticated_state")
    if isinstance(auth, Mapping) and auth.get("deadline"):
        deadline = str(auth["deadline"])

    plan = plan_json.get("plan") or {}
    transfers = plan.get("transfers") or []
    captain_id = plan.get("captain")
    vice_id = plan.get("vice_captain")

    lines: list[str] = []
    lines.append(f"FPL advice (prototype, advice only) — {gw_name}")
    lines.append(f"Deadline (from plan/auth state): {deadline}")
    lines.append("")

    if not transfers:
        lines.append("Transfers: No transfers suggested.")
    else:
        lines.append("Suggested transfers:")
        for tr in transfers:
            out_name = tr.get("out_name") or "Unknown out"
            in_name = tr.get("in_name") or "Unknown in"
            lines.append(f"- {out_name} -> {in_name}")

    lines.append("")
    lines.extend(format_starting_xi(plan_json).splitlines())

    lines.append("")
    if captain_id is None:
        lines.append("Captain: unknown")
    else:
        lines.append(f"Captain: {_player_name(plan, int(captain_id))}")
    if vice_id is None:
        lines.append("Vice Captain: unknown")
    else:
        lines.append(f"Vice Captain: {_player_name(plan, int(vice_id))}")

    lines.append("")
    chips = plan_json.get("chips") or []
    if not chips:
        lines.append("Chips: none listed in plan.")
    else:
        lines.append("Chips (prototype heuristics):")
        for chip in chips:
            name = str(chip.get("chip") or "unknown")
            rec = bool(chip.get("recommended"))
            reason = str(chip.get("reason") or "").strip()
            rec_text = "recommended" if rec else "not recommended"
            if reason:
                lines.append(f"- {name}: {rec_text} — {reason}")
            else:
                lines.append(f"- {name}: {rec_text}")

    lines.append("")
    lines.append(
        "Reminder: this is advice only (based on XGBoost + prototype chip heuristics). "
        "Verify in the FPL app before acting. No automatic changes are made."
    )

    return "\n".join(lines)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m fpl.prototype.notify",
        description="Print a Telegram-friendly message from a plan JSON file.",
    )
    parser.add_argument(
        "--plan",
        required=True,
        help="Path to a plan JSON file (e.g. data/prototype/reports/plan-latest.json).",
    )
    parser.add_argument(
        "--send-telegram",
        action="store_true",
        help="Send via Telegram (needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID).",
    )
    parser.add_argument(
        "--window-minutes",
        type=int,
        default=15,
        help="Send window around the send time, minutes (default: 15).",
    )
    parser.add_argument(
        "--lead-hours",
        type=float,
        default=24.0,
        help="Send this many hours before the deadline (default: 24).",
    )
    parser.add_argument(
        "--deadline",
        default=None,
        help="Override deadline ISO string (e.g. 2026-12-19T11:00:00+00:00).",
    )
    parser.add_argument(
        "--force-send",
        action="store_true",
        help="Send regardless of the send window (for freshly generated plans "
        "whose generation already passed the window gate).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    path = Path(args.plan)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"error: could not read plan file: {exc}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"error: invalid JSON in plan file: {exc}", file=sys.stderr)
        return 2

    message = format_telegram_message(data)
    try:
        print(message)
    except UnicodeEncodeError:
        sys.stdout.buffer.write((message + "\n").encode("utf-8", errors="replace"))

    if args.send_telegram:
        auth = data.get("authenticated_state") or {}
        deadline = args.deadline if args.deadline is not None else auth.get("deadline")
        lead = timedelta(hours=args.lead_hours)
        if not args.force_send and not should_send_now(
            deadline=deadline, window_minutes=args.window_minutes, lead=lead
        ):
            print(
                f"Not in send window (deadline-{args.lead_hours:g}h ± window). "
                "Skipping Telegram send.",
                file=sys.stderr,
            )
            return 0
        try:
            send_telegram_message(message)
            print("Sent to Telegram.", file=sys.stderr)
        except TelegramConfigError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        except TelegramSendError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

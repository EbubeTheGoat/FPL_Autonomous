from __future__ import annotations

import json
from pathlib import Path

import pytest

import fpl.prototype.notify as notify_module
from fpl.prototype.notify import format_starting_xi, format_telegram_message


def test_format_message_includes_core_fields() -> None:
    plan = {
        "target_gameweek": {"number": 16, "name": "Gameweek 16"},
        "authenticated_state": {
            "deadline": "2026-12-19T11:00:00+00:00",
        },
        "plan": {
            "transfers": [
                {"out_name": "Cunha", "in_name": "Wirtz"},
            ],
            "captain": 366,
            "vice_captain": 453,
            "squad": [
                {"player_id": 366, "name": "Wirtz"},
                {"player_id": 453, "name": "Barnes"},
            ],
        },
        "chips": [
            {
                "chip": "triple_captain",
                "recommended": False,
                "reason": "Captain projects 3.7 points; prototype threshold is 8.0.",
            },
            {
                "chip": "bench_boost",
                "recommended": False,
                "reason": "Bench projects 5.1 points; prototype threshold is 12.0.",
            },
        ],
    }

    message = format_telegram_message(plan)

    assert "Gameweek 16" in message
    assert "2026-12-19T11:00:00+00:00" in message
    assert "Cunha -> Wirtz" in message
    assert "Captain: Wirtz" in message
    assert "Vice Captain: Barnes" in message
    assert "triple_captain" in message.lower()
    assert "bench_boost" in message.lower()


def test_format_message_no_transfers() -> None:
    plan = {
        "target_gameweek": {"number": 16, "name": "Gameweek 16"},
        "plan": {
            "transfers": [],
            "captain": 1,
            "vice_captain": 2,
            "squad": [
                {"player_id": 1, "name": "PlayerA"},
                {"player_id": 2, "name": "PlayerB"},
            ],
        },
        "chips": [],
    }

    message = format_telegram_message(plan)

    assert "no transfers" in message.lower()


def test_format_message_uses_authenticated_deadline_when_present() -> None:
    plan = {
        "target_gameweek": {"number": 16, "name": "Gameweek 16"},
        "authenticated_state": {"deadline": "2026-12-19T11:00:00+00:00"},
        "plan": {
            "transfers": [],
            "captain": 1,
            "vice_captain": 2,
            "squad": [
                {"player_id": 1, "name": "PlayerA"},
                {"player_id": 2, "name": "PlayerB"},
            ],
        },
        "chips": [],
    }

    message = format_telegram_message(plan)

    assert "2026-12-19T11:00:00+00:00" in message


def test_format_message_handles_missing_deadline() -> None:
    plan = {
        "target_gameweek": {"number": 16, "name": "Gameweek 16"},
        "plan": {
            "transfers": [],
            "captain": 1,
            "vice_captain": 2,
            "squad": [
                {"player_id": 1, "name": "PlayerA"},
                {"player_id": 2, "name": "PlayerB"},
            ],
        },
        "chips": [],
    }

    message = format_telegram_message(plan)

    assert "deadline" in message.lower()


def _plan_with_starting_xi() -> dict:
    return {
        "target_gameweek": {"number": 17, "name": "Gameweek 17"},
        "plan": {
            "transfers": [],
            "captain": 366,
            "vice_captain": 453,
            "starting_xi": [
                {
                    "player_id": 350,
                    "name": "A.Becker",
                    "position": "GK",
                    "club": "Liverpool",
                    "predicted_points": 2.71,
                },
                {
                    "player_id": 366,
                    "name": "Wirtz",
                    "position": "MID",
                    "club": "Liverpool",
                    "predicted_points": 5.94,
                },
                {
                    "player_id": 453,
                    "name": "Barnes",
                    "position": "MID",
                    "club": "Newcastle",
                    "predicted_points": 4.2,
                },
            ],
            "squad": [
                {"player_id": 366, "name": "Wirtz"},
                {"player_id": 453, "name": "Barnes"},
            ],
        },
        "chips": [],
    }


def test_format_starting_xi_lists_players_points_and_markers() -> None:
    section = format_starting_xi(_plan_with_starting_xi())

    assert "Starting XI" in section
    assert "GK A.Becker (Liverpool) — 2.7 pts" in section
    assert "MID Wirtz (Liverpool) — 5.9 pts (C)" in section
    assert "MID Barnes (Newcastle) — 4.2 pts (VC)" in section


def test_format_starting_xi_missing_section_falls_back() -> None:
    section = format_starting_xi({"plan": {"transfers": []}})

    assert "Starting XI" in section
    assert "Not in plan" in section


def test_format_starting_xi_tolerates_missing_points() -> None:
    plan = _plan_with_starting_xi()
    del plan["plan"]["starting_xi"][0]["predicted_points"]

    section = format_starting_xi(plan)

    assert "GK A.Becker (Liverpool)" in section
    assert "pts" not in section.splitlines()[1]


def test_telegram_message_includes_starting_xi() -> None:
    message = format_telegram_message(_plan_with_starting_xi())

    assert "Starting XI" in message
    assert "Wirtz" in message
    assert "5.9 pts" in message


def _write_plan(tmp_path: Path) -> Path:
    plan = {
        "target_gameweek": {"number": 16, "name": "Gameweek 16"},
        "authenticated_state": {"deadline": "2999-01-01T11:00:00+00:00"},
        "plan": {"transfers": [], "captain": 1, "vice_captain": 2},
        "chips": [],
    }
    path = tmp_path / "plan.json"
    path.write_text(json.dumps(plan), encoding="utf-8")
    return path


def test_send_skipped_outside_window_without_force(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []
    monkeypatch.setattr(notify_module, "send_telegram_message", sent.append)
    result = notify_module.main(
        ["--plan", str(_write_plan(tmp_path)), "--send-telegram"]
    )
    assert result == 0
    assert sent == []


def test_force_send_bypasses_window(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []
    monkeypatch.setattr(notify_module, "send_telegram_message", sent.append)
    result = notify_module.main(
        [
            "--plan",
            str(_write_plan(tmp_path)),
            "--send-telegram",
            "--force-send",
        ]
    )
    assert result == 0
    assert len(sent) == 1
    assert "Gameweek 16" in sent[0]

from __future__ import annotations

import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from fpl.prototype.state import (
    AuthenticatedStateError,
    authenticated_state_to_dict,
    load_authenticated_state,
    parse_authenticated_state,
)


def _payload() -> dict[str, object]:
    return {
        "kind": "authenticated-team-state",
        "version": 1,
        "team_id": 7244337,
        "captured_at": "2026-12-13T20:46:24Z",
        "source": "owner-watched app browser",
        "gameweek": 15,
        "bank_tenths": 31,
        "free_transfers": 5,
        "active_chip": None,
        "deadline": "2026-12-19T11:00:00Z",
        "picks": [
            {
                "element_id": 350,
                "position": "GK",
                "purchase_price_tenths": 55,
                "selling_price_tenths": 55,
                "current_price_tenths": 55,
            },
            {
                "element_id": 4,
                "position": "DEF",
                "purchase_price_tenths": 80,
                "selling_price_tenths": 81,
                "current_price_tenths": 83,
            },
        ],
    }


def test_parse_accepts_a_valid_capture() -> None:
    state = parse_authenticated_state(_payload())

    assert state.team_id == 7244337
    assert state.gameweek == 15
    assert state.free_transfers == 5
    assert state.active_chip is None
    assert state.bank == Decimal("3.1")
    assert [pick.element_id for pick in state.picks] == [350, 4]
    assert state.picks[1].selling_price_tenths == 81
    assert state.captured_at == datetime(2026, 12, 13, 20, 46, 24, tzinfo=UTC)


def test_to_dict_round_trips_the_validated_values() -> None:
    state = parse_authenticated_state(_payload())

    payload = authenticated_state_to_dict(state)

    assert payload["team_id"] == 7244337
    assert payload["bank"] == "3.1"
    assert payload["free_transfers"] == 5
    assert payload["picks"][1]["selling_price_tenths"] == 81
    assert payload["captured_at"].startswith("2026-12-13T20:46:24")


def test_load_reads_a_capture_file(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text(json.dumps(_payload()), encoding="utf-8")

    state = load_authenticated_state(path)

    assert state.team_id == 7244337


def test_load_rejects_invalid_json(tmp_path: Path) -> None:
    path = tmp_path / "state.json"
    path.write_text("{not json", encoding="utf-8")

    with pytest.raises(AuthenticatedStateError, match="valid JSON"):
        load_authenticated_state(path)


def test_parse_rejects_a_non_object_payload() -> None:
    with pytest.raises(AuthenticatedStateError, match="object"):
        parse_authenticated_state([])  # type: ignore[arg-type]


def test_parse_rejects_the_wrong_kind() -> None:
    payload = _payload()
    payload["kind"] = "something-else"

    with pytest.raises(AuthenticatedStateError, match="kind"):
        parse_authenticated_state(payload)


def test_parse_rejects_an_unsupported_version() -> None:
    payload = _payload()
    payload["version"] = 2

    with pytest.raises(AuthenticatedStateError, match="version"):
        parse_authenticated_state(payload)


def test_parse_rejects_an_unknown_field() -> None:
    payload = _payload()
    payload["captain"] = 366

    with pytest.raises(AuthenticatedStateError, match="unknown"):
        parse_authenticated_state(payload)


def test_parse_rejects_an_unknown_pick_field() -> None:
    payload = _payload()
    pick = dict(payload["picks"][0])  # type: ignore[index]
    pick["name"] = "A.Becker"
    payload["picks"] = [pick]

    with pytest.raises(AuthenticatedStateError, match="unknown"):
        parse_authenticated_state(payload)


def test_parse_rejects_a_naive_timestamp() -> None:
    payload = _payload()
    payload["captured_at"] = "2026-12-13T20:46:24"

    with pytest.raises(AuthenticatedStateError, match="timezone"):
        parse_authenticated_state(payload)


def test_parse_rejects_a_deadline_that_is_not_after_the_capture() -> None:
    payload = _payload()
    payload["deadline"] = "2026-12-12T11:00:00Z"

    with pytest.raises(AuthenticatedStateError, match="deadline"):
        parse_authenticated_state(payload)


def test_parse_rejects_duplicate_picks() -> None:
    payload = _payload()
    payload["picks"] = [payload["picks"][0], payload["picks"][0]]  # type: ignore[index]

    with pytest.raises(AuthenticatedStateError, match="duplicate"):
        parse_authenticated_state(payload)


def test_parse_rejects_an_unknown_position() -> None:
    payload = _payload()
    pick = dict(payload["picks"][0])  # type: ignore[index]
    pick["position"] = "ST"
    payload["picks"] = [pick]

    with pytest.raises(AuthenticatedStateError, match="position"):
        parse_authenticated_state(payload)


def test_parse_rejects_a_negative_price() -> None:
    payload = _payload()
    pick = dict(payload["picks"][0])  # type: ignore[index]
    pick["selling_price_tenths"] = -1
    payload["picks"] = [pick]

    with pytest.raises(AuthenticatedStateError, match="selling_price_tenths"):
        parse_authenticated_state(payload)


def test_parse_rejects_a_boolean_integer() -> None:
    payload = _payload()
    payload["bank_tenths"] = True

    with pytest.raises(AuthenticatedStateError, match="bank_tenths"):
        parse_authenticated_state(payload)


def test_parse_rejects_an_unknown_chip() -> None:
    payload = _payload()
    payload["active_chip"] = "bench-boost"

    with pytest.raises(AuthenticatedStateError, match="active_chip"):
        parse_authenticated_state(payload)


def test_parse_accepts_a_known_chip() -> None:
    payload = _payload()
    payload["active_chip"] = "freehit"

    state = parse_authenticated_state(payload)

    assert state.active_chip == "freehit"


def test_parse_rejects_an_empty_source() -> None:
    payload = _payload()
    payload["source"] = "  "

    with pytest.raises(AuthenticatedStateError, match="source"):
        parse_authenticated_state(payload)


def test_recorded_gw16_capture_is_valid() -> None:
    path = (
        Path(__file__).resolve().parents[3]
        / "data"
        / "prototype"
        / "state"
        / "2026-12-13-gw16.json"
    )
    if not path.is_file():
        pytest.skip("the recorded authenticated capture is not present")

    state = load_authenticated_state(path)

    assert state.team_id == 7244337
    assert state.gameweek == 15
    assert state.free_transfers == 5
    assert state.active_chip is None
    assert len(state.picks) == 15

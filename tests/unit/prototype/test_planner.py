from __future__ import annotations

import json
from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pandas as pd
import pytest

from fpl.prototype.features import build_feature_rows
from fpl.prototype.live import (
    PlayerMeta,
    build_bootstrap_index,
    element_history_frame,
)
from fpl.prototype.model import train_and_save
from fpl.prototype.optimiser import PrototypeRules
from fpl.prototype.pipeline import training_frame
from fpl.prototype.planner import (
    LivePlanInput,
    PlannerError,
    _limitations,
    build_live_plan,
    decimal_price,
    required_summary_ids,
)
from fpl.prototype.state import AuthenticatedState, StatePick

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "fpl"
TARGET_GW = 14


def test_limitations_note_free_transfer_fallback() -> None:
    fallback = _limitations(None, free_transfers_fallback=True)
    bound = _limitations(None, free_transfers_fallback=False)

    assert any("fell back to 1" in line for line in fallback)
    assert all("fell back to 1" not in line for line in bound)


def _bootstrap() -> dict[str, object]:
    return json.loads(
        (FIXTURES / "bootstrap_static_2026_27.json").read_text(encoding="utf-8")
    )


def _history(element_id: int) -> list[dict[str, object]]:
    return [
        {
            "round": gameweek,
            "was_home": gameweek % 2 == 0,
            "minutes": 90,
            "total_points": float((element_id + gameweek) % 8),
            "expected_assists": 0.2,
            "expected_goals": 0.1,
        }
        for gameweek in range(1, TARGET_GW)
    ]


def _squad_players(payload: dict[str, object]) -> list[PlayerMeta]:
    index = build_bootstrap_index(payload)
    wanted = {"GK": 2, "DEF": 5, "MID": 5, "FWD": 3}
    chosen = []
    club_counts: dict[str, int] = {}
    for player in sorted(index.players.values(), key=lambda value: value.element_id):
        if not player.selectable:
            continue
        if wanted[player.position] <= 0:
            continue
        if club_counts.get(player.club, 0) >= 3:
            continue
        chosen.append(player)
        wanted[player.position] -= 1
        club_counts[player.club] = club_counts.get(player.club, 0) + 1
        if sum(wanted.values()) == 0:
            break
    if len(chosen) != 15:
        raise AssertionError("the recorded bootstrap payload cannot build a squad")
    return chosen


def _artifact_and_summaries(tmp_path: Path):
    payload = _bootstrap()
    players = _squad_players(payload)
    summaries = {player.element_id: _history(player.element_id) for player in players}
    frames = [
        element_history_frame(
            player,
            summaries[player.element_id],
            season="2026-27",
            target_gw=TARGET_GW,
            was_home=True,
        )
        for player in players
    ]
    frame, schema = build_feature_rows(pd.concat(frames, ignore_index=True))
    artifact = tmp_path / "model.json"
    train_and_save(
        training_frame(frame, first_season="2026-27", last_season="2026-27"),
        schema,
        artifact,
        params={"n_estimators": 4, "max_depth": 2, "learning_rate": 0.1},
    )
    return payload, players, summaries, artifact


def test_required_summary_ids_includes_owned_and_selectable_players() -> None:
    payload = _bootstrap()
    picks = {"picks": [{"element": 124}]}

    ids = required_summary_ids(payload, picks)

    assert 124 in ids
    assert len(ids) == len(set(ids))
    assert len(ids) > 1


def test_decimal_price_converts_tenths() -> None:
    assert str(decimal_price(64)) == "6.4"


def test_build_live_plan_assembles_a_legal_plan_from_recorded_payloads(
    tmp_path: Path,
) -> None:
    payload, players, summaries, artifact = _artifact_and_summaries(tmp_path)
    picks = {
        "picks": [
            {"element": player.element_id, "position": position, "multiplier": 1}
            for position, player in enumerate(players, start=1)
        ],
        "entry_history": {"bank": 15, "value": 1000},
    }
    fixtures = [
        {"event": TARGET_GW, "team_h": player.team_id, "team_a": 999}
        for player in players
    ]

    report = build_live_plan(
        LivePlanInput(
            bootstrap=payload,
            fixtures=fixtures,
            picks=picks,
            summaries=summaries,
            artifact_path=artifact,
            season="2026-27",
            free_transfers=1,
            rules=PrototypeRules(),
            target_gw=TARGET_GW,
        )
    )

    assert report["target_gameweek"]["number"] == TARGET_GW
    assert report["bank_before"] == "1.5"
    assert len(report["plan"]["squad"]) == 15
    assert len(report["plan"]["starting_xi"]) == 11
    assert report["plan"]["captain"] in [
        player["player_id"] for player in report["plan"]["starting_xi"]
    ]
    assert {chip["chip"] for chip in report["chips"]} == {
        "triple_captain",
        "bench_boost",
        "free_hit",
        "wildcard",
    }
    assert report["limitations"]


def test_build_live_plan_rejects_an_owned_player_without_a_summary(
    tmp_path: Path,
) -> None:
    payload, players, summaries, artifact = _artifact_and_summaries(tmp_path)
    missing = players[0].element_id
    summaries = {
        element_id: history
        for element_id, history in summaries.items()
        if element_id != missing
    }
    picks = {
        "picks": [{"element": missing}],
        "entry_history": {"bank": 0, "value": 1000},
    }

    with pytest.raises(PlannerError, match="element summary"):
        build_live_plan(
            LivePlanInput(
                bootstrap=payload,
                fixtures=[],
                picks=picks,
                summaries=summaries,
                artifact_path=artifact,
                season="2026-27",
                free_transfers=1,
                rules=PrototypeRules(),
                target_gw=TARGET_GW,
            )
        )


def _plan_input(
    tmp_path: Path,
    *,
    picks_bank_tenths: int | None = None,
    **overrides: object,
) -> LivePlanInput:
    payload, players, summaries, artifact = _artifact_and_summaries(tmp_path)
    picks = {
        "picks": [
            {"element": player.element_id, "position": position, "multiplier": 1}
            for position, player in enumerate(players, start=1)
        ],
        "entry_history": {"bank": 15, "value": 1000},
    }
    if picks_bank_tenths is not None:
        picks["entry_history"]["bank"] = picks_bank_tenths
    fixtures = [
        {"event": TARGET_GW, "team_h": player.team_id, "team_a": 999}
        for player in players
    ]
    values: dict[str, object] = {
        "bootstrap": payload,
        "fixtures": fixtures,
        "picks": picks,
        "summaries": summaries,
        "artifact_path": artifact,
        "season": "2026-27",
        "free_transfers": 1,
        "rules": PrototypeRules(),
        "target_gw": TARGET_GW,
    }
    values.update(overrides)
    return LivePlanInput(**values)  # type: ignore[arg-type]


def _state(
    *,
    gameweek: int = 13,
    bank_tenths: int = 15,
    free_transfers: int = 5,
    active_chip: str | None = None,
    selling_prices: dict[int, int] | None = None,
) -> AuthenticatedState:
    players = _squad_players(_bootstrap())
    selling: dict[int, int] = {} if selling_prices is None else selling_prices
    return AuthenticatedState(
        version=1,
        team_id=7244337,
        captured_at=datetime(2026, 12, 1, tzinfo=UTC),
        source="test capture",
        gameweek=gameweek,
        bank_tenths=bank_tenths,
        free_transfers=free_transfers,
        active_chip=active_chip,
        deadline=datetime(2026, 12, 5, 11, tzinfo=UTC),
        picks=tuple(
            StatePick(
                element_id=player.element_id,
                position=player.position,
                purchase_price_tenths=player.price_tenths,
                selling_price_tenths=selling.get(
                    player.element_id, player.price_tenths
                ),
                current_price_tenths=player.price_tenths,
            )
            for player in players
        ),
    )


def test_authenticated_state_drives_exact_selling_prices_and_free_transfers(
    tmp_path: Path,
) -> None:
    base = _state()
    selling = {
        pick.element_id: max(0, pick.selling_price_tenths - 3) for pick in base.picks
    }
    state = _state(bank_tenths=21, selling_prices=selling)
    data = _plan_input(tmp_path, picks_bank_tenths=21, free_transfers=5, state=state)

    report = build_live_plan(data)

    assert report["bank_before"] == "2.1"
    assert report["free_transfers"] == 5
    assert report["authenticated_state"]["free_transfers"] == 5
    assert report["authenticated_state"]["team_id"] == 7244337
    assert (
        report["authenticated_state"]["picks"][0]["selling_price_tenths"]
        == (selling[state.picks[0].element_id])
    )
    assert not any(
        "approximated by current prices" in line for line in report["limitations"]
    )
    assert not any("default to the CLI value" in line for line in report["limitations"])

    index = build_bootstrap_index(data.bootstrap)
    owned_selling = {
        pick.element_id: decimal_price(pick.selling_price_tenths)
        for pick in state.picks
    }
    transfers = report["plan"]["transfers"]
    expected_bank = (
        state.bank
        + sum(
            (owned_selling[transfer["out_player_id"]] for transfer in transfers),
            Decimal("0"),
        )
        - sum(
            (index.players[transfer["in_player_id"]].price for transfer in transfers),
            Decimal("0"),
        )
    )
    assert Decimal(report["plan"]["bank_after"]) == expected_bank


def test_authenticated_state_must_match_the_picks_payload(tmp_path: Path) -> None:
    state = _state()
    shorter = replace(state, picks=state.picks[:-1])

    with pytest.raises(PlannerError, match="authenticated squad"):
        build_live_plan(_plan_input(tmp_path, free_transfers=5, state=shorter))


def test_authenticated_state_rejects_a_price_changed_since_capture(
    tmp_path: Path,
) -> None:
    state = _state()
    changed = state.picks[0]
    picks = (
        replace(changed, current_price_tenths=changed.current_price_tenths + 1),
        *state.picks[1:],
    )
    stale = replace(state, picks=picks)

    with pytest.raises(PlannerError, match="price changed"):
        build_live_plan(_plan_input(tmp_path, free_transfers=5, state=stale))


def test_authenticated_state_rejects_a_gameweek_mismatch(tmp_path: Path) -> None:
    state = _state(gameweek=12)

    with pytest.raises(PlannerError, match="gameweek"):
        build_live_plan(_plan_input(tmp_path, free_transfers=5, state=state))


def test_authenticated_state_rejects_a_bank_mismatch(tmp_path: Path) -> None:
    state = _state(bank_tenths=16)

    with pytest.raises(PlannerError, match="bank"):
        build_live_plan(_plan_input(tmp_path, free_transfers=5, state=state))


def test_authenticated_state_rejects_an_active_chip(tmp_path: Path) -> None:
    state = _state(active_chip="wildcard")

    with pytest.raises(PlannerError, match="chip"):
        build_live_plan(_plan_input(tmp_path, free_transfers=5, state=state))


def test_authenticated_state_rejects_a_conflicting_free_transfer_count(
    tmp_path: Path,
) -> None:
    state = _state(free_transfers=5)

    with pytest.raises(PlannerError, match="free transfers"):
        build_live_plan(_plan_input(tmp_path, free_transfers=1, state=state))

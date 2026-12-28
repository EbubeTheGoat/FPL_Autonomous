"""Assemble a read-only next-gameweek plan from already-fetched live payloads.

Keeping the assembly separate from network retrieval makes the live path
testable with recorded payloads and keeps the CLI a thin argument parser.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, cast

import pandas as pd

from fpl.prototype.features import build_feature_rows
from fpl.prototype.live import (
    BootstrapIndex,
    EventMeta,
    LiveDataError,
    PlayerMeta,
    build_bootstrap_index,
    element_history_frame,
    picks_to_squad,
    target_home_status,
    target_opponent_context,
)
from fpl.prototype.model import predict_frame
from fpl.prototype.optimiser import (
    OptimisationRequest,
    PlayerOption,
    PrototypeRules,
    optimise_plan,
)
from fpl.prototype.report import (
    chip_recommendations,
    chip_recommendations_to_dict,
    plan_to_dict,
)
from fpl.prototype.state import (
    AuthenticatedState,
    authenticated_state_to_dict,
)

READ_ONLY_LIMITATION = "Read-only prototype: it never writes to the official FPL API."
SELLING_PRICE_LIMITATION = (
    "Selling prices are approximated by current prices; the picks payload does "
    "not expose purchase prices."
)
FREE_TRANSFERS_LIMITATION = (
    "Free transfers use the exact value supplied via --free-transfers (the "
    "picks payload does not expose the saved-transfer balance); verify it in "
    "the FPL app before acting."
)
FREE_TRANSFERS_FALLBACK_LIMITATION = (
    "Free transfers fell back to 1: no valid gameweek-bound value was "
    "supplied for this gameweek (the slot was empty or expired with its "
    "gameweek); verify the real balance in the FPL app before acting."
)
COMMON_LIMITATIONS: tuple[str, ...] = (
    READ_ONLY_LIMITATION,
    "Double gameweeks are collapsed to one row and treat the player as home if "
    "either fixture is home.",
    "Chip output is illustrative advice only and never enters the optimiser.",
)
AUTHENTICATED_STATE_LIMITATION = (
    "Prices, bank and free transfers come from the supplied authenticated "
    "capture; execution must re-read them live before approval and preflight."
)
LIMITATIONS: tuple[str, ...] = (
    READ_ONLY_LIMITATION,
    SELLING_PRICE_LIMITATION,
    FREE_TRANSFERS_LIMITATION,
    *COMMON_LIMITATIONS[1:],
)


def _limitations(
    state: AuthenticatedState | None, *, free_transfers_fallback: bool = False
) -> list[str]:
    if state is None:
        if free_transfers_fallback:
            return [
                READ_ONLY_LIMITATION,
                SELLING_PRICE_LIMITATION,
                FREE_TRANSFERS_FALLBACK_LIMITATION,
                *COMMON_LIMITATIONS[1:],
            ]
        return list(LIMITATIONS)
    return [
        READ_ONLY_LIMITATION,
        AUTHENTICATED_STATE_LIMITATION,
        *COMMON_LIMITATIONS[1:],
    ]


class PlannerError(Exception):
    """Raised when live payloads cannot produce a complete plan."""


@dataclass(frozen=True)
class LivePlanInput:
    """All payloads needed to assemble one live plan."""

    bootstrap: Mapping[str, Any]
    fixtures: Sequence[Mapping[str, Any]]
    picks: Mapping[str, Any]
    summaries: Mapping[int, Sequence[Mapping[str, Any]]]
    artifact_path: Path
    season: str
    free_transfers: int
    rules: PrototypeRules
    target_gw: int | None = None
    triple_captain_threshold: float = 8.0
    bench_boost_threshold: float = 12.0
    state: AuthenticatedState | None = None
    free_transfers_fallback: bool = False


def _resolve_target(
    index: BootstrapIndex,
    target_gw: int | None,
):
    if target_gw is not None:
        for event in index.events:
            if event.number == target_gw:
                return event
        raise PlannerError(f"gameweek {target_gw} is not in the bootstrap payload")
    target = index.next_event
    if target is None:
        raise PlannerError("the bootstrap payload has no next gameweek")
    return target


def _picks_event(index: BootstrapIndex):
    event = index.current_event or index.next_event
    if event is None:
        raise PlannerError("the bootstrap payload has no current or next gameweek")
    return event


def _eligible_players(
    index: BootstrapIndex,
    owned_ids: set[int],
) -> list[PlayerMeta]:
    return [
        player
        for player in index.players.values()
        if player.element_id in owned_ids or player.selectable
    ]


def _available_options(
    players: Sequence[PlayerMeta],
    predictions: Mapping[int, float],
) -> list[PlayerOption]:
    options: list[PlayerOption] = []
    for player in players:
        if player.element_id not in predictions:
            continue
        options.append(
            PlayerOption(
                player_id=player.element_id,
                name=player.name,
                position=player.position,
                club=player.club,
                price=player.price,
                predicted_points=float(predictions[player.element_id]),
                in_squad=False,
            )
        )
    return options


def _picks_bank_tenths(picks: Mapping[str, Any]) -> int:
    entry_history = picks.get("entry_history")
    if not isinstance(entry_history, Mapping):
        raise PlannerError("picks payload must contain entry_history")
    try:
        return int(entry_history["bank"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PlannerError("entry_history is missing a valid bank") from exc


def _check_authenticated_state(
    state: AuthenticatedState,
    data: LivePlanInput,
    picks_event: EventMeta,
    owned_ids: set[int],
) -> None:
    if state.gameweek != picks_event.number:
        raise PlannerError(
            f"authenticated state is for gameweek {state.gameweek}, but the "
            f"picks payload is for gameweek {picks_event.number}"
        )
    state_ids = {pick.element_id for pick in state.picks}
    if state_ids != owned_ids:
        raise PlannerError("authenticated squad does not match the picks payload")
    if len(state.picks) != data.rules.squad_size:
        raise PlannerError(
            f"authenticated squad has {len(state.picks)} players, expected "
            f"{data.rules.squad_size}"
        )
    if state.free_transfers != data.free_transfers:
        raise PlannerError(
            f"authenticated free transfers ({state.free_transfers}) conflict "
            f"with the requested value ({data.free_transfers})"
        )
    if state.bank_tenths != _picks_bank_tenths(data.picks):
        raise PlannerError("authenticated bank does not match the picks payload")
    if state.active_chip is not None:
        raise PlannerError(
            f"an active chip ({state.active_chip}) is not supported by the "
            "prototype planner; chips remain manual"
        )


def _authenticated_squad(
    state: AuthenticatedState,
    index: BootstrapIndex,
    predictions: Mapping[int, float],
) -> tuple[tuple[PlayerOption, ...], Decimal]:
    options: list[PlayerOption] = []
    for pick in state.picks:
        player = index.players.get(pick.element_id)
        if player is None:
            raise PlannerError(
                f"authenticated pick {pick.element_id} is not in the bootstrap payload"
            )
        if player.position != pick.position:
            raise PlannerError(
                f"authenticated pick {pick.element_id} has position "
                f"{pick.position}, but the bootstrap payload says "
                f"{player.position}"
            )
        if player.price_tenths != pick.current_price_tenths:
            raise PlannerError(
                f"element {pick.element_id} price changed since capture: "
                f"capture {pick.current_price_tenths}, live {player.price_tenths}"
            )
        if pick.element_id not in predictions:
            raise PlannerError(
                f"owned player {pick.element_id} does not have a prediction"
            )
        options.append(
            PlayerOption(
                player_id=pick.element_id,
                name=player.name,
                position=player.position,
                club=player.club,
                price=player.price,
                predicted_points=float(predictions[pick.element_id]),
                in_squad=True,
                selling_price=decimal_price(pick.selling_price_tenths),
            )
        )
    return tuple(options), state.bank


def build_live_plan(data: LivePlanInput) -> dict[str, Any]:
    """Return a JSON-ready plan assembled from recorded or live payloads."""
    index = build_bootstrap_index(data.bootstrap)
    target = _resolve_target(index, data.target_gw)
    picks_event = _picks_event(index)

    picks = data.picks.get("picks")
    if not isinstance(picks, list):
        raise PlannerError("picks payload must contain a picks list")
    owned_ids: set[int] = set()
    for entry in picks:
        if not isinstance(entry, Mapping) or "element" not in entry:
            raise PlannerError("every pick must contain an element id")
        owned_ids.add(int(entry["element"]))

    if data.state is not None:
        _check_authenticated_state(data.state, data, picks_event, owned_ids)

    eligible = _eligible_players(index, owned_ids)
    frames: list[pd.DataFrame] = []
    for player in eligible:
        history = data.summaries.get(player.element_id)
        if history is None:
            if player.element_id in owned_ids:
                raise PlannerError(
                    f"owned player {player.element_id} has no element summary"
                )
            continue
        was_home = target_home_status(
            data.fixtures,
            team_id=player.team_id,
            event_id=target.number,
        )
        if was_home is None:
            if player.element_id in owned_ids:
                raise PlannerError(
                    f"owned player {player.element_id} has no fixture in "
                    f"gameweek {target.number}"
                )
            continue
        opponent_context = target_opponent_context(
            data.fixtures,
            index,
            team_id=player.team_id,
            event_id=target.number,
        )
        frames.append(
            element_history_frame(
                player,
                history,
                season=data.season,
                target_gw=target.number,
                was_home=was_home,
                opponent_context=opponent_context,
            )
        )
    if not frames:
        raise PlannerError("no live player history could be assembled")

    feature_frame, schema = build_feature_rows(pd.concat(frames, ignore_index=True))
    target_rows = cast(
        pd.DataFrame,
        feature_frame[feature_frame["GW"] == target.number],
    )
    if target_rows.empty:
        raise PlannerError(
            f"no target rows were assembled for gameweek {target.number}"
        )
    predicted = predict_frame(data.artifact_path, target_rows, schema)

    predictions: dict[int, float] = {}
    for name, value in zip(target_rows["name"], predicted, strict=True):
        try:
            element_id = int(str(name).removeprefix("element_"))
        except ValueError as exc:
            raise PlannerError(f"unexpected player key: {name}") from exc
        predictions[element_id] = float(value)

    if data.state is not None:
        owned_options, bank = _authenticated_squad(data.state, index, predictions)
    else:
        owned_options, bank = picks_to_squad(data.picks, index, predictions=predictions)
    available = _available_options(eligible, predictions)
    by_id = {option.player_id: option for option in available}
    for option in owned_options:
        by_id[option.player_id] = option
    universe = tuple(by_id.values())
    if len(universe) < data.rules.squad_size:
        raise PlannerError(
            f"fewer predicted players than a legal squad: {len(universe)} available"
        )

    request = OptimisationRequest(
        players=universe,
        bank=bank,
        free_transfers=data.free_transfers,
        rules=data.rules,
    )
    plan = optimise_plan(request)
    chips = chip_recommendations(
        plan,
        triple_captain_threshold=data.triple_captain_threshold,
        bench_boost_threshold=data.bench_boost_threshold,
    )

    digest = hashlib.sha256(Path(data.artifact_path).read_bytes()).hexdigest()
    report: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "season": data.season,
        "target_gameweek": {"number": target.number, "name": target.name},
        "picks_gameweek": picks_event.number,
        "model": {
            "artifact": str(data.artifact_path),
            "sha256": digest,
        },
        "bank_before": str(bank),
        "free_transfers": data.free_transfers,
        "rules": {
            "squad_size": data.rules.squad_size,
            "max_per_club": data.rules.max_per_club,
            "starters": data.rules.starters,
            "hit_cost": data.rules.hit_cost,
        },
        "plan": plan_to_dict(plan),
        "chips": chip_recommendations_to_dict(chips),
        "limitations": _limitations(
            data.state, free_transfers_fallback=data.free_transfers_fallback
        ),
    }
    if data.state is not None:
        report["authenticated_state"] = authenticated_state_to_dict(data.state)
    return report


def decimal_price(tenths: int) -> Decimal:
    """Convert an official price in tenths to a Decimal in millions."""
    return (Decimal(int(tenths)) / Decimal(10)).quantize(Decimal("0.1"))


def required_summary_ids(
    bootstrap: Mapping[str, Any],
    picks: Mapping[str, Any],
) -> tuple[int, ...]:
    """Return the element-summary ids needed for a plan (selectable or owned)."""
    index = build_bootstrap_index(bootstrap)
    raw_picks = picks.get("picks")
    if not isinstance(raw_picks, list):
        raise LiveDataError("picks payload must contain a picks list")
    owned = {int(entry["element"]) for entry in raw_picks}
    return tuple(
        player.element_id
        for player in index.players.values()
        if player.element_id in owned or player.selectable
    )

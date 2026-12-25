"""Command-line entry point for the read-only FPL feasibility prototype.

Commands
--------
``train``    build features from local history and save an XGBoost artifact.
``backtest`` run a walk-forward backtest over completed gameweeks.
``plan``     fetch live payloads, predict the next gameweek and print a plan.

Every command emits a single JSON document. ``plan`` only reads public FPL
endpoints plus an optional local capture of the owner's authenticated state; it
never authenticates itself and never writes to the official API.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import httpx

from fpl.prototype.history import HistoryDataError
from fpl.prototype.live import LiveDataError, build_bootstrap_index
from fpl.prototype.model import ModelTrainingError
from fpl.prototype.optimiser import (
    OptimisationError,
    PrototypeRules,
    rules_from_season_rule_set,
)
from fpl.prototype.pipeline import (
    PipelineError,
    backtest_from_history,
    train_from_history,
)
from fpl.prototype.planner import (
    LivePlanInput,
    PlannerError,
    build_live_plan,
    required_summary_ids,
)
from fpl.prototype.report import backtest_to_dict
from fpl.prototype.state import (
    AuthenticatedState,
    AuthenticatedStateError,
    load_authenticated_state,
)

API_BASE = "https://fantasy.premierleague.com/api"
DEFAULT_ARTIFACT = Path("data/prototype/model/model.json")
DEFAULT_HISTORY = Path("data/prototype/history")
DEFAULT_CACHE = Path("data/prototype/cache")
DEFAULT_SEASON = "2026-27"


class CliError(Exception):
    """Raised for invalid command-line combinations."""


FALLBACK_FREE_TRANSFERS = 1


def _resolve_free_transfers(
    state: AuthenticatedState | None,
    requested: int | None,
    requested_gameweek: int | None = None,
    target_gameweek: int | None = None,
) -> tuple[int, bool]:
    """Resolve the free-transfer balance and whether the fallback was used.

    Priority: authenticated state capture (exact, cross-checked by the
    planner), then an explicit ``--free-transfers`` value. A manually
    supplied value may be bound to one gameweek via
    ``--free-transfers-gameweek``: it applies only to that upcoming
    gameweek and expires with it. When no valid value applies to the
    target gameweek (slot empty, or bound to another gameweek), the
    balance falls back to :data:`FALLBACK_FREE_TRANSFERS` and the caller
    records that in the plan limitations.
    """
    if requested is not None and requested < 0:
        raise CliError(f"--free-transfers must not be negative (got {requested})")
    if requested_gameweek is not None and requested_gameweek <= 0:
        raise CliError(
            f"--free-transfers-gameweek must be positive (got {requested_gameweek})"
        )
    if state is not None:
        if requested is not None and requested != state.free_transfers:
            raise CliError(
                f"--free-transfers {requested} conflicts with the authenticated "
                f"state value {state.free_transfers}"
            )
        return state.free_transfers, False
    if requested is None:
        return FALLBACK_FREE_TRANSFERS, True
    if (
        requested_gameweek is not None
        and target_gameweek is not None
        and requested_gameweek != target_gameweek
    ):
        return FALLBACK_FREE_TRANSFERS, True
    return requested, False


def _fetch_json(
    client: httpx.Client,
    url: str,
    cache_dir: Path,
    *,
    refresh: bool,
) -> Any:
    cache_dir.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha256(url.encode("utf-8")).hexdigest() + ".json"
    path = cache_dir / key
    if not refresh and path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            pass
    response = client.get(url)
    response.raise_for_status()
    payload = response.json()
    path.write_text(json.dumps(payload), encoding="utf-8")
    return payload


def _load_rules() -> PrototypeRules:
    from fpl.infrastructure.providers.season_rules_supplement import (
        load_2026_27_supplement,
    )

    return rules_from_season_rule_set(load_2026_27_supplement().rules)


def _plan_command(args: argparse.Namespace) -> dict[str, Any]:
    artifact = Path(args.artifact)
    if not artifact.is_file():
        raise CliError(f"model artifact not found: {artifact}")
    cache_dir = Path(args.cache)

    state: AuthenticatedState | None = None
    if args.state is not None:
        state = load_authenticated_state(Path(args.state))
        if state.team_id != args.team_id:
            raise CliError(
                f"authenticated state belongs to team {state.team_id}, not "
                f"{args.team_id}"
            )

    with httpx.Client(
        timeout=httpx.Timeout(30.0),
        headers={"User-Agent": "fpl-prototype/0.1 (read-only feasibility)"},
    ) as client:
        bootstrap = _fetch_json(
            client,
            f"{API_BASE}/bootstrap-static/",
            cache_dir,
            refresh=args.refresh,
        )
        index = build_bootstrap_index(bootstrap)
        target = (
            next(
                (event for event in index.events if event.number == args.gameweek), None
            )
            if args.gameweek is not None
            else index.next_event
        )
        if target is None:
            raise CliError("could not resolve the target gameweek")
        free_transfers, free_transfers_fallback = _resolve_free_transfers(
            state,
            args.free_transfers,
            args.free_transfers_gameweek,
            target.number,
        )
        picks_event = index.current_event or index.next_event
        if picks_event is None:
            raise CliError("could not resolve the gameweek for team picks")
        picks = _fetch_json(
            client,
            f"{API_BASE}/entry/{args.team_id}/event/{picks_event.number}/picks/",
            cache_dir,
            refresh=args.refresh,
        )
        fixtures = _fetch_json(
            client,
            f"{API_BASE}/fixtures/?event={target.number}",
            cache_dir,
            refresh=args.refresh,
        )
        summaries: dict[int, Sequence[Mapping[str, Any]]] = {}
        element_ids = list(required_summary_ids(bootstrap, picks))
        if args.max_players is not None:
            element_ids = element_ids[: args.max_players]
        for position, element_id in enumerate(element_ids, start=1):
            payload = _fetch_json(
                client,
                f"{API_BASE}/element-summary/{element_id}/",
                cache_dir,
                refresh=args.refresh,
            )
            summaries[element_id] = payload.get("history") or []
            if position % 50 == 0:
                print(
                    f"fetched {position}/{len(element_ids)} element summaries",
                    file=sys.stderr,
                )
            time.sleep(args.delay)

    return build_live_plan(
        LivePlanInput(
            bootstrap=bootstrap,
            fixtures=fixtures,
            picks=picks,
            summaries=summaries,
            artifact_path=artifact,
            season=args.season,
            free_transfers=free_transfers,
            free_transfers_fallback=free_transfers_fallback,
            state=state,
            rules=_load_rules(),
            target_gw=args.gameweek,
            triple_captain_threshold=args.triple_captain_threshold,
            bench_boost_threshold=args.bench_boost_threshold,
        )
    )


def _train_command(args: argparse.Namespace) -> dict[str, Any]:
    result = train_from_history(
        Path(args.history),
        Path(args.artifact),
        first_season=args.first_season,
        last_season=args.last_season,
    )
    return {
        "artifact": str(result.artifact_path),
        "metadata": str(result.metadata_path),
        "row_count": result.row_count,
        "feature_count": result.feature_count,
        "first_season": args.first_season,
        "last_season": args.last_season,
    }


def _backtest_command(args: argparse.Namespace) -> dict[str, Any]:
    summary = backtest_from_history(
        Path(args.history),
        Path(args.artifact),
        season=args.season,
        first_gw=args.first_gw,
        last_gw=args.last_gw,
    )
    payload = backtest_to_dict(summary)
    payload.update(
        {
            "season": args.season,
            "first_gw": args.first_gw,
            "last_gw": args.last_gw,
            "artifact": str(args.artifact),
        }
    )
    return payload


def _emit(payload: Mapping[str, Any], output: str | None) -> None:
    text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if output is not None:
        path = Path(output)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path}", file=sys.stderr)
    else:
        print(text, end="")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fpl-prototype",
        description="Read-only next-gameweek FPL feasibility prototype.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    train = subparsers.add_parser("train", help="train and save the model artifact")
    train.add_argument("--history", default=str(DEFAULT_HISTORY))
    train.add_argument("--artifact", default=str(DEFAULT_ARTIFACT))
    train.add_argument("--first-season", default="2022-23")
    train.add_argument("--last-season", default="2025-26")
    train.add_argument("--output")

    backtest = subparsers.add_parser(
        "backtest", help="walk-forward backtest over completed gameweeks"
    )
    backtest.add_argument("--history", default=str(DEFAULT_HISTORY))
    backtest.add_argument("--artifact", default=str(DEFAULT_ARTIFACT))
    backtest.add_argument("--season", default=DEFAULT_SEASON)
    backtest.add_argument("--first-gw", type=int, required=True)
    backtest.add_argument("--last-gw", type=int, required=True)
    backtest.add_argument("--output")

    plan = subparsers.add_parser(
        "plan", help="fetch live payloads and print a next-gameweek plan"
    )
    plan.add_argument("--team-id", type=int, required=True)
    plan.add_argument("--artifact", default=str(DEFAULT_ARTIFACT))
    plan.add_argument("--cache", default=str(DEFAULT_CACHE))
    plan.add_argument("--season", default=DEFAULT_SEASON)
    plan.add_argument("--gameweek", type=int)
    plan.add_argument(
        "--free-transfers",
        type=int,
        help="exact saved transfers for the target gameweek when no "
        "authenticated state is supplied (see FPL app); falls back to 1 "
        "when no valid value applies",
    )
    plan.add_argument(
        "--free-transfers-gameweek",
        type=int,
        help="gameweek the --free-transfers value belongs to; it expires "
        "with that gameweek (then the fallback of 1 applies)",
    )
    plan.add_argument(
        "--state",
        help="read-only authenticated state capture (exact prices, bank and transfers)",
    )
    plan.add_argument("--triple-captain-threshold", type=float, default=8.0)
    plan.add_argument("--bench-boost-threshold", type=float, default=12.0)
    plan.add_argument(
        "--max-players",
        type=int,
        help="limit the number of element summaries fetched (smoke tests)",
    )
    plan.add_argument(
        "--delay",
        type=float,
        default=0.05,
        help="seconds between element-summary requests",
    )
    plan.add_argument("--refresh", action="store_true")
    plan.add_argument("--output")

    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    handlers = {
        "train": _train_command,
        "backtest": _backtest_command,
        "plan": _plan_command,
    }
    try:
        payload = handlers[args.command](args)
    except (
        CliError,
        PlannerError,
        PipelineError,
        HistoryDataError,
        ModelTrainingError,
        OptimisationError,
        LiveDataError,
        AuthenticatedStateError,
        httpx.HTTPError,
    ) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    _emit(payload, getattr(args, "output", None))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

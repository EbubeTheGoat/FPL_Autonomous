"""Normalisation of live official FPL payloads into prototype frames.

Only pure mapping helpers live here. Network retrieval and caching are kept in
:mod:`fpl.prototype.cli` so the normalisation rules can be tested against the
captured fixtures without a network connection.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

import pandas as pd

from fpl.prototype.features import (
    CONTEXT_COLUMNS,
    ROLLBACK_COLUMNS,
    SOURCE_COLUMNS,
    normalise_position,
    normalise_team,
)
from fpl.prototype.optimiser import PlayerOption


class LiveDataError(Exception):
    """Raised when a live FPL payload cannot be normalised as expected."""


@dataclass(frozen=True)
class TeamMeta:
    """Bootstrap team fields used for opponent-strength context."""

    team_id: int
    name: str
    strength: int
    strength_attack_home: int
    strength_attack_away: int
    strength_defence_home: int
    strength_defence_away: int
    strength_overall_home: int
    strength_overall_away: int


@dataclass(frozen=True)
class PlayerMeta:
    """The bootstrap-static fields the prototype needs for one player."""

    element_id: int
    name: str
    position: str
    club: str
    team_id: int
    price_tenths: int
    status: str
    chance_of_playing_next_round: int | None

    @property
    def price(self) -> Decimal:
        return (Decimal(self.price_tenths) / Decimal(10)).quantize(Decimal("0.1"))

    @property
    def selectable(self) -> bool:
        if self.status != "a":
            return False
        chance = self.chance_of_playing_next_round
        return chance is None or chance > 0


@dataclass(frozen=True)
class EventMeta:
    """One gameweek from the bootstrap-static events list."""

    number: int
    name: str
    finished: bool
    is_current: bool
    is_next: bool


@dataclass(frozen=True)
class BootstrapIndex:
    """Lookup tables derived from one bootstrap-static payload."""

    players: Mapping[int, PlayerMeta]
    teams: Mapping[int, str]
    team_meta: Mapping[int, TeamMeta]
    positions: Mapping[int, str]
    events: tuple[EventMeta, ...]

    @property
    def current_event(self) -> EventMeta | None:
        for event in self.events:
            if event.is_current:
                return event
        finished = [event for event in self.events if event.finished]
        return finished[-1] if finished else None

    @property
    def next_event(self) -> EventMeta | None:
        for event in self.events:
            if event.is_next:
                return event
        unfinished = [event for event in self.events if not event.finished]
        return unfinished[0] if unfinished else None


def _require_list(payload: Mapping[str, Any], key: str) -> list[Any]:
    value = payload.get(key)
    if not isinstance(value, list):
        raise LiveDataError(f"bootstrap payload section {key!r} must be a list")
    return value


def _require_mapping(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise LiveDataError(f"{label} must be an object")
    return value


def _team_int(team: Mapping[str, Any], key: str) -> int:
    try:
        return int(team.get(key) or 0)
    except (TypeError, ValueError):
        return 0


def build_bootstrap_index(payload: Mapping[str, Any]) -> BootstrapIndex:
    """Build the prototype lookup tables from a bootstrap-static payload."""
    teams_payload = _require_list(payload, "teams")
    elements_payload = _require_list(payload, "elements")
    element_types_payload = _require_list(payload, "element_types")
    events_payload = _require_list(payload, "events")

    teams: dict[int, str] = {}
    team_meta: dict[int, TeamMeta] = {}
    for entry in teams_payload:
        team = _require_mapping(entry, "team entry")
        try:
            team_id = int(team["id"])
            name = normalise_team(team["name"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LiveDataError("team entry is missing a valid id or name") from exc
        teams[team_id] = name
        team_meta[team_id] = TeamMeta(
            team_id=team_id,
            name=name,
            strength=_team_int(team, "strength"),
            strength_attack_home=_team_int(team, "strength_attack_home"),
            strength_attack_away=_team_int(team, "strength_attack_away"),
            strength_defence_home=_team_int(team, "strength_defence_home"),
            strength_defence_away=_team_int(team, "strength_defence_away"),
            strength_overall_home=_team_int(team, "strength_overall_home"),
            strength_overall_away=_team_int(team, "strength_overall_away"),
        )

    positions: dict[int, str] = {}
    for entry in element_types_payload:
        element_type = _require_mapping(entry, "element type entry")
        try:
            type_id = int(element_type["id"])
            position = normalise_position(element_type["singular_name_short"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LiveDataError(
                "element type entry is missing a valid id or short name"
            ) from exc
        positions[type_id] = position

    players: dict[int, PlayerMeta] = {}
    for entry in elements_payload:
        element = _require_mapping(entry, "element entry")
        try:
            element_id = int(element["id"])
            team_id = int(element["team"])
            type_id = int(element["element_type"])
            name = str(element["web_name"]).strip()
            price_tenths = int(element["now_cost"])
            status = str(element["status"]).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise LiveDataError(
                "element entry is missing a required bootstrap field"
            ) from exc
        if not name:
            raise LiveDataError("element entry has a blank web_name")
        if team_id not in teams:
            raise LiveDataError(f"element {element_id} references an unknown team")
        if type_id not in positions:
            raise LiveDataError(
                f"element {element_id} references an unknown element type"
            )
        chance = element.get("chance_of_playing_next_round")
        chance_value = None if chance is None else int(chance)
        players[element_id] = PlayerMeta(
            element_id=element_id,
            name=name,
            position=positions[type_id],
            club=teams[team_id],
            team_id=team_id,
            price_tenths=price_tenths,
            status=status,
            chance_of_playing_next_round=chance_value,
        )

    events: list[EventMeta] = []
    for entry in events_payload:
        event = _require_mapping(entry, "event entry")
        try:
            number = int(event["id"])
            name = str(event["name"]).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise LiveDataError("event entry is missing a valid id or name") from exc
        events.append(
            EventMeta(
                number=number,
                name=name,
                finished=bool(event.get("finished", False)),
                is_current=bool(event.get("is_current", False)),
                is_next=bool(event.get("is_next", False)),
            )
        )
    events.sort(key=lambda event: event.number)
    return BootstrapIndex(
        players=players,
        teams=teams,
        team_meta=team_meta,
        positions=positions,
        events=tuple(events),
    )


def _as_float(value: object) -> float:
    if value is None:
        return float("nan")
    if isinstance(value, str) and not value.strip():
        return float("nan")
    return float(value)  # type: ignore[arg-type]


def element_history_frame(
    player: PlayerMeta,
    history: Sequence[Mapping[str, Any]],
    *,
    season: str,
    target_gw: int,
    was_home: bool | None,
    opponent_context: Mapping[str, float] | None = None,
) -> pd.DataFrame:
    """Normalise one player's element-summary history and append a target row.

    ``was_home`` is the player's home/away status in the target gameweek. It is
    ``None`` when the club has no fixture (a blank gameweek), which the caller
    must resolve before asking for a prediction.

    ``opponent_context`` provides verified opponent strength/goals stats for the
    target gameweek (from FPL bootstrap/fixture data). It is attached only to
    the target row; historical rows keep 0.0 context unless the caller supplies
    enriched history.
    """
    if was_home is None:
        raise LiveDataError(
            f"player {player.element_id} has no home or away fixture in gameweek "
            f"{target_gw}"
        )
    if not isinstance(history, Sequence):
        raise LiveDataError("player history must be a sequence")

    group_key = f"element_{player.element_id}"
    rows: list[dict[str, object]] = []
    for entry in history:
        row = _require_mapping(entry, "history entry")
        try:
            gameweek = int(row["round"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LiveDataError(
                f"history entry for element {player.element_id} has no valid round"
            ) from exc
        record: dict[str, object] = {
            "name": group_key,
            "position": player.position,
            "team": player.club,
            "was_home": bool(row.get("was_home", False)),
            "GW": gameweek,
            "season": season,
            "minutes": _as_float(row.get("minutes")),
        }
        for column in ROLLBACK_COLUMNS:
            record[column] = _as_float(row.get(column))
        rows.append(record)

    target: dict[str, object] = {
        "name": group_key,
        "position": player.position,
        "team": player.club,
        "was_home": bool(was_home),
        "GW": int(target_gw),
        "season": season,
        "minutes": float("nan"),
    }
    for column in ROLLBACK_COLUMNS:
        # The target row's own statistics are never features; expected_assists
        # is set non-null so the shared filter keeps the row.
        target[column] = 0.0 if column == "expected_assists" else float("nan")
    target["total_points"] = float("nan")
    ctx = {column: 0.0 for column in CONTEXT_COLUMNS}
    if opponent_context:
        for column in CONTEXT_COLUMNS:
            if column in opponent_context:
                try:
                    ctx[column] = float(opponent_context[column])
                except (TypeError, ValueError):
                    ctx[column] = 0.0
    target.update(ctx)
    # also ensure history rows have context columns (default 0.0)
    for row in rows:
        for column in CONTEXT_COLUMNS:
            row.setdefault(column, 0.0)
    rows.append(target)
    return pd.DataFrame(rows, columns=list(SOURCE_COLUMNS) + list(CONTEXT_COLUMNS))


def target_home_status(
    fixtures: Sequence[Mapping[str, Any]],
    *,
    team_id: int,
    event_id: int,
) -> bool | None:
    """Return whether a club plays at home in a gameweek, or ``None`` if blank."""
    for fixture in fixtures:
        try:
            fixture_event = int(fixture["event"])
        except (KeyError, TypeError, ValueError):
            continue
        if fixture_event != event_id:
            continue
        if int(fixture["team_h"]) == team_id:
            return True
        if int(fixture["team_a"]) == team_id:
            return False
    return None


def _safe_int(value: object) -> int | None:
    try:
        if value is None:
            return None
        return int(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None


def target_opponent_context(
    fixtures: Sequence[Mapping[str, Any]],
    index: BootstrapIndex,
    *,
    team_id: int,
    event_id: int,
) -> dict[str, float]:
    """Return opponent strength/goal stats for a team's target gameweek.

    Strength ratings come from verified FPL bootstrap-static team data. Goals
    scored/conceded are season-to-date totals from the same verified source when
    present (0 when not available). The returned dict uses the context feature
    names so it can be merged directly into a feature row.
    """
    opponent_id: int | None = None
    is_home: bool | None = None
    for fixture in fixtures:
        if _safe_int(fixture.get("event")) != event_id:
            continue
        try:
            home = int(fixture["team_h"])
            away = int(fixture["team_a"])
        except (KeyError, TypeError, ValueError):
            continue
        if home == team_id:
            opponent_id = away
            is_home = True
            break
        if away == team_id:
            opponent_id = home
            is_home = False
            break

    if opponent_id is None or is_home is None:
        return {column: 0.0 for column in CONTEXT_COLUMNS}

    meta = index.team_meta.get(opponent_id)
    if meta is None:
        return {column: 0.0 for column in CONTEXT_COLUMNS}

    if is_home:
        # Player is home => opponent is away
        strength_attack = float(meta.strength_attack_away)
        strength_defence = float(meta.strength_defence_away)
        strength_overall = float(meta.strength_overall_away or meta.strength)
    else:
        # Player is away => opponent is home
        strength_attack = float(meta.strength_attack_home)
        strength_defence = float(meta.strength_defence_home)
        strength_overall = float(meta.strength_overall_home or meta.strength)

    # Team-level season-to-date goals: use bootstrap record where available.
    # Bootstrap-static doesn't expose goals_for/against totals directly in all
    # seasons; when missing we leave as 0.0 (strength still carries signal).
    goals_scored = 0.0
    goals_conceded = 0.0
    # Some payloads include these; read defensively.
    # (No stable public field in current bootstrap; kept for forward-compat.)
    for key in ("goals_scored", "scored"):
        val = _safe_int(meta.__dict__.get(key)) if hasattr(meta, key) else None
        if val is not None:
            goals_scored = float(val)
            break
    for key in ("goals_conceded", "conceded"):
        val = _safe_int(meta.__dict__.get(key)) if hasattr(meta, key) else None
        if val is not None:
            goals_conceded = float(val)
            break

    return {
        "opponent_strength": strength_overall,
        "opponent_strength_attack": strength_attack,
        "opponent_strength_defence": strength_defence,
        "opponent_goals_scored": goals_scored,
        "opponent_goals_conceded": goals_conceded,
    }


def picks_to_squad(
    payload: Mapping[str, Any],
    index: BootstrapIndex,
    *,
    predictions: Mapping[int, float],
) -> tuple[tuple[PlayerOption, ...], Decimal]:
    """Convert an owner's picks payload into squad options and a bank value."""
    picks = payload.get("picks")
    entry_history = payload.get("entry_history")
    if not isinstance(picks, list):
        raise LiveDataError("picks payload must contain a picks list")
    if not isinstance(entry_history, Mapping):
        raise LiveDataError("picks payload must contain entry_history")
    try:
        bank = Decimal(int(entry_history["bank"])) / Decimal(10)
    except (KeyError, TypeError, ValueError) as exc:
        raise LiveDataError("entry_history is missing a valid bank") from exc

    options: list[PlayerOption] = []
    for entry in picks:
        pick = _require_mapping(entry, "pick entry")
        try:
            element_id = int(pick["element"])
        except (KeyError, TypeError, ValueError) as exc:
            raise LiveDataError("pick entry is missing a valid element id") from exc
        player = index.players.get(element_id)
        if player is None:
            raise LiveDataError(
                f"pick references an unknown bootstrap element: {element_id}"
            )
        if element_id not in predictions:
            raise LiveDataError(f"pick {element_id} does not have a prediction")
        options.append(
            PlayerOption(
                player_id=element_id,
                name=player.name,
                position=player.position,
                club=player.club,
                price=player.price,
                predicted_points=float(predictions[element_id]),
                in_squad=True,
                selling_price=player.price,
            )
        )
    if not options:
        raise LiveDataError("picks payload contains no players")
    return tuple(options), bank

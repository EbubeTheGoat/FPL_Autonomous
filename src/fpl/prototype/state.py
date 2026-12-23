"""Read-only authenticated team state captured outside the prototype.

The public picks payload exposes neither exact selling prices nor the saved
free-transfer balance. ADR 008 requires both for an executable plan, so the
owner captures them once from an authenticated FPL session and supplies the
file to the planner. The prototype never authenticates or writes; it only
validates and consumes the capture.

The format is deliberately strict: unknown fields and inconsistent values are
rejected so a typo cannot silently become an execution assumption.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

STATE_VERSION = 1
STATE_KIND = "authenticated-team-state"
ACTIVE_CHIPS = frozenset({"wildcard", "freehit", "bboost", "3xc"})
POSITIONS = frozenset({"GK", "DEF", "MID", "FWD"})

_REQUIRED_FIELDS = frozenset(
    {
        "kind",
        "version",
        "team_id",
        "captured_at",
        "gameweek",
        "bank_tenths",
        "free_transfers",
        "active_chip",
        "deadline",
        "picks",
    }
)
_OPTIONAL_FIELDS = frozenset({"source"})
_PICK_FIELDS = frozenset(
    {
        "element_id",
        "position",
        "purchase_price_tenths",
        "selling_price_tenths",
        "current_price_tenths",
    }
)


class AuthenticatedStateError(Exception):
    """Raised when an authenticated-state capture is malformed or inconsistent."""


def _require_non_negative_int(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise AuthenticatedStateError(f"{field} must be a non-negative integer")
    return value


@dataclass(frozen=True)
class StatePick:
    """One owned player with the prices only an authenticated session exposes."""

    element_id: int
    position: str
    purchase_price_tenths: int
    selling_price_tenths: int
    current_price_tenths: int

    def __post_init__(self) -> None:
        if (
            isinstance(self.element_id, bool)
            or not isinstance(self.element_id, int)
            or self.element_id < 1
        ):
            raise AuthenticatedStateError("element_id must be a positive integer")
        if self.position not in POSITIONS:
            raise AuthenticatedStateError(
                f"position must be one of {sorted(POSITIONS)}"
            )
        for field in (
            "purchase_price_tenths",
            "selling_price_tenths",
            "current_price_tenths",
        ):
            _require_non_negative_int(getattr(self, field), field)
        if self.current_price_tenths < 1:
            raise AuthenticatedStateError("current_price_tenths must be positive")


@dataclass(frozen=True)
class AuthenticatedState:
    """A validated snapshot of the owner's authenticated FPL team state."""

    version: int
    team_id: int
    captured_at: datetime
    gameweek: int
    bank_tenths: int
    free_transfers: int
    active_chip: str | None
    deadline: datetime
    picks: tuple[StatePick, ...]
    source: str | None = None

    def __post_init__(self) -> None:
        if self.version != STATE_VERSION:
            raise AuthenticatedStateError(
                f"unsupported authenticated state version: {self.version}"
            )
        if (
            isinstance(self.team_id, bool)
            or not isinstance(self.team_id, int)
            or self.team_id < 1
        ):
            raise AuthenticatedStateError("team_id must be a positive integer")
        if (
            not isinstance(self.captured_at, datetime)
            or self.captured_at.tzinfo is None
        ):
            raise AuthenticatedStateError(
                "captured_at must be a timezone-aware datetime"
            )
        if not isinstance(self.deadline, datetime) or self.deadline.tzinfo is None:
            raise AuthenticatedStateError("deadline must be a timezone-aware datetime")
        if self.deadline <= self.captured_at:
            raise AuthenticatedStateError("deadline must be after captured_at")
        if (
            isinstance(self.gameweek, bool)
            or not isinstance(self.gameweek, int)
            or self.gameweek < 1
        ):
            raise AuthenticatedStateError("gameweek must be a positive integer")
        _require_non_negative_int(self.bank_tenths, "bank_tenths")
        _require_non_negative_int(self.free_transfers, "free_transfers")
        if self.active_chip is not None and self.active_chip not in ACTIVE_CHIPS:
            raise AuthenticatedStateError(
                f"active_chip must be null or one of {sorted(ACTIVE_CHIPS)}"
            )
        picks = tuple(self.picks)
        if not picks:
            raise AuthenticatedStateError("picks must not be empty")
        for pick in picks:
            if not isinstance(pick, StatePick):
                raise AuthenticatedStateError("picks must contain StatePick values")
        element_ids = [pick.element_id for pick in picks]
        if len(element_ids) != len(set(element_ids)):
            raise AuthenticatedStateError("picks contain duplicate element ids")
        if self.source is not None and (
            not isinstance(self.source, str) or not self.source.strip()
        ):
            raise AuthenticatedStateError("source must be a non-empty string")
        object.__setattr__(self, "picks", picks)

    @property
    def bank(self) -> Decimal:
        """Return the bank in millions, matching the prototype price unit."""
        return (Decimal(self.bank_tenths) / Decimal(10)).quantize(Decimal("0.1"))


def _expect_mapping(value: object, label: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping):
        raise AuthenticatedStateError(f"{label} must be an object")
    return value


def _require_fields(
    payload: Mapping[str, Any],
    *,
    required: frozenset[str],
    optional: frozenset[str],
    label: str,
) -> None:
    unknown = set(payload) - required - optional
    if unknown:
        raise AuthenticatedStateError(f"{label} has unknown fields: {sorted(unknown)}")
    missing = required - set(payload)
    if missing:
        raise AuthenticatedStateError(f"{label} is missing fields: {sorted(missing)}")


def _require_string(payload: Mapping[str, Any], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value.strip():
        raise AuthenticatedStateError(f"{field} must be a non-empty string")
    return value


def _require_timestamp(payload: Mapping[str, Any], field: str) -> datetime:
    raw = payload.get(field)
    if not isinstance(raw, str) or not raw.strip():
        raise AuthenticatedStateError(f"{field} must be an ISO-8601 string")
    try:
        value = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError as exc:
        raise AuthenticatedStateError(
            f"{field} is not a valid ISO-8601 timestamp"
        ) from exc
    if value.tzinfo is None or value.utcoffset() is None:
        raise AuthenticatedStateError(f"{field} must include a timezone offset")
    return value


def _parse_pick(entry: object, index: int) -> StatePick:
    label = f"picks[{index}]"
    payload = _expect_mapping(entry, label)
    _require_fields(
        payload,
        required=_PICK_FIELDS,
        optional=frozenset(),
        label=label,
    )
    position = payload.get("position")
    if not isinstance(position, str):
        raise AuthenticatedStateError(f"{label} position must be a string")
    return StatePick(
        element_id=payload["element_id"],  # type: ignore[arg-type]
        position=position,
        purchase_price_tenths=payload["purchase_price_tenths"],  # type: ignore[arg-type]
        selling_price_tenths=payload["selling_price_tenths"],  # type: ignore[arg-type]
        current_price_tenths=payload["current_price_tenths"],  # type: ignore[arg-type]
    )


def parse_authenticated_state(payload: object) -> AuthenticatedState:
    """Validate a decoded capture and return the immutable state value."""
    data = _expect_mapping(payload, "authenticated state")
    _require_fields(
        data,
        required=_REQUIRED_FIELDS,
        optional=_OPTIONAL_FIELDS,
        label="authenticated state",
    )
    if data.get("kind") != STATE_KIND:
        raise AuthenticatedStateError(f"kind must be {STATE_KIND!r}")

    raw_picks = data.get("picks")
    if not isinstance(raw_picks, list):
        raise AuthenticatedStateError("picks must be a list")
    picks = tuple(_parse_pick(entry, index) for index, entry in enumerate(raw_picks))

    source = data.get("source")
    if source is not None and (not isinstance(source, str) or not source.strip()):
        raise AuthenticatedStateError("source must be a non-empty string")

    active_chip = data.get("active_chip")
    if active_chip is not None and not isinstance(active_chip, str):
        raise AuthenticatedStateError(
            f"active_chip must be null or one of {sorted(ACTIVE_CHIPS)}"
        )

    gameweek = data.get("gameweek")
    if isinstance(gameweek, bool) or not isinstance(gameweek, int):
        raise AuthenticatedStateError("gameweek must be a positive integer")

    return AuthenticatedState(
        version=data["version"],  # type: ignore[arg-type]
        team_id=data["team_id"],  # type: ignore[arg-type]
        captured_at=_require_timestamp(data, "captured_at"),
        source=source,
        gameweek=gameweek,
        bank_tenths=data["bank_tenths"],  # type: ignore[arg-type]
        free_transfers=data["free_transfers"],  # type: ignore[arg-type]
        active_chip=active_chip,
        deadline=_require_timestamp(data, "deadline"),
        picks=picks,
    )


def load_authenticated_state(path: Path) -> AuthenticatedState:
    """Load and validate a capture file written by an authenticated session."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise AuthenticatedStateError(
            f"cannot read authenticated state: {path}"
        ) from exc
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise AuthenticatedStateError(
            f"authenticated state is not valid JSON: {path}"
        ) from exc
    return parse_authenticated_state(payload)


def authenticated_state_to_dict(state: AuthenticatedState) -> dict[str, Any]:
    """Return the JSON-ready form recorded alongside a plan."""
    return {
        "version": state.version,
        "team_id": state.team_id,
        "captured_at": state.captured_at.isoformat(),
        "source": state.source,
        "gameweek": state.gameweek,
        "bank_tenths": state.bank_tenths,
        "bank": str(state.bank),
        "free_transfers": state.free_transfers,
        "active_chip": state.active_chip,
        "deadline": state.deadline.isoformat(),
        "picks": [
            {
                "element_id": pick.element_id,
                "position": pick.position,
                "purchase_price_tenths": pick.purchase_price_tenths,
                "selling_price_tenths": pick.selling_price_tenths,
                "current_price_tenths": pick.current_price_tenths,
            }
            for pick in state.picks
        ],
    }

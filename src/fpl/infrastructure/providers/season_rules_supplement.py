"""Load and validate a reviewed per-season rule supplement bundle.

The official FPL API does not expose every :class:`SeasonRuleSet` value. The
reviewed supplement supplies the complete rule set, and the API is an
authoritative cross-check when data is refreshed.

Bundles are versioned JSON documents stored outside the domain and application
layers. Every field carries its official source and either a short quotation or
an explicit derivation note, so a reviewer can audit the value without reading
loader code. Live deadlines, chip windows and prices are deliberately absent:
they belong to the official API and gameweek records.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass, fields
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, cast
from urllib.parse import urlparse

from fpl.domain.football_data import (
    ChipRules,
    InvalidSeasonRules,
    LineupRules,
    ScoringRules,
    SeasonRuleSet,
    SquadRules,
    TransferRules,
)

DEFAULT_SUPPLEMENT_PATH = (
    Path(__file__).resolve().parents[2] / "data" / "season_rules" / "2026_27.json"
)

_RULE_GROUPS: tuple[tuple[str, type[Any]], ...] = (
    ("squad", SquadRules),
    ("lineup", LineupRules),
    ("transfers", TransferRules),
    ("chips", ChipRules),
    ("scoring", ScoringRules),
)
_FIELD_KEYS = frozenset({"value", "source", "evidence", "derived", "derivation"})


class SupplementBundleError(Exception):
    """Base class for a supplement bundle that cannot be used."""


class InvalidSeasonRulesSupplement(SupplementBundleError):
    """Raised when a supplement bundle has malformed or missing information."""


@dataclass(frozen=True)
class SupplementField:
    """One reviewed rule value and the evidence that supports it."""

    path: str
    value: object
    source_url: str
    evidence: str
    derived: bool
    derivation: str | None = None


@dataclass(frozen=True)
class SeasonRulesSupplement:
    """A validated supplement bundle with review and field provenance metadata."""

    season: str
    version: int
    retrieved_at: datetime
    reviewed_by: str
    review_note: str
    sources: Mapping[str, str]
    rules: SeasonRuleSet
    fields: Mapping[str, SupplementField]

    def __post_init__(self) -> None:
        object.__setattr__(self, "sources", MappingProxyType(dict(self.sources)))
        object.__setattr__(self, "fields", MappingProxyType(dict(self.fields)))


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise InvalidSeasonRulesSupplement(f"{name} must be a non-blank string")
    return value


def _mapping(value: object, name: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise InvalidSeasonRulesSupplement(f"{name} must be a mapping")
    return value


def _positive_integer(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise InvalidSeasonRulesSupplement(f"{name} must be a positive integer")
    return value


def _timestamp(value: object, name: str) -> datetime:
    text = _text(value, name)
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise InvalidSeasonRulesSupplement(
            f"{name} must be an ISO-8601 timestamp"
        ) from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise InvalidSeasonRulesSupplement(f"{name} must be timezone-aware")
    return parsed.astimezone(UTC)


def _https_url(value: object, name: str) -> str:
    text = _text(value, name)
    parsed = urlparse(text)
    if parsed.scheme != "https" or not parsed.netloc:
        raise InvalidSeasonRulesSupplement(f"{name} must be an absolute https URL")
    return text


def _known_paths() -> dict[str, tuple[str, type[Any], str]]:
    paths: dict[str, tuple[str, type[Any], str]] = {}
    for group_name, group_type in _RULE_GROUPS:
        for rule_field in fields(group_type):
            paths[f"{group_name}.{rule_field.name}"] = (
                group_name,
                group_type,
                rule_field.name,
            )
    return paths


def _read_document(path: Path) -> Mapping[str, object]:
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise SupplementBundleError(
            f"Could not read supplement bundle {path}: {exc}"
        ) from exc
    try:
        document = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise InvalidSeasonRulesSupplement(
            f"Supplement bundle {path} is not valid JSON"
        ) from exc
    if not isinstance(document, Mapping):
        raise InvalidSeasonRulesSupplement(
            f"Supplement bundle {path} must be a JSON object"
        )
    return document


def _parse_sources(document: Mapping[str, object]) -> dict[str, str]:
    raw_sources = _mapping(document.get("sources"), "sources")
    if not raw_sources:
        raise InvalidSeasonRulesSupplement("sources must not be empty")

    sources: dict[str, str] = {}
    for source_id, url in raw_sources.items():
        identifier = _text(source_id, "source id")
        sources[identifier] = _https_url(url, f"sources.{identifier}")
    return sources


def _parse_field(
    path: str,
    value: object,
    sources: Mapping[str, str],
) -> SupplementField:
    entry = _mapping(value, f"fields.{path}")
    unknown_keys = set(entry) - _FIELD_KEYS
    if unknown_keys:
        raise InvalidSeasonRulesSupplement(
            f"fields.{path} has unknown keys: {', '.join(sorted(unknown_keys))}"
        )
    if "value" not in entry:
        raise InvalidSeasonRulesSupplement(f"fields.{path}.value is required")

    source_id = _text(entry.get("source"), f"fields.{path}.source")
    if source_id not in sources:
        raise InvalidSeasonRulesSupplement(
            f"fields.{path} references unknown source {source_id!r}"
        )
    evidence = _text(entry.get("evidence"), f"fields.{path}.evidence")

    derived = entry.get("derived")
    if not isinstance(derived, bool):
        raise InvalidSeasonRulesSupplement(f"fields.{path}.derived must be a boolean")

    raw_derivation = entry.get("derivation")
    if derived:
        derivation = _text(raw_derivation, f"fields.{path}.derivation")
    else:
        if raw_derivation is not None:
            raise InvalidSeasonRulesSupplement(
                f"fields.{path}.derivation is only allowed for derived fields"
            )
        derivation = None

    return SupplementField(
        path=path,
        value=entry["value"],
        source_url=sources[source_id],
        evidence=evidence,
        derived=derived,
        derivation=derivation,
    )


def load_season_rules_supplement(
    path: str | Path = DEFAULT_SUPPLEMENT_PATH,
) -> SeasonRulesSupplement:
    """Load, validate and return one supplement bundle."""
    document = _read_document(Path(path))

    season = _text(document.get("season"), "season")
    version = _positive_integer(document.get("version"), "version")
    retrieved_at = _timestamp(document.get("retrieved_at"), "retrieved_at")
    reviewed_by = _text(document.get("reviewed_by"), "reviewed_by")
    review_note = _text(document.get("review_note"), "review_note")
    sources = _parse_sources(document)

    raw_fields = _mapping(document.get("fields"), "fields")
    known_paths = _known_paths()
    provided = set(raw_fields)
    missing = sorted(set(known_paths) - provided)
    unknown = sorted(provided - set(known_paths))
    if missing:
        raise InvalidSeasonRulesSupplement(
            f"Missing supplement fields: {', '.join(missing)}"
        )
    if unknown:
        raise InvalidSeasonRulesSupplement(
            f"Unknown supplement fields: {', '.join(unknown)}"
        )

    parsed_fields: dict[str, SupplementField] = {}
    group_values: dict[str, dict[str, object]] = {
        group_name: {} for group_name, _ in _RULE_GROUPS
    }
    for path_name, (group_name, _, field_name) in known_paths.items():
        entry = _parse_field(path_name, raw_fields[path_name], sources)
        parsed_fields[path_name] = entry
        group_values[group_name][field_name] = entry.value

    # Values come from validated JSON and are type-checked by the rule groups
    # themselves; the cast only satisfies static analysis of dynamic construction.
    try:
        rules = SeasonRuleSet(
            squad=SquadRules(**cast(Any, group_values["squad"])),
            lineup=LineupRules(**cast(Any, group_values["lineup"])),
            transfers=TransferRules(**cast(Any, group_values["transfers"])),
            chips=ChipRules(**cast(Any, group_values["chips"])),
            scoring=ScoringRules(**cast(Any, group_values["scoring"])),
        )
    except (InvalidSeasonRules, TypeError) as exc:
        raise InvalidSeasonRulesSupplement(
            f"Supplement rule values are invalid: {exc}"
        ) from exc

    return SeasonRulesSupplement(
        season=season,
        version=version,
        retrieved_at=retrieved_at,
        reviewed_by=reviewed_by,
        review_note=review_note,
        sources=sources,
        rules=rules,
        fields=parsed_fields,
    )


def load_2026_27_supplement(
    path: str | Path | None = None,
) -> SeasonRulesSupplement:
    """Load the reviewed 2026/27 supplement and verify its season."""
    bundle = load_season_rules_supplement(
        DEFAULT_SUPPLEMENT_PATH if path is None else path
    )
    if bundle.season != "2026/27":
        raise InvalidSeasonRulesSupplement(
            f"Expected the 2026/27 season supplement, found {bundle.season!r}"
        )
    return bundle

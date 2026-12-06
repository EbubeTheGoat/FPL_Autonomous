"""Persistence ports for versioned season-rules snapshots.

Repositories persist snapshots; they do not commit transactions. Transaction
boundaries belong to the application workflow through a unit of work.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from fpl.domain.football_data import (
    InvalidSeasonRules,
    SeasonRules,
    SeasonRulesReference,
    SeasonRulesSource,
)


@dataclass(frozen=True)
class SeasonRulesValidationFailure:
    """An auditable record of a rejected rules retrieval."""

    season_id: UUID
    source: SeasonRulesSource
    reason: str
    attempted_version: int | None = None
    payload_fingerprint: str | None = None

    def __post_init__(self) -> None:
        if not self.reason.strip():
            raise InvalidSeasonRules("A validation failure must include a reason")
        if self.attempted_version is not None:
            if isinstance(self.attempted_version, bool) or not isinstance(
                self.attempted_version,
                int,
            ):
                raise InvalidSeasonRules(
                    "The attempted rules version must be an integer"
                )
            if self.attempted_version < 1:
                raise InvalidSeasonRules("The attempted rules version must be positive")
        if self.payload_fingerprint is not None and not (
            self.payload_fingerprint.strip()
        ):
            raise InvalidSeasonRules("The payload fingerprint must not be blank")


class SeasonRulesRepository(Protocol):
    """Persist and retrieve the immutable rules versions for a season."""

    def get(self, reference: SeasonRulesReference) -> SeasonRules:
        """Return the exact snapshot or raise ``SeasonRulesNotFound``."""
        ...

    def latest(self, season_id: UUID) -> SeasonRules:
        """Return the newest snapshot for the season."""
        ...

    def add(self, rules: SeasonRules) -> None:
        """Append the next version without overwriting an existing version."""
        ...

    def list_versions(self, season_id: UUID) -> tuple[SeasonRules, ...]:
        """Return all snapshots for the season in version order."""
        ...


class SeasonRulesValidationFailureRepository(Protocol):
    """Persist rejected rules retrievals for audit and reporting."""

    def add(self, failure: SeasonRulesValidationFailure) -> None:
        """Record a validation failure."""
        ...

    def list_for_season(
        self,
        season_id: UUID,
    ) -> tuple[SeasonRulesValidationFailure, ...]:
        """Return the recorded failures for a season in insertion order."""
        ...

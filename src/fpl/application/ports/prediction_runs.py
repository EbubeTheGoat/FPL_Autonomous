"""Persistence ports for completed prediction runs.

Repositories persist runs; they do not commit transactions. Transaction
boundaries belong to the application workflow through a unit of work.
"""

from __future__ import annotations

from typing import Protocol
from uuid import UUID

from fpl.domain.predictions import PredictionRun


class PredictionRunRepository(Protocol):
    """Persist and retrieve immutable prediction runs."""

    def get(self, run_id: UUID) -> PredictionRun:
        """Return the exact run or raise ``PredictionRunNotFound``."""
        ...

    def latest_for_gameweek(self, target_gameweek_id: UUID) -> PredictionRun:
        """Return the newest run for the gameweek by prediction timestamp."""
        ...

    def list_for_gameweek(self, target_gameweek_id: UUID) -> tuple[PredictionRun, ...]:
        """Return runs for the gameweek ordered by prediction timestamp."""
        ...

    def add(self, run: PredictionRun) -> None:
        """Append a run without overwriting existing history."""
        ...

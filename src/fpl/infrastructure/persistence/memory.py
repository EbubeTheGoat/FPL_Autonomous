"""In-memory persistence for tests and local workflows.

The adapter models the transaction contract: changes are staged in a working
state and become visible to other units of work only after a commit.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import TracebackType
from typing import Self
from uuid import UUID

from fpl.application.ports.season_rules import SeasonRulesValidationFailure
from fpl.domain.football_data import (
    SeasonRules,
    SeasonRulesNotFound,
    SeasonRulesReference,
    SeasonRulesVersionConflict,
)


@dataclass
class _WorkingState:
    rules: dict[UUID, list[SeasonRules]] = field(default_factory=dict)
    validation_failures: list[SeasonRulesValidationFailure] = field(
        default_factory=list
    )


class InMemoryDatabase:
    """Shared in-memory state used by units of work."""

    def __init__(self) -> None:
        self.rules: dict[UUID, list[SeasonRules]] = {}
        self.validation_failures: list[SeasonRulesValidationFailure] = []


class InMemorySeasonRulesRepository:
    """Store immutable season-rules versions in a working state."""

    def __init__(self, state: _WorkingState) -> None:
        self._state = state

    def get(self, reference: SeasonRulesReference) -> SeasonRules:
        for rules in self._state.rules.get(reference.season_id, []):
            if rules.version == reference.version:
                return rules
        raise SeasonRulesNotFound(
            f"SeasonRules version {reference.version} is not stored"
        )

    def latest(self, season_id: UUID) -> SeasonRules:
        versions = self._state.rules.get(season_id)
        if not versions:
            raise SeasonRulesNotFound(
                f"No SeasonRules are stored for season {season_id}"
            )
        return max(versions, key=lambda rules: rules.version)

    def add(self, rules: SeasonRules) -> None:
        versions = self._state.rules.setdefault(rules.season_id, [])
        expected_version = versions[-1].version + 1 if versions else 1
        if rules.version != expected_version:
            raise SeasonRulesVersionConflict(
                f"The next SeasonRules version must be {expected_version}"
            )
        versions.append(rules)

    def list_versions(self, season_id: UUID) -> tuple[SeasonRules, ...]:
        return tuple(
            sorted(
                self._state.rules.get(season_id, []),
                key=lambda rules: rules.version,
            )
        )


class InMemorySeasonRulesValidationFailureRepository:
    """Store rejected rules retrievals in a working state."""

    def __init__(self, state: _WorkingState) -> None:
        self._state = state

    def add(self, failure: SeasonRulesValidationFailure) -> None:
        self._state.validation_failures.append(failure)

    def list_for_season(
        self,
        season_id: UUID,
    ) -> tuple[SeasonRulesValidationFailure, ...]:
        return tuple(
            failure
            for failure in self._state.validation_failures
            if failure.season_id == season_id
        )


class InMemoryUnitOfWork:
    """Coordinate one in-memory transaction across repositories."""

    def __init__(self, database: InMemoryDatabase) -> None:
        self._database = database
        self._state = _WorkingState()
        self._active = False
        self._committed = False
        self._season_rules = InMemorySeasonRulesRepository(self._state)
        self._validation_failures = InMemorySeasonRulesValidationFailureRepository(
            self._state
        )

    @property
    def season_rules(self) -> InMemorySeasonRulesRepository:
        return self._season_rules

    @property
    def validation_failures(
        self,
    ) -> InMemorySeasonRulesValidationFailureRepository:
        return self._validation_failures

    def __enter__(self) -> Self:
        if self._active:
            raise RuntimeError("A unit of work cannot be entered twice")
        self._state.rules = {
            season_id: list(versions)
            for season_id, versions in self._database.rules.items()
        }
        self._state.validation_failures = list(self._database.validation_failures)
        self._active = True
        self._committed = False
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        if not self._active:
            return
        if self._committed:
            self._active = False
            return
        self.rollback()

    def commit(self) -> None:
        if not self._active:
            raise RuntimeError("Cannot commit an inactive unit of work")
        self._database.rules = {
            season_id: list(versions)
            for season_id, versions in self._state.rules.items()
        }
        self._database.validation_failures = list(self._state.validation_failures)
        self._committed = True

    def rollback(self) -> None:
        if not self._active:
            raise RuntimeError("Cannot roll back an inactive unit of work")
        self._state.rules = {}
        self._state.validation_failures = []
        self._active = False
        self._committed = False

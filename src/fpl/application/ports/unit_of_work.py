"""Transaction boundary port for application workflows."""

from __future__ import annotations

from types import TracebackType
from typing import Protocol, Self

from fpl.application.ports.prediction_runs import PredictionRunRepository
from fpl.application.ports.season_rules import (
    SeasonRulesRepository,
    SeasonRulesValidationFailureRepository,
)


class UnitOfWork(Protocol):
    """Coordinates one application transaction.

    Application use cases open the unit of work, perform repository operations,
    and explicitly commit. Leaving the context without a commit, or raising an
    exception, rolls the transaction back.
    """

    def __enter__(self) -> Self:
        """Begin a transaction."""
        ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Roll back unless the transaction was committed."""
        ...

    def commit(self) -> None:
        """Persist all changes made in this transaction."""
        ...

    def rollback(self) -> None:
        """Discard all changes made in this transaction."""
        ...


class SeasonRulesUnitOfWork(UnitOfWork, Protocol):
    """A transaction that exposes the season-rules repositories."""

    @property
    def season_rules(self) -> SeasonRulesRepository:
        """The versioned season-rules repository."""
        ...

    @property
    def validation_failures(self) -> SeasonRulesValidationFailureRepository:
        """The validation-failure audit repository."""
        ...


class PredictionRunUnitOfWork(UnitOfWork, Protocol):
    """A transaction that exposes the prediction-run repository."""

    @property
    def prediction_runs(self) -> PredictionRunRepository:
        """The immutable prediction-run repository."""
        ...

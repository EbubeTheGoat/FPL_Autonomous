"""SQLAlchemy unit of work for prediction-run transactions."""

from __future__ import annotations

from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session

from fpl.application.ports.prediction_runs import PredictionRunRepository
from fpl.infrastructure.database.database import SqlAlchemyDatabase
from fpl.infrastructure.database.prediction_runs import (
    SqlAlchemyPredictionRunRepository,
)


class SqlAlchemyPredictionRunUnitOfWork:
    """Coordinate one SQLAlchemy transaction for prediction runs."""

    def __init__(self, database: SqlAlchemyDatabase) -> None:
        if not isinstance(database, SqlAlchemyDatabase):
            raise TypeError("database must be a SqlAlchemyDatabase")
        self._database = database
        self._session: Session | None = None
        self._committed = False
        self._prediction_runs: SqlAlchemyPredictionRunRepository | None = None

    def __enter__(self) -> Self:
        if self._session is not None:
            raise RuntimeError("A unit of work cannot be entered twice")
        session = self._database.session()
        self._session = session
        self._committed = False
        self._prediction_runs = SqlAlchemyPredictionRunRepository(session)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        session = self._session
        if session is None:
            return
        try:
            if not self._committed:
                session.rollback()
        finally:
            session.close()
            self._session = None
            self._prediction_runs = None

    def commit(self) -> None:
        if self._session is None:
            raise RuntimeError("Cannot commit an inactive unit of work")
        self._session.commit()
        self._committed = True

    def rollback(self) -> None:
        if self._session is None:
            raise RuntimeError("Cannot roll back an inactive unit of work")
        self._session.rollback()
        self._committed = False

    @property
    def prediction_runs(self) -> PredictionRunRepository:
        if self._prediction_runs is None:
            raise RuntimeError("The unit of work is not active")
        return self._prediction_runs

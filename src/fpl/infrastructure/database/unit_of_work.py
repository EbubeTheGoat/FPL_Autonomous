"""SQLAlchemy unit of work for season-rules transactions."""

from __future__ import annotations

from types import TracebackType
from typing import Self

from sqlalchemy.orm import Session

from fpl.application.ports.season_rules import (
    SeasonRulesRepository,
    SeasonRulesValidationFailureRepository,
)
from fpl.infrastructure.database.database import SqlAlchemyDatabase
from fpl.infrastructure.database.repositories import (
    SqlAlchemySeasonRulesRepository,
    SqlAlchemySeasonRulesValidationFailureRepository,
)


class SqlAlchemyUnitOfWork:
    """Coordinate one SQLAlchemy transaction across the rules repositories.

    The application workflow owns the boundary: callers commit explicitly, and
    leaving the context without a commit or raising an exception rolls back.
    """

    def __init__(self, database: SqlAlchemyDatabase) -> None:
        if not isinstance(database, SqlAlchemyDatabase):
            raise TypeError("database must be a SqlAlchemyDatabase")
        self._database = database
        self._session: Session | None = None
        self._committed = False
        self._season_rules: SqlAlchemySeasonRulesRepository | None = None
        self._validation_failures: (
            SqlAlchemySeasonRulesValidationFailureRepository | None
        ) = None

    def __enter__(self) -> Self:
        if self._session is not None:
            raise RuntimeError("A unit of work cannot be entered twice")

        session = self._database.session()
        self._session = session
        self._committed = False
        self._season_rules = SqlAlchemySeasonRulesRepository(session)
        self._validation_failures = SqlAlchemySeasonRulesValidationFailureRepository(
            session
        )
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
            self._season_rules = None
            self._validation_failures = None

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
    def season_rules(self) -> SeasonRulesRepository:
        if self._season_rules is None:
            raise RuntimeError("The unit of work is not active")
        return self._season_rules

    @property
    def validation_failures(self) -> SeasonRulesValidationFailureRepository:
        if self._validation_failures is None:
            raise RuntimeError("The unit of work is not active")
        return self._validation_failures

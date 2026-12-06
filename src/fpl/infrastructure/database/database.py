"""Database connection ownership for SQLAlchemy persistence adapters."""

from __future__ import annotations

from typing import Self

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from fpl.infrastructure.database.models import Base


class SqlAlchemyDatabase:
    """Own an engine and the session factory used by units of work.

    Production deployments construct this from a PostgreSQL URL and create the
    schema with Alembic. ``create_schema`` exists for tests and local workflows;
    it is not a production migration strategy.
    """

    def __init__(self, engine: Engine) -> None:
        if not isinstance(engine, Engine):
            raise TypeError("engine must be a SQLAlchemy Engine")
        self._engine = engine
        self._session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    @classmethod
    def from_url(cls, url: str) -> Self:
        if not isinstance(url, str) or not url.strip():
            raise ValueError("database URL must be a non-blank string")
        return cls(create_engine(url, pool_pre_ping=True))

    @property
    def engine(self) -> Engine:
        """The engine owned by this database."""
        return self._engine

    def session(self) -> Session:
        """Open a new session bound to the owned engine."""
        return self._session_factory()

    def create_schema(self) -> None:
        """Create all tables for tests and local workflows."""
        Base.metadata.create_all(self._engine)

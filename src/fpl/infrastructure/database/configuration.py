"""Environment-driven PostgreSQL connection configuration.

Neon exposes two connection strings for one database: a pooled URL that the
application should use for ordinary queries, and a direct URL that schema
migrations should use because they need a continuous session. This module
resolves both from the environment, normalises them for SQLAlchemy's psycopg 3
driver and fails closed on malformed or insecure remote URLs.

The module reads configuration only. It never opens a connection, so it stays
free of engine and session concerns.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Self

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

# Order matters: a project-specific variable wins over Neon's generic name.
_MIGRATION_VARIABLES = (
    "FPL_DATABASE_URL",
    "DATABASE_URL_UNPOOLED",
    "DATABASE_URL",
)
_POOLED_VARIABLES = (
    "FPL_DATABASE_POOLED_URL",
    "DATABASE_URL_POOLED",
)
_ACCEPTED_DRIVERS = frozenset({"postgresql", "postgresql+psycopg"})
_TLS_MODES = frozenset({"require", "verify-ca", "verify-full"})
_LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


class DatabaseConfigurationError(ValueError):
    """Raised when the environment cannot supply a usable PostgreSQL URL."""


@dataclass(frozen=True)
class DatabaseConfiguration:
    """The resolved URLs for runtime queries and schema migrations."""

    runtime_url: str
    migration_url: str

    @classmethod
    def from_environment(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> Self:
        """Resolve both URLs from the process environment or a supplied mapping.

        Args:
            environ: Environment mapping to read. Defaults to ``os.environ``.

        Raises:
            DatabaseConfigurationError: If no PostgreSQL URL is configured, or
                a supplied URL is malformed, non-PostgreSQL, or remote without
                required TLS.
        """
        source: Mapping[str, str] = os.environ if environ is None else environ
        if not isinstance(source, Mapping):
            raise TypeError("environ must be a mapping of environment variables")

        direct = _first_present(source, _MIGRATION_VARIABLES)
        if direct is None:
            # Single-string deployments (e.g. only a pooled Neon URL is
            # available): the pooled URL also serves migrations.
            direct = _first_present(source, _POOLED_VARIABLES)
        if direct is None:
            names = ", ".join(_MIGRATION_VARIABLES + _POOLED_VARIABLES)
            raise DatabaseConfigurationError(
                f"Set {names} to a PostgreSQL connection string"
            )
        migration_url = _connection_url(*direct)

        pooled = _first_present(source, _POOLED_VARIABLES)
        if pooled is None:
            # Neon publishes the pooled URL as DATABASE_URL and the direct URL
            # as DATABASE_URL_UNPOOLED. Recognise that layout as well.
            candidate = _first_present(source, ("DATABASE_URL",))
            if candidate is not None and _is_pooled(candidate[1]):
                pooled = candidate
        runtime_url = migration_url if pooled is None else _connection_url(*pooled)

        return cls(runtime_url=runtime_url, migration_url=migration_url)


def _first_present(
    environ: Mapping[str, str],
    names: tuple[str, ...],
) -> tuple[str, str] | None:
    for name in names:
        value = environ.get(name)
        if isinstance(value, str) and value.strip():
            return name, value.strip()
    return None


def _is_pooled(value: str) -> bool:
    try:
        host = make_url(value).host
    except ArgumentError:
        return False
    return isinstance(host, str) and "-pooler" in host


def _connection_url(variable: str, value: str) -> str:
    try:
        url = make_url(value)
    except ArgumentError as exc:
        raise DatabaseConfigurationError(
            f"{variable} is not a valid database URL"
        ) from exc

    if url.drivername not in _ACCEPTED_DRIVERS:
        raise DatabaseConfigurationError(
            f"{variable} must be a PostgreSQL URL using the psycopg 3 driver"
        )
    if not url.host:
        raise DatabaseConfigurationError(f"{variable} must name a database host")
    if not url.database:
        raise DatabaseConfigurationError(f"{variable} must name a database")

    if url.host.lower() not in _LOOPBACK_HOSTS:
        sslmode = url.query.get("sslmode")
        if sslmode not in _TLS_MODES:
            raise DatabaseConfigurationError(
                f"{variable} must require TLS for a remote host; set "
                "sslmode=require, verify-ca or verify-full"
            )

    return _with_psycopg_driver(url).render_as_string(hide_password=False)


def _with_psycopg_driver(url: URL) -> URL:
    return url.set(drivername="postgresql+psycopg")

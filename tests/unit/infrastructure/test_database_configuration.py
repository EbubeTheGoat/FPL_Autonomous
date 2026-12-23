"""Tests for environment-driven PostgreSQL configuration."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.engine import make_url

from fpl.infrastructure.database.configuration import (
    DatabaseConfiguration,
    DatabaseConfigurationError,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MIGRATIONS = PROJECT_ROOT / "src" / "fpl" / "infrastructure" / "database" / "migrations"

DIRECT_URL = (
    "postgresql://neondb_owner:secret@"
    "ep-tiny-moon-123.us-east-2.aws.neon.tech/neondb"
    "?sslmode=require&channel_binding=require"
)
UNPOOLED_URL = DIRECT_URL
POOLED_URL = (
    "postgresql://neondb_owner:secret@"
    "ep-tiny-moon-123-pooler.us-east-2.aws.neon.tech/neondb"
    "?sslmode=require&channel_binding=require"
)


def normalised(url: str) -> str:
    return url.replace("postgresql://", "postgresql+psycopg://", 1)


def assert_equivalent(actual: str, expected: str) -> None:
    assert make_url(actual) == make_url(expected)


def test_the_project_variable_supplies_both_connections() -> None:
    configuration = DatabaseConfiguration.from_environment(
        {"FPL_DATABASE_URL": DIRECT_URL}
    )

    assert_equivalent(configuration.migration_url, normalised(DIRECT_URL))
    assert_equivalent(configuration.runtime_url, normalised(DIRECT_URL))


def test_a_single_pooled_var_supplies_both_connections() -> None:
    # Deployments with only one (pooled) connection string: setting just
    # DATABASE_URL_POOLED must resolve runtime and migration URLs to it.
    configuration = DatabaseConfiguration.from_environment(
        {"DATABASE_URL_POOLED": POOLED_URL}
    )

    assert_equivalent(configuration.migration_url, normalised(POOLED_URL))
    assert_equivalent(configuration.runtime_url, normalised(POOLED_URL))


def test_a_single_project_pooled_var_supplies_both_connections() -> None:
    configuration = DatabaseConfiguration.from_environment(
        {"FPL_DATABASE_POOLED_URL": POOLED_URL}
    )

    assert_equivalent(configuration.migration_url, normalised(POOLED_URL))
    assert_equivalent(configuration.runtime_url, normalised(POOLED_URL))


def test_database_url_is_the_neon_fallback() -> None:
    configuration = DatabaseConfiguration.from_environment({"DATABASE_URL": DIRECT_URL})

    assert_equivalent(configuration.migration_url, normalised(DIRECT_URL))
    assert_equivalent(configuration.runtime_url, normalised(DIRECT_URL))


def test_the_pooled_url_is_used_for_the_runtime_connection() -> None:
    configuration = DatabaseConfiguration.from_environment(
        {"DATABASE_URL": DIRECT_URL, "DATABASE_URL_POOLED": POOLED_URL}
    )

    assert_equivalent(configuration.migration_url, normalised(DIRECT_URL))
    assert_equivalent(configuration.runtime_url, normalised(POOLED_URL))


def test_the_unpooled_url_is_used_for_migrations() -> None:
    configuration = DatabaseConfiguration.from_environment(
        {"DATABASE_URL": POOLED_URL, "DATABASE_URL_UNPOOLED": UNPOOLED_URL}
    )

    assert_equivalent(configuration.migration_url, normalised(UNPOOLED_URL))
    assert_equivalent(configuration.runtime_url, normalised(POOLED_URL))


def test_project_variables_take_precedence_over_generic_names() -> None:
    project_url = (
        "postgresql://project:secret@ep-project-1.us-east-2.aws.neon.tech/neondb"
        "?sslmode=require"
    )
    generic_url = (
        "postgresql://generic:secret@ep-generic-1.us-east-2.aws.neon.tech/neondb"
        "?sslmode=require"
    )
    project_pooled = (
        "postgresql://project:secret@ep-project-1-pooler.us-east-2.aws.neon.tech/"
        "neondb?sslmode=require"
    )

    configuration = DatabaseConfiguration.from_environment(
        {
            "FPL_DATABASE_URL": project_url,
            "DATABASE_URL": generic_url,
            "FPL_DATABASE_POOLED_URL": project_pooled,
            "DATABASE_URL_POOLED": POOLED_URL,
        }
    )

    assert_equivalent(configuration.migration_url, normalised(project_url))
    assert_equivalent(configuration.runtime_url, normalised(project_pooled))


def test_the_psycopg_driver_and_credentials_are_preserved() -> None:
    configuration = DatabaseConfiguration.from_environment(
        {"FPL_DATABASE_URL": DIRECT_URL}
    )

    assert configuration.migration_url.startswith("postgresql+psycopg://")
    assert ":secret@" in configuration.migration_url
    assert "sslmode=require" in configuration.migration_url
    assert "channel_binding=require" in configuration.migration_url


def test_an_explicit_psycopg_url_is_accepted() -> None:
    url = DIRECT_URL.replace("postgresql://", "postgresql+psycopg://", 1)

    configuration = DatabaseConfiguration.from_environment({"FPL_DATABASE_URL": url})

    assert_equivalent(configuration.migration_url, url)


def test_a_missing_url_is_rejected() -> None:
    with pytest.raises(DatabaseConfigurationError, match="FPL_DATABASE_URL"):
        DatabaseConfiguration.from_environment({})


def test_blank_values_are_treated_as_missing() -> None:
    with pytest.raises(DatabaseConfigurationError, match="DATABASE_URL"):
        DatabaseConfiguration.from_environment(
            {"FPL_DATABASE_URL": "   ", "DATABASE_URL": ""}
        )


def test_non_postgresql_urls_are_rejected() -> None:
    with pytest.raises(DatabaseConfigurationError, match="PostgreSQL"):
        DatabaseConfiguration.from_environment(
            {"FPL_DATABASE_URL": "sqlite+pysqlite:///local.db"}
        )


def test_unsupported_postgresql_drivers_are_rejected() -> None:
    url = DIRECT_URL.replace("postgresql://", "postgresql+psycopg2://", 1)
    with pytest.raises(DatabaseConfigurationError, match="psycopg"):
        DatabaseConfiguration.from_environment({"FPL_DATABASE_URL": url})


def test_a_url_without_a_host_is_rejected() -> None:
    with pytest.raises(DatabaseConfigurationError, match="host"):
        DatabaseConfiguration.from_environment(
            {"FPL_DATABASE_URL": "postgresql:///neondb?sslmode=require"}
        )


def test_a_url_without_a_database_is_rejected() -> None:
    with pytest.raises(DatabaseConfigurationError, match="database"):
        DatabaseConfiguration.from_environment(
            {
                "FPL_DATABASE_URL": (
                    "postgresql://user:secret@ep-test-1.aws.neon.tech?sslmode=require"
                )
            }
        )


def test_remote_urls_must_require_tls() -> None:
    with pytest.raises(DatabaseConfigurationError, match="sslmode"):
        DatabaseConfiguration.from_environment(
            {
                "FPL_DATABASE_URL": (
                    "postgresql://user:secret@ep-test-1.aws.neon.tech/neondb"
                )
            }
        )


def test_remote_urls_cannot_disable_tls() -> None:
    with pytest.raises(DatabaseConfigurationError, match="sslmode"):
        DatabaseConfiguration.from_environment(
            {
                "FPL_DATABASE_URL": (
                    "postgresql://user:secret@ep-test-1.aws.neon.tech/neondb"
                    "?sslmode=disable"
                )
            }
        )


def test_remote_urls_accept_verified_tls() -> None:
    url = "postgresql://user:secret@ep-test-1.aws.neon.tech/neondb?sslmode=verify-full"

    configuration = DatabaseConfiguration.from_environment({"FPL_DATABASE_URL": url})

    assert "sslmode=verify-full" in configuration.migration_url


@pytest.mark.parametrize(
    "host",
    ["localhost", "127.0.0.1", "[::1]"],
)
def test_loopback_urls_do_not_require_tls(host: str) -> None:
    url = f"postgresql://user:secret@{host}:5432/neondb"

    configuration = DatabaseConfiguration.from_environment({"FPL_DATABASE_URL": url})

    assert configuration.migration_url.startswith("postgresql+psycopg://")


def test_the_environment_mapping_is_not_modified() -> None:
    environ = {"FPL_DATABASE_URL": DIRECT_URL, "DATABASE_URL_POOLED": POOLED_URL}
    expected = dict(environ)

    DatabaseConfiguration.from_environment(environ)

    assert environ == expected


def test_alembic_reads_the_url_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("FPL_DATABASE_URL", raising=False)
    monkeypatch.delenv("DATABASE_URL_UNPOOLED", raising=False)
    monkeypatch.setenv("DATABASE_URL", DIRECT_URL)

    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    command.upgrade(config, "head", sql=True)

    generated = capsys.readouterr().out
    assert "CREATE TABLE season_rules" in generated
    assert "season_rules_provenance" in generated
    assert "season_rules_validation_failures" in generated

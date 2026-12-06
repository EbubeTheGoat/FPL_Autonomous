"""Create the season-rules persistence tables.

Revision ID: 0001_season_rules
Revises:
Create Date: 2026-12-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_season_rules"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "season_rules",
        sa.Column("season_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("provider", sa.String(length=128), nullable=True),
        sa.Column("endpoint", sa.String(length=512), nullable=True),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payload_version", sa.String(length=128), nullable=True),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("change_summary", sa.JSON(), nullable=False),
        sa.CheckConstraint(
            "version >= 1",
            name="ck_season_rules_version_positive",
        ),
        sa.CheckConstraint(
            "(provider IS NULL AND endpoint IS NULL AND retrieved_at IS NULL "
            "AND payload_version IS NULL) OR (provider IS NOT NULL AND "
            "endpoint IS NOT NULL AND retrieved_at IS NOT NULL)",
            name="ck_season_rules_source_complete",
        ),
        sa.CheckConstraint(
            "effective_from IS NULL OR effective_until IS NULL OR "
            "effective_until > effective_from",
            name="ck_season_rules_effective_period",
        ),
        sa.PrimaryKeyConstraint("season_id", "version"),
    )
    op.create_table(
        "season_rules_provenance",
        sa.Column("season_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("field", sa.String(length=128), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "position >= 0",
            name="ck_season_rules_provenance_position",
        ),
        sa.ForeignKeyConstraint(
            ["season_id", "version"],
            ["season_rules.season_id", "season_rules.version"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("season_id", "version", "field"),
    )
    op.create_table(
        "season_rules_validation_failures",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("season_id", sa.Uuid(), nullable=False),
        sa.Column("provider", sa.String(length=128), nullable=False),
        sa.Column("endpoint", sa.String(length=512), nullable=False),
        sa.Column("retrieved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload_version", sa.String(length=128), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("attempted_version", sa.Integer(), nullable=True),
        sa.Column("payload_fingerprint", sa.String(length=128), nullable=True),
        sa.CheckConstraint(
            "attempted_version IS NULL OR attempted_version >= 1",
            name="ck_season_rules_failure_version_positive",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_season_rules_validation_failures_season_id",
        "season_rules_validation_failures",
        ["season_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_season_rules_validation_failures_season_id",
        table_name="season_rules_validation_failures",
    )
    op.drop_table("season_rules_validation_failures")
    op.drop_table("season_rules_provenance")
    op.drop_table("season_rules")

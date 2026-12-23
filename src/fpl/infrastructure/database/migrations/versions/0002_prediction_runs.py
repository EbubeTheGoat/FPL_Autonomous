"""Create prediction-run persistence tables.

Revision ID: 0002_prediction_runs
Revises: 0001_season_rules
Create Date: 2026-12-06 21:45:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision: str = "0002_prediction_runs"
down_revision: str | None = "0001_season_rules"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "prediction_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("target_gameweek_id", sa.Uuid(), nullable=False),
        sa.Column("model_version", sa.String(length=128), nullable=False),
        sa.Column("data_cutoff", sa.DateTime(timezone=True), nullable=False),
        sa.Column("prediction_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_snapshot_id", sa.Uuid(), nullable=True),
        sa.Column("data_provider", sa.String(length=128), nullable=True),
        sa.Column("snapshot_retrieved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snapshot_data_cutoff", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dataset_version", sa.String(length=256), nullable=True),
        sa.Column("data_quality", sa.String(length=32), nullable=True),
        sa.CheckConstraint(
            "data_snapshot_id IS NULL OR ("
            "data_provider IS NOT NULL AND "
            "snapshot_retrieved_at IS NOT NULL AND "
            "snapshot_data_cutoff IS NOT NULL AND "
            "dataset_version IS NOT NULL AND "
            "data_quality IS NOT NULL"
            ")",
            name="ck_prediction_runs_snapshot_complete",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_prediction_runs_target_gameweek_id",
        "prediction_runs",
        ["target_gameweek_id"],
        unique=False,
    )
    op.create_index(
        "ix_prediction_runs_prediction_timestamp",
        "prediction_runs",
        ["prediction_timestamp"],
        unique=False,
    )

    op.create_table(
        "player_predictions",
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("player_season_id", sa.Uuid(), nullable=False),
        sa.Column("gameweek_id", sa.Uuid(), nullable=False),
        sa.Column("predicted_points", sa.Float(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.CheckConstraint("position >= 0", name="ck_player_predictions_position"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["prediction_runs.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("run_id", "player_season_id"),
    )


def downgrade() -> None:
    op.drop_table("player_predictions")
    op.drop_index(
        "ix_prediction_runs_prediction_timestamp", table_name="prediction_runs"
    )
    op.drop_index("ix_prediction_runs_target_gameweek_id", table_name="prediction_runs")
    op.drop_table("prediction_runs")

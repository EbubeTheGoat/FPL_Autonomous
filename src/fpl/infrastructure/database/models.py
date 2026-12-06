"""SQLAlchemy models for versioned season-rules persistence.

The tables mirror the domain aggregate rather than reusing domain classes as
ORM entities. Rule values are stored as one JSON document because a rules
snapshot is always read and written whole; provenance stays relational so each
field's source is queryable and auditable.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for infrastructure-only persistence models."""


class SeasonRulesRow(Base):
    """One immutable season-rules version."""

    __tablename__ = "season_rules"
    __table_args__ = (
        CheckConstraint("version >= 1", name="ck_season_rules_version_positive"),
        CheckConstraint(
            "(provider IS NULL AND endpoint IS NULL AND retrieved_at IS NULL "
            "AND payload_version IS NULL) OR (provider IS NOT NULL AND "
            "endpoint IS NOT NULL AND retrieved_at IS NOT NULL)",
            name="ck_season_rules_source_complete",
        ),
        CheckConstraint(
            "effective_from IS NULL OR effective_until IS NULL OR "
            "effective_until > effective_from",
            name="ck_season_rules_effective_period",
        ),
    )

    season_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    rules: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(128))
    endpoint: Mapped[str | None] = mapped_column(String(512))
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payload_version: Mapped[str | None] = mapped_column(String(128))
    effective_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    change_summary: Mapped[list[str]] = mapped_column(JSON, nullable=False)

    provenance: Mapped[list[SeasonRulesProvenanceRow]] = relationship(
        back_populates="rules",
        cascade="all, delete-orphan",
        order_by="SeasonRulesProvenanceRow.position",
    )


class SeasonRulesProvenanceRow(Base):
    """The recorded source of one rule field within a snapshot."""

    __tablename__ = "season_rules_provenance"
    __table_args__ = (
        ForeignKeyConstraint(
            ["season_id", "version"],
            ["season_rules.season_id", "season_rules.version"],
            ondelete="CASCADE",
        ),
        CheckConstraint(
            "position >= 0",
            name="ck_season_rules_provenance_position",
        ),
    )

    season_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, primary_key=True)
    field: Mapped[str] = mapped_column(String(128), primary_key=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    rules: Mapped[SeasonRulesRow] = relationship(back_populates="provenance")


class SeasonRulesValidationFailureRow(Base):
    """An auditable record of a rejected rules retrieval."""

    __tablename__ = "season_rules_validation_failures"
    __table_args__ = (
        CheckConstraint(
            "attempted_version IS NULL OR attempted_version >= 1",
            name="ck_season_rules_failure_version_positive",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    season_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    provider: Mapped[str] = mapped_column(String(128), nullable=False)
    endpoint: Mapped[str] = mapped_column(String(512), nullable=False)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    payload_version: Mapped[str | None] = mapped_column(String(128))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    attempted_version: Mapped[int | None] = mapped_column(Integer)
    payload_fingerprint: Mapped[str | None] = mapped_column(String(128))


class PredictionRunRow(Base):
    """One immutable prediction run."""

    __tablename__ = "prediction_runs"
    __table_args__ = (
        CheckConstraint(
            "data_snapshot_id IS NULL OR ("
            "data_provider IS NOT NULL AND "
            "snapshot_retrieved_at IS NOT NULL AND "
            "snapshot_data_cutoff IS NOT NULL AND "
            "dataset_version IS NOT NULL AND "
            "data_quality IS NOT NULL"
            ")",
            name="ck_prediction_runs_snapshot_complete",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    target_gameweek_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    model_version: Mapped[str] = mapped_column(String(128), nullable=False)
    data_cutoff: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    prediction_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
    )
    data_snapshot_id: Mapped[UUID | None] = mapped_column(Uuid)
    data_provider: Mapped[str | None] = mapped_column(String(128))
    snapshot_retrieved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    snapshot_data_cutoff: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    dataset_version: Mapped[str | None] = mapped_column(String(256))
    data_quality: Mapped[str | None] = mapped_column(String(32))

    predictions: Mapped[list["PlayerPredictionRow"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="PlayerPredictionRow.position",
    )


class PlayerPredictionRow(Base):
    """One predicted points value within a prediction run."""

    __tablename__ = "player_predictions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["run_id"],
            ["prediction_runs.id"],
            ondelete="CASCADE",
        ),
        CheckConstraint("position >= 0", name="ck_player_predictions_position"),
    )

    run_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    player_season_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    gameweek_id: Mapped[UUID] = mapped_column(Uuid, nullable=False)
    predicted_points: Mapped[float] = mapped_column(Float, nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    run: Mapped[PredictionRunRow] = relationship(back_populates="predictions")

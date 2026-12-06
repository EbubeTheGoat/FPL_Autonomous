"""SQLAlchemy repositories for prediction runs."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from fpl.domain.data_quality import DataQuality
from fpl.domain.predictions import (
    ModelVersion,
    PlayerPrediction,
    PredictionRun,
    PredictionRunNotFound,
    PredictionRunVersionConflict,
)
from fpl.domain.provenance import DataSnapshot
from fpl.infrastructure.database.models import PlayerPredictionRow, PredictionRunRow


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _utc_optional(value: datetime | None) -> datetime | None:
    return None if value is None else _utc(value)


def _to_domain(row: PredictionRunRow) -> PredictionRun:
    snapshot: DataSnapshot | None = None
    if row.data_snapshot_id is not None:
        if (
            row.data_provider is None
            or row.snapshot_retrieved_at is None
            or row.snapshot_data_cutoff is None
            or row.dataset_version is None
            or row.data_quality is None
        ):
            raise ValueError("Stored prediction-run snapshot metadata is incomplete")
        snapshot = DataSnapshot(
            id=row.data_snapshot_id,
            provider=row.data_provider,
            retrieved_at=_utc(row.snapshot_retrieved_at),
            data_cutoff=_utc(row.snapshot_data_cutoff),
            dataset_version=row.dataset_version,
            quality=DataQuality(row.data_quality),
        )

    return PredictionRun(
        id=row.id,
        target_gameweek_id=row.target_gameweek_id,
        model_version=ModelVersion(row.model_version),
        data_cutoff=_utc(row.data_cutoff),
        prediction_timestamp=_utc(row.prediction_timestamp),
        predictions=tuple(
            PlayerPrediction(
                player_season_id=prediction.player_season_id,
                gameweek_id=prediction.gameweek_id,
                predicted_points=prediction.predicted_points,
            )
            for prediction in row.predictions
        ),
        data_snapshot=snapshot,
    )


class SqlAlchemyPredictionRunRepository:
    """Persist immutable prediction runs through a session."""

    def __init__(self, session: Session) -> None:
        if not isinstance(session, Session):
            raise TypeError("session must be a SQLAlchemy Session")
        self._session = session

    def get(self, run_id: UUID) -> PredictionRun:
        row = self._session.get(
            PredictionRunRow,
            run_id,
            options=[selectinload(PredictionRunRow.predictions)],
        )
        if row is None:
            raise PredictionRunNotFound(f"PredictionRun {run_id} is not stored")
        return _to_domain(row)

    def latest_for_gameweek(self, target_gameweek_id: UUID) -> PredictionRun:
        row = self._session.scalars(
            select(PredictionRunRow)
            .where(PredictionRunRow.target_gameweek_id == target_gameweek_id)
            .order_by(
                PredictionRunRow.prediction_timestamp.desc(), PredictionRunRow.id.desc()
            )
            .limit(1)
            .options(selectinload(PredictionRunRow.predictions))
        ).first()
        if row is None:
            raise PredictionRunNotFound(
                f"No PredictionRun is stored for gameweek {target_gameweek_id}"
            )
        return _to_domain(row)

    def list_for_gameweek(self, target_gameweek_id: UUID) -> tuple[PredictionRun, ...]:
        rows = self._session.scalars(
            select(PredictionRunRow)
            .where(PredictionRunRow.target_gameweek_id == target_gameweek_id)
            .order_by(PredictionRunRow.prediction_timestamp, PredictionRunRow.id)
            .options(selectinload(PredictionRunRow.predictions))
        ).all()
        return tuple(_to_domain(row) for row in rows)

    def add(self, run: PredictionRun) -> None:
        if not isinstance(run, PredictionRun):
            raise TypeError("run must be a PredictionRun value")

        existing = self._session.get(PredictionRunRow, run.id)
        if existing is not None:
            raise PredictionRunVersionConflict(
                f"PredictionRun {run.id} is already stored"
            )

        snapshot = run.data_snapshot
        row = PredictionRunRow(
            id=run.id,
            target_gameweek_id=run.target_gameweek_id,
            model_version=run.model_version.identifier,
            data_cutoff=run.data_cutoff,
            prediction_timestamp=run.prediction_timestamp,
            data_snapshot_id=None if snapshot is None else snapshot.id,
            data_provider=None if snapshot is None else snapshot.provider,
            snapshot_retrieved_at=None if snapshot is None else snapshot.retrieved_at,
            snapshot_data_cutoff=None if snapshot is None else snapshot.data_cutoff,
            dataset_version=None if snapshot is None else snapshot.dataset_version,
            data_quality=None if snapshot is None else snapshot.quality.value,
        )
        row.predictions = [
            PlayerPredictionRow(
                run_id=run.id,
                player_season_id=prediction.player_season_id,
                gameweek_id=prediction.gameweek_id,
                predicted_points=prediction.predicted_points,
                position=position,
            )
            for position, prediction in enumerate(run.predictions)
        ]
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise PredictionRunVersionConflict(
                f"PredictionRun {run.id} could not be appended"
            ) from exc

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from fpl.domain.data_quality import DataQuality
from fpl.domain.predictions import (
    InvalidPrediction,
    ModelVersion,
    PlayerPrediction,
    PredictionRun,
)
from fpl.domain.provenance import DataSnapshot


def make_snapshot(
    *,
    cutoff: datetime | None = None,
    quality: DataQuality = DataQuality.CONFIRMED,
) -> DataSnapshot:
    return DataSnapshot(
        id=uuid4(),
        provider="official-fpl",
        retrieved_at=datetime(2026, 8, 15, 10, 5, tzinfo=UTC),
        data_cutoff=cutoff or datetime(2026, 8, 15, 10, 0, tzinfo=UTC),
        dataset_version="2026-27.1",
        quality=quality,
    )


def make_run(
    *,
    snapshot: DataSnapshot | None = None,
    cutoff: datetime | None = None,
) -> PredictionRun:
    gameweek_id = uuid4()
    return PredictionRun(
        id=uuid4(),
        target_gameweek_id=gameweek_id,
        model_version=ModelVersion("xgboost-v1"),
        data_cutoff=cutoff or datetime(2026, 8, 15, 10, 0, tzinfo=UTC),
        prediction_timestamp=datetime(2026, 8, 15, 10, 5, tzinfo=UTC),
        predictions=(
            PlayerPrediction(
                player_season_id=uuid4(),
                gameweek_id=gameweek_id,
                predicted_points=4.5,
            ),
        ),
        data_snapshot=snapshot,
    )


def test_run_preserves_the_snapshot_used_for_its_predictions() -> None:
    snapshot = make_snapshot()

    run = make_run(snapshot=snapshot)

    assert run.data_snapshot is snapshot


def test_run_accepts_a_stale_snapshot() -> None:
    snapshot = make_snapshot(quality=DataQuality.STALE)

    run = make_run(snapshot=snapshot)
    stored = run.data_snapshot

    assert stored is snapshot
    assert stored is not None
    assert stored.quality is DataQuality.STALE


def test_run_rejects_a_snapshot_with_a_different_cutoff() -> None:
    snapshot = make_snapshot(cutoff=datetime(2026, 8, 15, 9, 0, tzinfo=UTC))

    with pytest.raises(InvalidPrediction):
        make_run(snapshot=snapshot)

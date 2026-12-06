"""Application workflow for storing completed prediction runs."""

from __future__ import annotations

from fpl.application.ports.unit_of_work import PredictionRunUnitOfWork
from fpl.domain.predictions import PredictionRun


def store_prediction_run(
    run: PredictionRun,
    unit_of_work: PredictionRunUnitOfWork,
) -> PredictionRun:
    """Append a completed prediction run as an immutable history record."""
    if not isinstance(run, PredictionRun):
        raise TypeError("run must be a PredictionRun value")

    with unit_of_work:
        unit_of_work.prediction_runs.add(run)
        unit_of_work.commit()
    return run

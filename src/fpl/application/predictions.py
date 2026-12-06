"""Application workflow for assembling a validated :class:`PredictionRun`.

The model adapter and its feature schema are not approved yet, so this workflow
starts from predictions the model has already produced. It enforces the
application-level guarantees the domain cannot:

* A completed run must carry a :class:`DataSnapshot`; provenance is never
  optional in production even though the published aggregate keeps it optional
  for compatibility.
* The player data used for the run must satisfy the operation's explicit
  freshness policy. A stale or missing snapshot stops the run.
* Predictions must cover exactly the eligible player seasons.

Persistence is deliberately excluded: the prediction repository and its schema
are a separate, not-yet-approved decision. This workflow returns the immutable
run; the caller decides how to store it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from datetime import datetime
from uuid import UUID

from fpl.application.freshness import require_fresh_data
from fpl.domain.freshness import DataCategory, FreshnessPolicy
from fpl.domain.predictions import ModelVersion, PlayerPrediction, PredictionRun
from fpl.domain.provenance import DataSnapshot


class PredictionGenerationError(Exception):
    """Base class for prediction-generation input and coverage violations."""


class MissingPredictionSnapshot(PredictionGenerationError):
    """Raised when a completed run would be created without data provenance."""


class InvalidPredictionGenerationInput(PredictionGenerationError):
    """Raised when prediction-generation inputs are malformed or ambiguous."""


class IncompletePredictionCoverage(PredictionGenerationError):
    """Raised when predictions do not match the eligible player seasons."""

    def __init__(
        self,
        missing: tuple[UUID, ...],
        unexpected: tuple[UUID, ...],
    ) -> None:
        self.missing = missing
        self.unexpected = unexpected
        details = " ".join(
            part
            for part in (
                f"missing {len(missing)}" if missing else "",
                f"unexpected {len(unexpected)}" if unexpected else "",
            )
            if part
        )
        super().__init__(
            f"Prediction coverage does not match the eligible players ({details})"
        )


def _supporting_snapshots(
    supporting_snapshots: Mapping[DataCategory, DataSnapshot | None] | None,
) -> dict[DataCategory, DataSnapshot | None]:
    if supporting_snapshots is None:
        return {}
    if not isinstance(supporting_snapshots, Mapping):
        raise InvalidPredictionGenerationInput(
            "supporting_snapshots must be a category-to-snapshot mapping"
        )

    snapshots = dict(supporting_snapshots)
    for category, snapshot in snapshots.items():
        if not isinstance(category, DataCategory):
            raise InvalidPredictionGenerationInput(
                "supporting snapshot keys must be DataCategory values"
            )
        if snapshot is not None and not isinstance(snapshot, DataSnapshot):
            raise InvalidPredictionGenerationInput(
                f"The supporting snapshot for {category.value} must be a "
                "DataSnapshot value or None"
            )
    if DataCategory.PLAYER_DATA in snapshots:
        raise InvalidPredictionGenerationInput(
            "Pass the player-data snapshot as data_snapshot, not as a "
            "supporting snapshot"
        )
    return snapshots


def _eligible_player_season_ids(values: Iterable[UUID]) -> set[UUID]:
    try:
        eligible = set(values)
    except TypeError as exc:
        raise InvalidPredictionGenerationInput(
            "eligible_player_season_ids must be an iterable of UUID values"
        ) from exc

    for identifier in eligible:
        if not isinstance(identifier, UUID):
            raise InvalidPredictionGenerationInput(
                "eligible_player_season_ids must contain UUID values"
            )
    return eligible


def create_prediction_run(
    *,
    run_id: UUID,
    target_gameweek_id: UUID,
    model_version: ModelVersion,
    predictions: Iterable[PlayerPrediction],
    eligible_player_season_ids: Iterable[UUID],
    data_snapshot: DataSnapshot | None,
    supporting_snapshots: Mapping[DataCategory, DataSnapshot | None] | None = None,
    freshness_policy: FreshnessPolicy,
    data_cutoff: datetime,
    prediction_timestamp: datetime,
    now: datetime,
) -> PredictionRun:
    """Validate model output and assemble an immutable prediction run.

    The run's own snapshot is treated as the player-data source. Other
    categories the freshness policy requires, such as season rules, must be
    supplied through ``supporting_snapshots``; an absent entry counts as
    missing and stops the run.
    """
    if data_snapshot is None:
        raise MissingPredictionSnapshot(
            "A completed prediction run must record the data snapshot it used"
        )
    if not isinstance(data_snapshot, DataSnapshot):
        raise InvalidPredictionGenerationInput(
            "data_snapshot must be a DataSnapshot value"
        )

    supporting = _supporting_snapshots(supporting_snapshots)
    freshness_inputs: dict[DataCategory, DataSnapshot | None] = dict(supporting)
    freshness_inputs[DataCategory.PLAYER_DATA] = data_snapshot
    require_fresh_data(freshness_policy, freshness_inputs, now=now)

    try:
        prepared_predictions = tuple(predictions)
    except TypeError as exc:
        raise InvalidPredictionGenerationInput(
            "predictions must be an iterable of PlayerPrediction values"
        ) from exc

    for prediction in prepared_predictions:
        if not isinstance(prediction, PlayerPrediction):
            raise InvalidPredictionGenerationInput(
                "predictions must contain PlayerPrediction values"
            )
        if not isinstance(prediction.player_season_id, UUID):
            raise InvalidPredictionGenerationInput(
                "A prediction's player_season_id must be a UUID value"
            )

    eligible = _eligible_player_season_ids(eligible_player_season_ids)
    predicted = {prediction.player_season_id for prediction in prepared_predictions}
    missing = tuple(sorted(eligible - predicted, key=str))
    unexpected = tuple(sorted(predicted - eligible, key=str))
    if missing or unexpected:
        raise IncompletePredictionCoverage(
            missing=missing,
            unexpected=unexpected,
        )

    return PredictionRun(
        id=run_id,
        target_gameweek_id=target_gameweek_id,
        model_version=model_version,
        data_cutoff=data_cutoff,
        prediction_timestamp=prediction_timestamp,
        predictions=prepared_predictions,
        data_snapshot=data_snapshot,
    )

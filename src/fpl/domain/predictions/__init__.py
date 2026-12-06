"""Prediction domain model.

A :class:`PredictionRun` is a complete, immutable batch of player-point
predictions. The XGBoost model predicts the next gameweek only; this model
does not represent multi-gameweek future horizons.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import isfinite
from uuid import UUID

from fpl.domain.errors import DomainError
from fpl.domain.football_data import PlayerSeason
from fpl.domain.provenance import DataSnapshot


class PredictionError(DomainError):
    """Base class for prediction domain-rule violations."""


class InvalidModelVersion(PredictionError):
    """Raised when a prediction model version is not identifiable."""


class InvalidPrediction(PredictionError):
    """Raised when a prediction is inconsistent or invalid."""


class IncompletePredictionRun(PredictionError):
    """Raised when an incomplete prediction run would be published."""


class PredictionRunNotFound(PredictionError):
    """Raised when a stored prediction run cannot be found."""


class PredictionRunVersionConflict(PredictionError):
    """Raised when a prediction run would overwrite existing history."""


@dataclass(frozen=True)
class ModelVersion:
    """Identifies the prediction model used to generate predictions."""

    identifier: str

    def __post_init__(self) -> None:
        if not self.identifier.strip():
            raise InvalidModelVersion("Model version identifier must not be empty")


@dataclass(frozen=True)
class PlayerPrediction:
    """Predicted points for one player season in one target gameweek."""

    player_season_id: UUID
    gameweek_id: UUID
    predicted_points: float

    def __post_init__(self) -> None:
        if not isfinite(self.predicted_points):
            raise InvalidPrediction("Predicted points must be a finite number")

    def resolve_player_id(self, player_season: PlayerSeason) -> UUID:
        """Derive player identity through the referenced player season."""
        if player_season.id != self.player_season_id:
            raise InvalidPrediction(
                "Player season does not match the prediction's player season"
            )
        return player_season.player_id


@dataclass(frozen=True)
class PredictionRun:
    """A complete, immutable batch of predictions for one gameweek."""

    id: UUID
    target_gameweek_id: UUID
    model_version: ModelVersion
    data_cutoff: datetime
    prediction_timestamp: datetime
    predictions: tuple[PlayerPrediction, ...]
    data_snapshot: DataSnapshot | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "predictions", tuple(self.predictions))

        if (
            self.data_snapshot is not None
            and self.data_snapshot.data_cutoff != self.data_cutoff
        ):
            raise InvalidPrediction(
                "The snapshot cutoff must match the prediction run cutoff"
            )

        if not self.predictions:
            raise IncompletePredictionRun(
                "A completed prediction run must contain predictions"
            )

        seen_player_seasons: set[UUID] = set()
        for prediction in self.predictions:
            if prediction.gameweek_id != self.target_gameweek_id:
                raise InvalidPrediction(
                    "All predictions must target the run's gameweek"
                )
            if prediction.player_season_id in seen_player_seasons:
                raise InvalidPrediction(
                    "A player season may appear only once in a prediction run"
                )
            seen_player_seasons.add(prediction.player_season_id)

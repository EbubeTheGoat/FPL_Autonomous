"""Application port for the approved XGBoost prediction model.

The application and domain layers depend on this port only; the XGBoost runtime
lives in the infrastructure adapter. The contract is recorded in
``docs/DECISIONS/003-prediction-model-adapter-contract.md``.

Feature assembly (how each value is derived) is deliberately outside this port.
Callers supply a complete, ordered feature matrix for the target gameweek.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Protocol
from uuid import UUID

from fpl.domain.predictions import ModelVersion, PlayerPrediction

# Largest finite IEEE-754 binary32 value. XGBoost's DMatrix stores float32, so a
# larger input would silently overflow to infinity.
_FLOAT32_MAX = 3.4028234663852886e38


class PredictionModelError(Exception):
    """Base class for prediction-model boundary failures."""


class ModelArtifactUnavailable(PredictionModelError):
    """Raised when the configured model artifact cannot be found or read."""


class InvalidModelArtifact(PredictionModelError):
    """Raised when the model artifact is corrupt or not usable for inference."""


class FeatureSchemaMismatch(PredictionModelError):
    """Raised when supplied features do not match the model's feature schema."""


class InvalidPredictionFeatures(PredictionModelError):
    """Raised when feature rows or feature names are malformed."""


class InferenceFailure(PredictionModelError):
    """Raised when the model runtime rejects or fails an inference request."""


class InvalidModelOutput(PredictionModelError):
    """Raised when model output is malformed or not finite."""


@dataclass(frozen=True)
class PlayerSeasonFeatureRow:
    """Model-ready feature values for one player season."""

    player_season_id: UUID
    values: tuple[float, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.player_season_id, UUID):
            raise InvalidPredictionFeatures(
                "A feature row's player_season_id must be a UUID value"
            )
        try:
            values = tuple(self.values)
        except TypeError as exc:
            raise InvalidPredictionFeatures(
                "Feature values must be an iterable of numbers"
            ) from exc

        for value in values:
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise InvalidPredictionFeatures(
                    "Feature values must be integers or floats, not booleans or text"
                )
            number = float(value)
            if not isfinite(number):
                raise InvalidPredictionFeatures("Feature values must be finite")
            if abs(number) > _FLOAT32_MAX:
                raise InvalidPredictionFeatures(
                    "Feature values must be representable as float32"
                )

        object.__setattr__(self, "values", tuple(float(value) for value in values))


@dataclass(frozen=True)
class PredictionRequest:
    """A complete model-ready feature matrix for one target gameweek."""

    target_gameweek_id: UUID
    feature_names: tuple[str, ...]
    rows: tuple[PlayerSeasonFeatureRow, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.target_gameweek_id, UUID):
            raise InvalidPredictionFeatures(
                "The target gameweek id must be a UUID value"
            )
        if isinstance(self.feature_names, str):
            raise InvalidPredictionFeatures(
                "feature_names must be an ordered sequence of names, not a string"
            )
        try:
            names = tuple(self.feature_names)
        except TypeError as exc:
            raise InvalidPredictionFeatures(
                "feature_names must be an ordered sequence of names"
            ) from exc

        if not names:
            raise InvalidPredictionFeatures("feature_names must not be empty")
        if any(not isinstance(name, str) or not name.strip() for name in names):
            raise InvalidPredictionFeatures("Feature names must be non-blank strings")
        if len(set(names)) != len(names):
            raise InvalidPredictionFeatures("Feature names must be unique")

        try:
            rows = tuple(self.rows)
        except TypeError as exc:
            raise InvalidPredictionFeatures(
                "rows must be an iterable of feature rows"
            ) from exc

        seen: set[UUID] = set()
        for row in rows:
            if not isinstance(row, PlayerSeasonFeatureRow):
                raise InvalidPredictionFeatures(
                    "rows must contain PlayerSeasonFeatureRow values"
                )
            if len(row.values) != len(names):
                raise FeatureSchemaMismatch(
                    "Every feature row must supply one value per feature name"
                )
            if row.player_season_id in seen:
                raise InvalidPredictionFeatures(
                    "A player season may appear only once in a feature batch"
                )
            seen.add(row.player_season_id)

        object.__setattr__(self, "feature_names", names)
        object.__setattr__(self, "rows", rows)


@dataclass(frozen=True)
class PredictionResult:
    """Model output for one feature batch."""

    model_version: ModelVersion
    predictions: tuple[PlayerPrediction, ...]

    def __post_init__(self) -> None:
        if not isinstance(self.model_version, ModelVersion):
            raise InvalidModelOutput("model_version must be a ModelVersion value")
        try:
            predictions = tuple(self.predictions)
        except TypeError as exc:
            raise InvalidModelOutput(
                "predictions must be an iterable of PlayerPrediction values"
            ) from exc

        seen: set[UUID] = set()
        for prediction in predictions:
            if not isinstance(prediction, PlayerPrediction):
                raise InvalidModelOutput(
                    "predictions must contain PlayerPrediction values"
                )
            if prediction.player_season_id in seen:
                raise InvalidModelOutput(
                    "A player season may appear only once in a prediction result"
                )
            seen.add(prediction.player_season_id)

        object.__setattr__(self, "predictions", predictions)


class PredictionModel(Protocol):
    """The boundary the application uses to obtain model predictions."""

    @property
    def model_version(self) -> ModelVersion:
        """Return the identity of the loaded model."""
        ...

    @property
    def feature_names(self) -> tuple[str, ...]:
        """Return the ordered feature schema the model expects."""
        ...

    def predict(self, request: PredictionRequest) -> PredictionResult:
        """Return one finite, unrounded prediction per supplied player season."""
        ...

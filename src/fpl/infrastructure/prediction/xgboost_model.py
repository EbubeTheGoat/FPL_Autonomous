"""XGBoost implementation of the prediction-model application port.

The adapter is the only place that imports the XGBoost runtime. It loads the
configured artifact once, validates its ordered feature schema and performs
inference over a caller-supplied complete feature matrix.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Mapping
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any

import xgboost

from fpl.application.ports.prediction_model import (
    FeatureSchemaMismatch,
    InferenceFailure,
    InvalidModelArtifact,
    InvalidModelOutput,
    InvalidPredictionFeatures,
    ModelArtifactUnavailable,
    PredictionModelError,
    PredictionRequest,
    PredictionResult,
)
from fpl.domain.predictions import ModelVersion, PlayerPrediction

MODEL_PATH_ENV = "FPL_PREDICTION_MODEL_PATH"


class ModelConfigurationError(PredictionModelError):
    """Raised when the model artifact configuration is missing or invalid."""


@dataclass(frozen=True)
class XGBoostModelConfiguration:
    """The configurable location of the approved model artifact."""

    artifact_path: Path

    def __post_init__(self) -> None:
        if not isinstance(self.artifact_path, Path):
            raise ModelConfigurationError("artifact_path must be a pathlib.Path value")
        if not str(self.artifact_path).strip():
            raise ModelConfigurationError("artifact_path must not be blank")

    @classmethod
    def from_environment(
        cls,
        environ: Mapping[str, str] | None = None,
    ) -> XGBoostModelConfiguration:
        """Read the required artifact path from the process environment."""
        source = os.environ if environ is None else environ
        value = source.get(MODEL_PATH_ENV)
        if value is None or not value.strip():
            raise ModelConfigurationError(
                f"{MODEL_PATH_ENV} must be set to the prediction model artifact path"
            )
        return cls(artifact_path=Path(value.strip()))


class XGBoostPredictionModel:
    """A loaded, immutable XGBoost model ready for next-gameweek inference."""

    def __init__(
        self,
        *,
        booster: Any,
        feature_names: tuple[str, ...],
        model_version: ModelVersion,
    ) -> None:
        self._booster = booster
        self._feature_names = feature_names
        self._model_version = model_version

    @property
    def model_version(self) -> ModelVersion:
        """Return the identity of the loaded model."""
        return self._model_version

    @property
    def feature_names(self) -> tuple[str, ...]:
        """Return the ordered feature schema embedded in the artifact."""
        return self._feature_names

    @classmethod
    def load(cls, configuration: XGBoostModelConfiguration) -> XGBoostPredictionModel:
        """Load and validate the configured artifact exactly once."""
        if not isinstance(configuration, XGBoostModelConfiguration):
            raise ModelConfigurationError(
                "configuration must be an XGBoostModelConfiguration value"
            )

        path = configuration.artifact_path
        try:
            payload = path.read_bytes()
        except FileNotFoundError as exc:
            raise ModelArtifactUnavailable(
                f"Prediction model artifact was not found: {path}"
            ) from exc
        except OSError as exc:
            raise ModelArtifactUnavailable(
                f"Prediction model artifact could not be read: {path}"
            ) from exc

        digest = hashlib.sha256(payload).hexdigest()
        if not payload:
            # XGBoost 3.2 aborts the process on an empty bytearray, so reject it
            # before handing the payload to the runtime.
            raise InvalidModelArtifact(f"Prediction model artifact is empty: {path}")
        booster = xgboost.Booster()
        try:
            booster.load_model(bytearray(payload))
        except Exception as exc:
            raise InvalidModelArtifact(
                f"Prediction model artifact is not a valid model: {path}"
            ) from exc

        names = tuple(booster.feature_names or ())
        if not names:
            raise InvalidModelArtifact(
                "Prediction model artifact must declare ordered feature names"
            )
        if len(names) != booster.num_features():
            raise InvalidModelArtifact(
                "Prediction model artifact feature names do not match its feature count"
            )
        if len(set(names)) != len(names):
            raise InvalidModelArtifact(
                "Prediction model artifact feature names must be unique"
            )

        return cls(
            booster=booster,
            feature_names=names,
            model_version=ModelVersion(f"xgboost-sha256:{digest[:12]}"),
        )

    def predict(self, request: PredictionRequest) -> PredictionResult:
        """Return one raw, unrounded XGBoost prediction per supplied row."""
        if not isinstance(request, PredictionRequest):
            raise InvalidPredictionFeatures("request must be a PredictionRequest value")
        if request.feature_names != self._feature_names:
            raise FeatureSchemaMismatch(
                self._describe_schema_mismatch(request.feature_names)
            )
        if not request.rows:
            return PredictionResult(
                model_version=self._model_version,
                predictions=(),
            )

        matrix = xgboost.DMatrix(
            [list(row.values) for row in request.rows],
            feature_names=list(self._feature_names),
        )
        try:
            raw_values = self._booster.predict(matrix)
        except Exception as exc:
            raise InferenceFailure("XGBoost inference failed") from exc

        values = [float(value) for value in raw_values]
        if len(values) != len(request.rows):
            raise InvalidModelOutput(
                "XGBoost returned a different number of predictions than feature rows"
            )

        predictions: list[PlayerPrediction] = []
        for row, value in zip(request.rows, values, strict=True):
            if not isfinite(value):
                raise InvalidModelOutput("XGBoost returned a non-finite prediction")
            predictions.append(
                PlayerPrediction(
                    player_season_id=row.player_season_id,
                    gameweek_id=request.target_gameweek_id,
                    predicted_points=value,
                )
            )
        return PredictionResult(
            model_version=self._model_version,
            predictions=tuple(predictions),
        )

    def _describe_schema_mismatch(self, supplied: tuple[str, ...]) -> str:
        expected = set(self._feature_names)
        received = set(supplied)
        missing = expected - received
        unexpected = received - expected
        if missing or unexpected:
            return (
                "Feature schema mismatch: "
                f"missing {len(missing)} feature(s) and "
                f"unexpected {len(unexpected)} feature(s)"
            )
        return (
            "Feature schema mismatch: feature names are in a different order "
            "than the model artifact"
        )

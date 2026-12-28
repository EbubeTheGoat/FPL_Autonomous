"""Train and save the prototype XGBoost artifact.

The saved booster is intentionally compatible with the production
:class:`~fpl.infrastructure.prediction.xgboost_model.XGBoostPredictionModel`
adapter: an XGBoost JSON artifact with ordered feature names. A sidecar JSON
file records the one-hot schema so live inference can rebuild the exact same
feature matrix without guessing club names.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid5

import pandas as pd

from fpl.prototype.features import FeatureSchema, feature_names, ordered_feature_frame

_PREDICTION_NAMESPACE = UUID("d0b6f0c2-6f4f-4b1f-9c65-8f9b0e2c1a77")

DEFAULT_PARAMS: dict[str, Any] = {
    "objective": "reg:squarederror",
    "max_depth": 3,
    "n_estimators": 100,
    "learning_rate": 0.1,
    "random_state": 42,
    "n_jobs": -1,
    "tree_method": "hist",
}


class ModelTrainingError(Exception):
    """Raised when the prototype model cannot be trained or described."""


@dataclass(frozen=True)
class TrainingResult:
    """The observable result of one training run."""

    artifact_path: Path
    metadata_path: Path
    row_count: int
    feature_count: int


def metadata_path_for(artifact_path: Path) -> Path:
    """Return the sidecar metadata path for an artifact path."""
    return artifact_path.with_suffix(".meta.json")


def _require_xgboost() -> Any:
    try:
        import xgboost
    except ImportError as exc:
        raise ModelTrainingError(
            "xgboost is required to train the prototype model"
        ) from exc
    return xgboost


def _train_booster(
    xgboost: Any,
    merged_params: dict[str, Any],
    matrix: pd.DataFrame,
    target: pd.Series,
) -> Any:
    """Train via XGBoost's native API.

    Deliberately avoids ``XGBRegressor``: the sklearn wrapper requires
    scikit-learn to be installed, which is not a declared dependency and
    broke training in clean environments (CI). The sklearn-style parameter
    names accepted by :func:`train_and_save` are translated here; the
    recorded metadata keeps the original parameter names.
    """
    params = dict(merged_params)
    n_estimators = params.pop("n_estimators", 100)
    if (
        isinstance(n_estimators, bool)
        or not isinstance(n_estimators, int)
        or n_estimators <= 0
    ):
        raise ModelTrainingError("n_estimators must be a positive integer")
    if "random_state" in params:
        params["seed"] = params.pop("random_state")
    if "n_jobs" in params:
        params["nthread"] = params.pop("n_jobs")
    dtrain = xgboost.DMatrix(matrix, label=target.astype("float64"))
    return xgboost.train(params, dtrain, num_boost_round=n_estimators)


def train_and_save(
    frame: pd.DataFrame,
    schema: FeatureSchema,
    artifact_path: str | Path,
    *,
    params: dict[str, Any] | None = None,
) -> TrainingResult:
    """Fit an XGBoost regressor and save it with its feature schema."""
    if not isinstance(frame, pd.DataFrame):
        raise ModelTrainingError("frame must be a pandas DataFrame")
    if frame.empty:
        raise ModelTrainingError("training frame is empty")
    if "total_points" not in frame.columns:
        raise ModelTrainingError("training frame is missing the total_points target")

    names = list(feature_names(schema))
    missing = [name for name in names if name not in frame.columns]
    if missing:
        raise ModelTrainingError(
            "training frame is missing feature column(s): " + ", ".join(missing)
        )

    matrix = ordered_feature_frame(frame, schema)
    target = cast(pd.Series, pd.to_numeric(frame["total_points"], errors="coerce"))
    if target.isna().any():
        raise ModelTrainingError("training frame contains a missing total_points")
    if target.empty:
        raise ModelTrainingError("training frame is empty")

    xgboost = _require_xgboost()
    merged_params = dict(DEFAULT_PARAMS)
    if params is not None:
        merged_params.update(params)
    booster = _train_booster(xgboost, merged_params, matrix, target)

    path = Path(artifact_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    booster.save_model(str(path))

    metadata = {
        "schema": {
            "teams": list(schema.teams),
            "positions": list(schema.positions),
            "was_home_values": list(schema.was_home_values),
        },
        "feature_names": names,
        "params": {key: value for key, value in merged_params.items()},
        "row_count": int(len(matrix)),
        "feature_count": len(names),
        "trained_at": datetime.now(UTC).isoformat(),
    }
    metadata_path = metadata_path_for(path)
    metadata_path.write_text(
        json.dumps(metadata, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return TrainingResult(
        artifact_path=path,
        metadata_path=metadata_path,
        row_count=int(len(matrix)),
        feature_count=len(names),
    )


def load_feature_schema(artifact_path: str | Path) -> FeatureSchema:
    """Load the one-hot schema stored next to a saved artifact."""
    path = metadata_path_for(Path(artifact_path))
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ModelTrainingError(f"model metadata was not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ModelTrainingError(f"model metadata is not valid JSON: {path}") from exc
    except OSError as exc:
        raise ModelTrainingError(f"model metadata could not be read: {path}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("schema"), dict):
        raise ModelTrainingError("model metadata must contain a schema object")
    schema_payload = payload["schema"]
    try:
        teams = tuple(schema_payload["teams"])
        positions = tuple(schema_payload["positions"])
        was_home_values = tuple(schema_payload["was_home_values"])
    except (KeyError, TypeError) as exc:
        raise ModelTrainingError(
            "model metadata schema is missing required keys"
        ) from exc
    if tuple(was_home_values) != (False, True):
        raise ModelTrainingError("model metadata was_home_values must be [false, true]")
    try:
        return FeatureSchema(
            teams=teams,
            positions=positions,
            was_home_values=(bool(was_home_values[0]), bool(was_home_values[1])),
        )
    except ValueError as exc:
        raise ModelTrainingError(f"model metadata schema is invalid: {exc}") from exc


def predict_frame(
    artifact_path: str | Path,
    frame: pd.DataFrame,
    schema: FeatureSchema,
) -> pd.Series:
    """Return one prediction per row, reusing the production model adapter.

    The returned series is indexed like ``frame`` so callers can attach the
    predictions without relying on row order. A schema mismatch is rejected
    before inference so the adapter never sees a differently ordered matrix.

    For backward compatibility, if the saved artifact was trained before
    opponent-context features existed, the frame is projected down to the
    artifact's feature list (context columns are ignored rather than failing).
    """
    from fpl.application.ports.prediction_model import (
        PlayerSeasonFeatureRow,
        PredictionRequest,
    )
    from fpl.infrastructure.prediction.xgboost_model import (
        XGBoostModelConfiguration,
        XGBoostPredictionModel,
    )

    names = feature_names(schema)
    model = XGBoostPredictionModel.load(
        XGBoostModelConfiguration(artifact_path=Path(artifact_path))
    )
    if model.feature_names != names:
        # Backward compat: allow older artifacts that lack context features.
        legacy_names = feature_names(schema, include_context=False)
        if model.feature_names == legacy_names:
            names = legacy_names
        else:
            raise ModelTrainingError(
                "prediction frame schema does not match the model artifact schema"
            )

    matrix = frame.loc[:, list(names)].fillna(0.0).astype("float64")
    rows = tuple(
        PlayerSeasonFeatureRow(
            player_season_id=uuid5(_PREDICTION_NAMESPACE, str(position)),
            values=tuple(float(value) for value in matrix.iloc[position].tolist()),
        )
        for position in range(len(matrix))
    )
    request = PredictionRequest(
        target_gameweek_id=uuid5(_PREDICTION_NAMESPACE, "target"),
        feature_names=names,
        rows=rows,
    )
    result = model.predict(request)
    if len(result.predictions) != len(frame):
        raise ModelTrainingError(
            "model returned a different number of predictions than rows"
        )
    return pd.Series(
        [prediction.predicted_points for prediction in result.predictions],
        index=frame.index,
        name="predicted_points",
    )

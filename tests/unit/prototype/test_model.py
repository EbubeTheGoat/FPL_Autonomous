from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from fpl.infrastructure.prediction.xgboost_model import (
    XGBoostModelConfiguration,
    XGBoostPredictionModel,
)
from fpl.prototype.features import FeatureSchema, feature_names
from fpl.prototype.model import (
    ModelTrainingError,
    load_feature_schema,
    predict_frame,
    train_and_save,
)

SCHEMA = FeatureSchema(
    teams=("Arsenal", "Chelsea"),
    positions=("DEF", "FWD", "GK", "MID"),
    was_home_values=(False, True),
)


def _training_frame() -> pd.DataFrame:
    names = feature_names(SCHEMA)
    rows = []
    for index in range(40):
        row = {name: float(index % 5) for name in names}
        row["total_points"] = float(index % 7)
        rows.append(row)
    return pd.DataFrame(rows)


def test_train_and_save_writes_a_loadable_artifact_and_schema(tmp_path: Path) -> None:
    artifact = tmp_path / "model.json"
    result = train_and_save(
        _training_frame(),
        SCHEMA,
        artifact,
        params={"n_estimators": 5, "max_depth": 2, "learning_rate": 0.1},
    )

    assert artifact.is_file()
    assert result.row_count == 40
    assert result.feature_count == len(feature_names(SCHEMA))

    model = XGBoostPredictionModel.load(
        XGBoostModelConfiguration(artifact_path=artifact)
    )
    assert model.feature_names == feature_names(SCHEMA)

    schema = load_feature_schema(artifact)
    assert schema == SCHEMA


def test_train_and_save_rejects_an_empty_frame(tmp_path: Path) -> None:
    with pytest.raises(ModelTrainingError, match="empty"):
        train_and_save(
            _training_frame().iloc[0:0],
            SCHEMA,
            tmp_path / "model.json",
        )


def test_train_and_save_rejects_missing_target(tmp_path: Path) -> None:
    frame = _training_frame().drop(columns=["total_points"])
    with pytest.raises(ModelTrainingError, match="total_points"):
        train_and_save(frame, SCHEMA, tmp_path / "model.json")


def test_train_and_save_rejects_invalid_n_estimators(tmp_path: Path) -> None:
    with pytest.raises(ModelTrainingError, match="n_estimators"):
        train_and_save(
            _training_frame(),
            SCHEMA,
            tmp_path / "model.json",
            params={"n_estimators": 0},
        )


def test_train_and_save_rejects_missing_feature_columns(tmp_path: Path) -> None:
    frame = _training_frame().drop(columns=["total_points_l1"])
    with pytest.raises(ModelTrainingError, match="total_points_l1"):
        train_and_save(frame, SCHEMA, tmp_path / "model.json")


def test_load_feature_schema_rejects_a_missing_sidecar(tmp_path: Path) -> None:
    with pytest.raises(ModelTrainingError, match="metadata"):
        load_feature_schema(tmp_path / "absent.json")


def test_predict_frame_returns_one_finite_prediction_per_row(tmp_path: Path) -> None:
    artifact = tmp_path / "model.json"
    frame = _training_frame()
    train_and_save(
        frame,
        SCHEMA,
        artifact,
        params={"n_estimators": 5, "max_depth": 2, "learning_rate": 0.1},
    )

    predictions = predict_frame(artifact, frame, SCHEMA)

    assert list(predictions.index) == list(frame.index)
    assert predictions.name == "predicted_points"
    assert len(predictions) == len(frame)
    assert predictions.map(lambda value: value == value).all()


def test_predict_frame_rejects_a_different_feature_schema(tmp_path: Path) -> None:
    artifact = tmp_path / "model.json"
    train_and_save(
        _training_frame(),
        SCHEMA,
        artifact,
        params={"n_estimators": 5, "max_depth": 2, "learning_rate": 0.1},
    )
    other_schema = FeatureSchema(
        teams=("Arsenal",),
        positions=SCHEMA.positions,
        was_home_values=SCHEMA.was_home_values,
    )

    with pytest.raises(ModelTrainingError, match="schema"):
        predict_frame(artifact, _training_frame(), other_schema)

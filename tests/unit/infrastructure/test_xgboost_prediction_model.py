"""Tests for the XGBoost prediction-model adapter."""

from __future__ import annotations

import hashlib
from math import isfinite
from pathlib import Path
from uuid import UUID, uuid4

import pytest
import xgboost

from fpl.application.ports.prediction_model import (
    FeatureSchemaMismatch,
    InferenceFailure,
    InvalidModelArtifact,
    InvalidModelOutput,
    InvalidPredictionFeatures,
    ModelArtifactUnavailable,
    PlayerSeasonFeatureRow,
    PredictionRequest,
)
from fpl.domain.predictions import ModelVersion, PlayerPrediction
from fpl.infrastructure.prediction.xgboost_model import (
    MODEL_PATH_ENV,
    ModelConfigurationError,
    XGBoostModelConfiguration,
    XGBoostPredictionModel,
)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
ARTIFACT_PATH = PROJECT_ROOT / "best_fpl_xgboost_model.json"


@pytest.fixture(scope="module")
def model() -> XGBoostPredictionModel:
    return XGBoostPredictionModel.load(
        XGBoostModelConfiguration(artifact_path=ARTIFACT_PATH)
    )


def zero_row(
    model: XGBoostPredictionModel,
    *,
    player_season_id: UUID | None = None,
) -> PlayerSeasonFeatureRow:
    return PlayerSeasonFeatureRow(
        player_season_id=player_season_id or uuid4(),
        values=tuple(0.0 for _ in model.feature_names),
    )


def make_request(
    model: XGBoostPredictionModel,
    rows: tuple[PlayerSeasonFeatureRow, ...],
    *,
    gameweek_id: UUID | None = None,
) -> PredictionRequest:
    return PredictionRequest(
        target_gameweek_id=gameweek_id or uuid4(),
        feature_names=model.feature_names,
        rows=rows,
    )


def write_booster_without_feature_names(path: Path) -> None:
    data = [[float(index + column) for column in range(3)] for index in range(10)]
    labels = [float(index) for index in range(10)]
    matrix = xgboost.DMatrix(data, label=labels)
    booster = xgboost.train(
        {"objective": "reg:squarederror", "tree_method": "hist"},
        matrix,
        1,
    )
    booster.save_model(str(path))


class StubBooster:
    feature_names = ["a"]

    def __init__(self, values: list[float] | Exception) -> None:
        self._values = values

    def num_features(self) -> int:
        return 1

    def predict(self, matrix: object) -> list[float]:
        if isinstance(self._values, Exception):
            raise self._values
        return self._values


def stub_model(values: list[float] | Exception) -> XGBoostPredictionModel:
    return XGBoostPredictionModel(
        booster=StubBooster(values),
        feature_names=("a",),
        model_version=ModelVersion("xgboost-sha256:abcdef123456"),
    )


def test_the_model_path_is_required_from_the_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(MODEL_PATH_ENV, raising=False)

    with pytest.raises(ModelConfigurationError):
        XGBoostModelConfiguration.from_environment()


def test_a_blank_model_path_is_rejected() -> None:
    with pytest.raises(ModelConfigurationError):
        XGBoostModelConfiguration.from_environment({MODEL_PATH_ENV: "   "})


def test_the_environment_path_is_trimmed() -> None:
    configuration = XGBoostModelConfiguration.from_environment(
        {MODEL_PATH_ENV: f"  {ARTIFACT_PATH}  "}
    )

    assert configuration.artifact_path == ARTIFACT_PATH


def test_the_environment_is_used_when_no_mapping_is_supplied(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(MODEL_PATH_ENV, str(ARTIFACT_PATH))

    configuration = XGBoostModelConfiguration.from_environment()

    assert configuration.artifact_path == ARTIFACT_PATH


def test_the_artifact_path_must_be_a_path_value() -> None:
    with pytest.raises(ModelConfigurationError):
        XGBoostModelConfiguration(artifact_path=str(ARTIFACT_PATH))  # type: ignore[arg-type]


def test_the_model_version_is_derived_from_the_artifact_bytes(
    model: XGBoostPredictionModel,
) -> None:
    digest = hashlib.sha256(ARTIFACT_PATH.read_bytes()).hexdigest()

    assert model.model_version == ModelVersion(f"xgboost-sha256:{digest[:12]}")


def test_the_artifact_feature_names_are_exposed_in_order(
    model: XGBoostPredictionModel,
) -> None:
    assert len(model.feature_names) == 170
    assert model.feature_names[0] == "index"
    assert model.feature_names[-1] == "pts_per_90_r5"


def test_a_missing_artifact_fails_explicitly(tmp_path: Path) -> None:
    configuration = XGBoostModelConfiguration(
        artifact_path=tmp_path / "missing-model.json"
    )

    with pytest.raises(ModelArtifactUnavailable):
        XGBoostPredictionModel.load(configuration)


def test_a_directory_instead_of_an_artifact_fails_explicitly(tmp_path: Path) -> None:
    configuration = XGBoostModelConfiguration(artifact_path=tmp_path)

    with pytest.raises(ModelArtifactUnavailable):
        XGBoostPredictionModel.load(configuration)


def test_a_corrupt_artifact_fails_explicitly(tmp_path: Path) -> None:
    artifact = tmp_path / "corrupt-model.json"
    artifact.write_text("{not a model", encoding="utf-8")

    with pytest.raises(InvalidModelArtifact):
        XGBoostPredictionModel.load(XGBoostModelConfiguration(artifact_path=artifact))


def test_an_empty_artifact_fails_explicitly(tmp_path: Path) -> None:
    artifact = tmp_path / "empty-model.json"
    artifact.write_bytes(b"")

    with pytest.raises(InvalidModelArtifact):
        XGBoostPredictionModel.load(XGBoostModelConfiguration(artifact_path=artifact))


def test_an_artifact_without_feature_names_fails_explicitly(tmp_path: Path) -> None:
    artifact = tmp_path / "nameless-model.json"
    write_booster_without_feature_names(artifact)

    with pytest.raises(InvalidModelArtifact):
        XGBoostPredictionModel.load(XGBoostModelConfiguration(artifact_path=artifact))


def test_an_empty_batch_returns_an_empty_result(
    model: XGBoostPredictionModel,
) -> None:
    result = model.predict(make_request(model, rows=()))

    assert result.predictions == ()
    assert result.model_version == model.model_version


def test_predictions_are_returned_for_every_supplied_player_season(
    model: XGBoostPredictionModel,
) -> None:
    gameweek_id = uuid4()
    first_id = uuid4()
    second_id = uuid4()
    rows = (
        zero_row(model, player_season_id=first_id),
        zero_row(model, player_season_id=second_id),
    )

    result = model.predict(make_request(model, rows, gameweek_id=gameweek_id))

    assert [prediction.player_season_id for prediction in result.predictions] == [
        first_id,
        second_id,
    ]
    assert all(
        prediction.gameweek_id == gameweek_id for prediction in result.predictions
    )
    assert all(
        isinstance(prediction, PlayerPrediction) for prediction in result.predictions
    )
    assert all(
        isfinite(prediction.predicted_points) for prediction in result.predictions
    )


def test_inference_is_deterministic(model: XGBoostPredictionModel) -> None:
    request = make_request(model, (zero_row(model),))

    first = model.predict(request)
    second = model.predict(request)

    assert first == second


def test_the_adapter_returns_the_raw_unrounded_model_output(
    model: XGBoostPredictionModel,
) -> None:
    row = zero_row(model)
    booster = xgboost.Booster()
    booster.load_model(str(ARTIFACT_PATH))
    matrix = xgboost.DMatrix(
        [list(row.values)],
        feature_names=list(model.feature_names),
    )
    expected = float(booster.predict(matrix)[0])

    result = model.predict(make_request(model, (row,)))

    assert result.predictions[0].predicted_points == expected
    assert result.predictions[0].predicted_points != round(expected, 2)


def test_missing_features_fail_explicitly(model: XGBoostPredictionModel) -> None:
    names = model.feature_names[:-1]
    request = PredictionRequest(
        target_gameweek_id=uuid4(),
        feature_names=names,
        rows=(
            PlayerSeasonFeatureRow(
                player_season_id=uuid4(),
                values=tuple(0.0 for _ in names),
            ),
        ),
    )

    with pytest.raises(FeatureSchemaMismatch):
        model.predict(request)


def test_unexpected_features_fail_explicitly(model: XGBoostPredictionModel) -> None:
    names = (*model.feature_names, "unexpected_feature")
    request = PredictionRequest(
        target_gameweek_id=uuid4(),
        feature_names=names,
        rows=(
            PlayerSeasonFeatureRow(
                player_season_id=uuid4(),
                values=tuple(0.0 for _ in names),
            ),
        ),
    )

    with pytest.raises(FeatureSchemaMismatch):
        model.predict(request)


def test_a_different_feature_order_fails_explicitly(
    model: XGBoostPredictionModel,
) -> None:
    names = list(model.feature_names)
    names[0], names[1] = names[1], names[0]
    request = PredictionRequest(
        target_gameweek_id=uuid4(),
        feature_names=tuple(names),
        rows=(
            PlayerSeasonFeatureRow(
                player_season_id=uuid4(),
                values=tuple(0.0 for _ in names),
            ),
        ),
    )

    with pytest.raises(FeatureSchemaMismatch):
        model.predict(request)


def test_a_non_request_value_fails_explicitly(
    model: XGBoostPredictionModel,
) -> None:
    with pytest.raises(InvalidPredictionFeatures):
        model.predict("not-a-request")  # type: ignore[arg-type]


def test_invalid_feature_values_are_rejected_before_inference(
    model: XGBoostPredictionModel,
) -> None:
    values = [0.0 for _ in model.feature_names]
    values[0] = float("nan")

    with pytest.raises(InvalidPredictionFeatures):
        PlayerSeasonFeatureRow(player_season_id=uuid4(), values=tuple(values))


def test_a_wrong_output_count_fails_explicitly() -> None:
    adapter = stub_model([1.0, 2.0])
    request = PredictionRequest(
        target_gameweek_id=uuid4(),
        feature_names=("a",),
        rows=(PlayerSeasonFeatureRow(player_season_id=uuid4(), values=(0.0,)),),
    )

    with pytest.raises(InvalidModelOutput):
        adapter.predict(request)


def test_a_non_finite_output_fails_explicitly() -> None:
    adapter = stub_model([float("nan")])
    request = PredictionRequest(
        target_gameweek_id=uuid4(),
        feature_names=("a",),
        rows=(PlayerSeasonFeatureRow(player_season_id=uuid4(), values=(0.0,)),),
    )

    with pytest.raises(InvalidModelOutput):
        adapter.predict(request)


def test_an_inference_failure_is_translated() -> None:
    adapter = stub_model(ValueError("boom"))
    request = PredictionRequest(
        target_gameweek_id=uuid4(),
        feature_names=("a",),
        rows=(PlayerSeasonFeatureRow(player_season_id=uuid4(), values=(0.0,)),),
    )

    with pytest.raises(InferenceFailure) as raised:
        adapter.predict(request)

    assert isinstance(raised.value.__cause__, ValueError)

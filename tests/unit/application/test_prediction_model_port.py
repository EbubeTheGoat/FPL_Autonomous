"""Tests for the prediction-model application port contract."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from fpl.application.ports.prediction_model import (
    FeatureSchemaMismatch,
    InvalidModelOutput,
    InvalidPredictionFeatures,
    PlayerSeasonFeatureRow,
    PredictionRequest,
    PredictionResult,
)
from fpl.domain.predictions import ModelVersion, PlayerPrediction

PROJECT_ROOT = Path(__file__).resolve().parents[3]
APPLICATION_ROOT = PROJECT_ROOT / "src" / "fpl" / "application"
DOMAIN_ROOT = PROJECT_ROOT / "src" / "fpl" / "domain"


def make_row(
    *,
    values: tuple[object, ...] = (1.0, 2.0),
    player_season_id: Any | None = None,
) -> PlayerSeasonFeatureRow:
    return PlayerSeasonFeatureRow(
        player_season_id=player_season_id or uuid4(),
        values=values,  # type: ignore[arg-type]
    )


def make_request(
    *,
    feature_names: tuple[object, ...] = ("a", "b"),
    rows: tuple[object, ...] | None = None,
    target_gameweek_id: Any | None = None,
) -> PredictionRequest:
    return PredictionRequest(
        target_gameweek_id=target_gameweek_id or uuid4(),
        feature_names=feature_names,  # type: ignore[arg-type]
        rows=rows if rows is not None else (make_row(),),  # type: ignore[arg-type]
    )


def test_a_valid_row_normalises_values_to_floats() -> None:
    row = make_row(values=(1, 2.5))

    assert row.values == (1.0, 2.5)


def test_boolean_feature_values_are_rejected() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_row(values=(True, 1.0))


def test_non_numeric_feature_values_are_rejected() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_row(values=("1.0", 2.0))


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_feature_values_are_rejected(value: float) -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_row(values=(value, 1.0))


def test_values_that_float32_cannot_represent_are_rejected() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_row(values=(1e39, 1.0))


def test_the_largest_float32_value_is_accepted() -> None:
    row = make_row(values=(3.4028234663852886e38, 1.0))

    assert row.values[0] > 0


def test_player_season_id_must_be_a_uuid() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_row(player_season_id="player-1")


def test_a_valid_request_keeps_feature_order() -> None:
    request = make_request(feature_names=("a", "b"))

    assert request.feature_names == ("a", "b")
    assert len(request.rows) == 1


def test_the_target_gameweek_must_be_a_uuid() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_request(target_gameweek_id="gw-1")


def test_feature_names_must_not_be_empty() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_request(feature_names=(), rows=())


def test_feature_names_must_not_be_blank() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_request(feature_names=("a", " "))


def test_feature_names_must_be_unique() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_request(feature_names=("a", "a"))


def test_a_plain_string_is_not_a_feature_name_sequence() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_request(feature_names="ab")  # type: ignore[arg-type]


def test_rows_must_be_feature_rows() -> None:
    with pytest.raises(InvalidPredictionFeatures):
        make_request(rows=("not-a-row",))  # type: ignore[arg-type]


def test_a_row_must_have_one_value_per_feature() -> None:
    with pytest.raises(FeatureSchemaMismatch):
        make_request(feature_names=("a", "b"), rows=(make_row(values=(1.0,)),))


def test_a_player_season_may_appear_only_once() -> None:
    player_season_id = uuid4()
    rows = (
        make_row(player_season_id=player_season_id),
        make_row(player_season_id=player_season_id),
    )

    with pytest.raises(InvalidPredictionFeatures):
        make_request(rows=rows)


def test_an_empty_batch_is_a_valid_port_request() -> None:
    request = make_request(rows=())

    assert request.rows == ()


def test_a_result_accepts_finite_unrounded_negative_predictions() -> None:
    result = PredictionResult(
        model_version=ModelVersion("xgboost-sha256:abcdef123456"),
        predictions=(
            PlayerPrediction(
                player_season_id=uuid4(),
                gameweek_id=uuid4(),
                predicted_points=-3.25,
            ),
        ),
    )

    assert result.predictions[0].predicted_points == -3.25


def test_a_result_rejects_non_prediction_values() -> None:
    with pytest.raises(InvalidModelOutput):
        PredictionResult(
            model_version=ModelVersion("xgboost-sha256:abcdef123456"),
            predictions=("not-a-prediction",),  # type: ignore[arg-type]
        )


def test_a_result_rejects_a_non_model_version() -> None:
    with pytest.raises(InvalidModelOutput):
        PredictionResult(
            model_version="model-v1",  # type: ignore[arg-type]
            predictions=(),
        )


def _imported_roots(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def test_application_and_domain_never_import_xgboost() -> None:
    offenders = [
        path.relative_to(PROJECT_ROOT).as_posix()
        for root in (APPLICATION_ROOT, DOMAIN_ROOT)
        for path in root.rglob("*.py")
        if "xgboost" in _imported_roots(path)
    ]

    assert offenders == []

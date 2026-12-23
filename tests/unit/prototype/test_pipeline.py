from __future__ import annotations

import pandas as pd
import pytest

from fpl.prototype.pipeline import (
    PipelineError,
    evaluation_frame,
    training_frame,
)


def _frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "name": ["Alice", "Alice", "Bob", "Bob"],
            "season": ["2024-25", "2025-26", "2025-26", "2026-27"],
            "GW": [1, 1, 1, 1],
            "total_points": [5.0, 6.0, 7.0, 8.0],
        }
    )


def test_training_frame_is_inclusive_and_never_leaks_the_future() -> None:
    result = training_frame(_frame(), first_season="2024-25", last_season="2025-26")
    assert list(result["season"]) == ["2024-25", "2025-26", "2025-26"]
    assert "2026-27" not in set(result["season"])


def test_training_frame_drops_rows_without_a_target() -> None:
    frame = _frame()
    frame.loc[0, "total_points"] = float("nan")
    result = training_frame(frame, first_season="2024-25", last_season="2025-26")
    assert 5.0 not in set(result["total_points"])


def test_training_frame_rejects_an_empty_window() -> None:
    with pytest.raises(PipelineError, match="2020-21"):
        training_frame(_frame(), first_season="2020-21", last_season="2020-21")


def test_evaluation_frame_selects_the_inclusive_gameweek_window() -> None:
    frame = pd.DataFrame(
        {
            "name": ["Alice"] * 4,
            "season": ["2026-27"] * 4,
            "GW": [1, 2, 3, 4],
            "total_points": [5.0, 6.0, 7.0, 8.0],
        }
    )
    result = evaluation_frame(frame, season="2026-27", first_gw=2, last_gw=3)
    assert list(result["GW"]) == [2, 3]


def test_evaluation_frame_rejects_an_invalid_window() -> None:
    with pytest.raises(PipelineError, match="invalid"):
        evaluation_frame(_frame(), season="2026-27", first_gw=5, last_gw=4)


def test_evaluation_frame_rejects_an_empty_window() -> None:
    with pytest.raises(PipelineError, match="gameweeks"):
        evaluation_frame(_frame(), season="2026-27", first_gw=10, last_gw=12)

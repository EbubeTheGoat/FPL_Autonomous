from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from fpl.prototype.history import (
    HistoryDataError,
    load_history,
    season_from_filename,
)


def _write_csv(path: Path, rows: list[dict[str, object]]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def test_season_from_filename_parses_the_season_label() -> None:
    assert season_from_filename(Path("merged_gw_2022-23.csv")) == "2022-23"
    assert season_from_filename(Path("merged_gw_2026-27.csv")) == "2026-27"


def test_season_from_filename_rejects_unknown_names() -> None:
    with pytest.raises(HistoryDataError):
        season_from_filename(Path("history.csv"))


def test_load_history_injects_season_and_concatenates_in_order(tmp_path: Path) -> None:
    _write_csv(
        tmp_path / "merged_gw_2022-23.csv",
        [{"name": "Alice", "GW": 1, "team": "Arsenal"}],
    )
    _write_csv(
        tmp_path / "merged_gw_2023-24.csv",
        [{"name": "Bob", "GW": 2, "team": "Chelsea"}],
    )

    frame = load_history(tmp_path)

    assert list(frame["name"]) == ["Alice", "Bob"]
    assert list(frame["season"]) == ["2022-23", "2023-24"]
    assert list(frame["GW"]) == [1, 2]


def test_load_history_rejects_an_empty_directory(tmp_path: Path) -> None:
    with pytest.raises(HistoryDataError, match="No history files"):
        load_history(tmp_path)


def test_load_history_reports_the_unreadable_file(tmp_path: Path) -> None:
    _write_csv(tmp_path / "merged_gw_2022-23.csv", [{"name": "Alice", "GW": 1}])
    _write_csv(tmp_path / "merged_gw_2023-24.csv", [{"name": "Bob", "GW": 2}])
    (tmp_path / "merged_gw_2024-25.csv").write_text("not,a,valid\n", encoding="utf-8")

    with pytest.raises(HistoryDataError, match="2024-25"):
        load_history(tmp_path)

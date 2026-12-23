"""Loading of the local vaastav per-season ``merged_gw`` history files.

The prototype reads history from disk rather than the network so training and
backtesting are reproducible. Each file is named ``merged_gw_<season>.csv`` and
its season label is injected as a column because the raw files do not always
carry one.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

_SEASON_PATTERN = re.compile(r"merged_gw_(\d{4}-\d{2})\.csv$")


class HistoryDataError(Exception):
    """Raised when local history data cannot be loaded or validated."""


def season_from_filename(path: Path) -> str:
    """Return the ``YYYY-YY`` season label encoded in a history file name."""
    match = _SEASON_PATTERN.search(path.name)
    if match is None:
        raise HistoryDataError(
            f"History file name does not contain a season: {path.name}"
        )
    return match.group(1)


def history_files(directory: str | Path) -> tuple[Path, ...]:
    """Return the history files in a directory, ordered by season."""
    folder = Path(directory)
    if not folder.is_dir():
        raise HistoryDataError(f"History directory does not exist: {folder}")
    files = tuple(sorted(folder.glob("merged_gw_*.csv")))
    if not files:
        raise HistoryDataError(f"No history files found in {folder}")
    return files


def load_history(directory: str | Path) -> pd.DataFrame:
    """Load and concatenate every history file in a directory.

    A season column is injected for each file. Files are concatenated in season
    order so callers can rely on a deterministic row order.
    """
    frames: list[pd.DataFrame] = []
    for path in history_files(directory):
        season = season_from_filename(path)
        try:
            frame = pd.read_csv(path, low_memory=False)
        except Exception as exc:  # noqa: BLE001 - reported with file context
            raise HistoryDataError(
                f"Could not read history file for {season}: {path}"
            ) from exc
        if frame.empty:
            raise HistoryDataError(f"History file for {season} is empty: {path}")
        frame = frame.copy()
        frame["season"] = season
        frames.append(frame)
    return pd.concat(frames, ignore_index=True)

from __future__ import annotations

import pytest

from fpl.domain.football_data import SeasonRules
from fpl.domain.team import FreeTransferBalance, InvalidFreeTransferBalance


def test_free_transfer_balance_accepts_zero() -> None:
    balance = FreeTransferBalance(available=0)

    assert balance.available == 0


def test_free_transfer_balance_accepts_max_saved(season_rules: SeasonRules) -> None:
    balance = FreeTransferBalance(available=5)

    balance.validate_against(season_rules.rules.transfers)

    assert balance.available == 5


def test_free_transfer_balance_rejects_negative() -> None:
    with pytest.raises(InvalidFreeTransferBalance):
        FreeTransferBalance(available=-1)


def test_free_transfer_balance_rejects_bool() -> None:
    with pytest.raises(InvalidFreeTransferBalance):
        FreeTransferBalance(available=True)  # type: ignore[arg-type]


def test_free_transfer_balance_rejects_above_max_saved(
    season_rules: SeasonRules,
) -> None:
    balance = FreeTransferBalance(available=6)

    with pytest.raises(InvalidFreeTransferBalance):
        balance.validate_against(season_rules.rules.transfers)

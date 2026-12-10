from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

import pytest

from fpl.domain.team import Budget, InvalidBudget
from tests.unit.domain.team.helpers import make_valid_entries


def test_budget_accepts_exact_tenths_bank() -> None:
    budget = Budget(bank=Decimal("1.5"))

    assert budget.bank == Decimal("1.5")


def test_budget_rejects_non_tenth_value() -> None:
    with pytest.raises(InvalidBudget):
        Budget(bank=Decimal("1.55"))


def test_budget_rejects_negative_bank() -> None:
    with pytest.raises(InvalidBudget):
        Budget(bank=Decimal("-0.1"))


def test_budget_rejects_non_decimal() -> None:
    with pytest.raises(InvalidBudget):
        Budget(bank=1.5)  # type: ignore[arg-type]


def test_budget_computes_realisable_value_from_squad_selling_prices() -> None:
    season_id = uuid4()
    entries = make_valid_entries(season_id)
    budget = Budget(bank=Decimal("2.0"))

    total = budget.realisable_value(entries)

    assert total == sum((e.selling_price for e in entries), Decimal("0.0")) + Decimal(
        "2.0"
    )

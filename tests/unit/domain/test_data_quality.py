from __future__ import annotations

import pytest

from fpl.domain.data_quality import DataQuality, UnknownDataQuality


def test_confirmed_data_is_verified_from_a_source() -> None:
    assert DataQuality.CONFIRMED.value == "confirmed"
    assert DataQuality.CONFIRMED.is_confirmed is True


def test_stale_data_exists_but_may_be_outdated() -> None:
    assert DataQuality.STALE.value == "stale"
    assert DataQuality.STALE.is_confirmed is False


def test_missing_data_is_unavailable() -> None:
    assert DataQuality.MISSING.value == "missing"
    assert DataQuality.MISSING.is_confirmed is False


def test_states_are_distinct() -> None:
    assert len(set(DataQuality)) == 3


def test_unknown_state_is_rejected() -> None:
    with pytest.raises(UnknownDataQuality):
        DataQuality.from_value("assumed")

from __future__ import annotations

import pytest

from fpl.domain.football_data import SeasonRules
from fpl.domain.team import ChipState, ChipStatus, ChipType, InvalidChipState


def full_available() -> ChipState:
    return ChipState(
        statuses=tuple(
            ChipStatus(chip_type=chip, available=1, used=0, active=False)
            for chip in ChipType
        )
    )


def test_chip_state_accepts_full_available_set(season_rules: SeasonRules) -> None:
    state = full_available()

    state.validate_against(season_rules.rules.chips)

    assert state.status_of(ChipType.WILDCARD).available == 1


def test_chip_state_accepts_used_and_active_counts(
    season_rules: SeasonRules,
) -> None:
    state = ChipState(
        statuses=(
            ChipStatus(ChipType.WILDCARD, available=0, used=2, active=False),
            ChipStatus(ChipType.FREE_HIT, available=1, used=1, active=False),
            ChipStatus(ChipType.TRIPLE_CAPTAIN, available=2, used=0, active=False),
            ChipStatus(ChipType.BENCH_BOOST, available=1, used=1, active=True),
        )
    )

    state.validate_against(season_rules.rules.chips)

    assert state.status_of(ChipType.BENCH_BOOST).active is True


def test_chip_state_rejects_missing_chip_type() -> None:
    with pytest.raises(InvalidChipState):
        ChipState(
            statuses=tuple(
                ChipStatus(chip_type=chip, available=1, used=0, active=False)
                for chip in ChipType
                if chip != ChipType.FREE_HIT
            )
        )


def test_chip_state_rejects_duplicate_chip_type() -> None:
    with pytest.raises(InvalidChipState):
        ChipState(
            statuses=(
                ChipStatus(ChipType.WILDCARD, available=1, used=0, active=False),
                ChipStatus(ChipType.WILDCARD, available=1, used=0, active=False),
                ChipStatus(ChipType.FREE_HIT, available=1, used=0, active=False),
                ChipStatus(ChipType.TRIPLE_CAPTAIN, available=1, used=0, active=False),
                ChipStatus(ChipType.BENCH_BOOST, available=1, used=0, active=False),
            )
        )


def test_chip_state_rejects_negative_count() -> None:
    with pytest.raises(InvalidChipState):
        ChipStatus(ChipType.WILDCARD, available=-1, used=0, active=False)


def test_chip_state_rejects_more_than_allowed_by_rules(
    season_rules: SeasonRules,
) -> None:
    state = ChipState(
        statuses=tuple(
            ChipStatus(
                chip_type=chip,
                available=3 if chip == ChipType.WILDCARD else 1,
                used=0,
                active=False,
            )
            for chip in ChipType
        )
    )

    with pytest.raises(InvalidChipState):
        state.validate_against(season_rules.rules.chips)


def test_chip_state_rejects_used_plus_available_exceeding_total(
    season_rules: SeasonRules,
) -> None:
    # 2 sets * 1 wildcard per set = 2 total possible
    state = ChipState(
        statuses=tuple(
            ChipStatus(
                chip_type=chip,
                available=1 if chip == ChipType.WILDCARD else 1,
                used=2 if chip == ChipType.WILDCARD else 0,
                active=False,
            )
            for chip in ChipType
        )
    )

    with pytest.raises(InvalidChipState):
        state.validate_against(season_rules.rules.chips)


def test_chip_state_rejects_active_but_not_available_or_used() -> None:
    # active means currently active this gameweek; represent as active with used count
    # including the active use. An active chip with used==0 and available==0 is
    # inconsistent.
    # We accept active when used>=1 (used includes active use) or model it as an
    # active flag only; this test locks the chosen invariant.
    with pytest.raises(InvalidChipState):
        ChipStatus(ChipType.WILDCARD, available=0, used=0, active=True)

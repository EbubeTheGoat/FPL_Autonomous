from __future__ import annotations

import copy
import json
from collections.abc import Callable, Mapping
from dataclasses import fields
from decimal import Decimal
from itertools import count
from pathlib import Path
from uuid import UUID

import pytest

from fpl.domain.football_data import (
    InvalidPlayerGameweekStats,
    PlayerGameweekStats,
)
from fpl.infrastructure.providers.element_summary import (
    FplApiPayloadError,
    extract_player_gameweek_stats,
)

FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "fixtures"
    / "fpl"
    / "element_summary_124_2026_27.json"
)

PLAYER_SEASON_ID = UUID(int=1000)
GAMEWEEK_IDS = {number: UUID(int=number) for number in range(1, 39)}

INTEGER_API_FIELDS = (
    "total_points",
    "minutes",
    "goals_scored",
    "assists",
    "clean_sheets",
    "goals_conceded",
    "own_goals",
    "penalties_saved",
    "penalties_missed",
    "yellow_cards",
    "red_cards",
    "saves",
    "bonus",
    "bps",
    "starts",
    "defensive_contribution",
)
DECIMAL_API_FIELDS = (
    "influence",
    "creativity",
    "threat",
    "ict_index",
    "expected_goals",
    "expected_assists",
    "expected_goal_involvements",
    "expected_goals_conceded",
)
DECIMAL_DOMAIN_FIELDS = DECIMAL_API_FIELDS


def fixture_payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def sequential_id_factory() -> Callable[[], UUID]:
    counter = count(1)
    return lambda: UUID(int=next(counter))


def extract(
    payload: Mapping[str, object],
    *,
    player_season_id: UUID = PLAYER_SEASON_ID,
    gameweek_ids: Mapping[int, UUID] = GAMEWEEK_IDS,
    id_factory: Callable[[], UUID] | None = None,
) -> tuple[PlayerGameweekStats, ...]:
    return extract_player_gameweek_stats(
        payload,
        player_season_id=player_season_id,
        gameweek_ids=gameweek_ids,
        id_factory=sequential_id_factory() if id_factory is None else id_factory,
    )


def by_round(
    stats: tuple[PlayerGameweekStats, ...], number: int
) -> PlayerGameweekStats:
    return next(
        record for record in stats if record.gameweek_id == GAMEWEEK_IDS[number]
    )


def history_record(**overrides: object) -> dict[str, object]:
    record: dict[str, object] = {
        "round": 1,
        "total_points": 2,
        "minutes": 60,
        "goals_scored": 0,
        "assists": 0,
        "clean_sheets": 0,
        "goals_conceded": 1,
        "own_goals": 0,
        "penalties_saved": 0,
        "penalties_missed": 0,
        "yellow_cards": 0,
        "red_cards": 0,
        "saves": 0,
        "bonus": 0,
        "bps": 10,
        "influence": "5.0",
        "creativity": "2.0",
        "threat": "3.0",
        "ict_index": "1.0",
        "starts": 0,
        "expected_goals": "0.10",
        "expected_assists": "0.20",
        "expected_goal_involvements": "0.30",
        "expected_goals_conceded": "0.40",
        "defensive_contribution": 1,
    }
    record.update(overrides)
    return record


def test_maps_every_official_field_from_the_captured_fixture() -> None:
    stats = by_round(extract(fixture_payload()), 4)

    assert stats.player_season_id == PLAYER_SEASON_ID
    assert stats.gameweek_id == GAMEWEEK_IDS[4]
    assert stats.total_points == 17
    assert stats.minutes_played == 90
    assert stats.goals == 1
    assert stats.assists == 2
    assert stats.clean_sheets == 1
    assert stats.goals_conceded == 0
    assert stats.own_goals == 0
    assert stats.penalties_saved == 0
    assert stats.penalties_missed == 0
    assert stats.yellow_cards == 0
    assert stats.red_cards == 0
    assert stats.saves == 0
    assert stats.bonus == 3
    assert stats.bps == 56
    assert stats.influence == Decimal("83.8")
    assert stats.creativity == Decimal("79.1")
    assert stats.threat == Decimal("18.0")
    assert stats.ict_index == Decimal("18.1")
    assert stats.starts == 1
    assert stats.expected_goals == Decimal("0.82")
    assert stats.expected_assists == Decimal("0.19")
    assert stats.expected_goal_involvements == Decimal("1.01")
    assert stats.expected_goals_conceded == Decimal("1.33")
    assert stats.defensive_contribution == 6


def test_official_decimal_strings_are_converted_to_decimal_exactly() -> None:
    stats = by_round(extract(fixture_payload()), 3)

    assert stats.influence == Decimal("0.0")
    assert stats.creativity == Decimal("16.5")
    assert stats.threat == Decimal("19.0")
    assert stats.ict_index == Decimal("3.2")
    assert stats.expected_goals == Decimal("0.79")
    assert stats.expected_assists == Decimal("0.04")
    assert stats.expected_goal_involvements == Decimal("0.83")
    assert stats.expected_goals_conceded == Decimal("2.49")
    assert all(
        isinstance(getattr(stats, field), Decimal) for field in DECIMAL_DOMAIN_FIELDS
    )


def test_every_history_record_maps_to_its_own_gameweek() -> None:
    stats = extract(fixture_payload())

    assert len(stats) == 14
    assert [record.gameweek_id for record in stats] == [
        GAMEWEEK_IDS[number] for number in range(1, 15)
    ]
    assert all(record.player_season_id == PLAYER_SEASON_ID for record in stats)
    assert {record.key for record in stats} == {
        (PLAYER_SEASON_ID, GAMEWEEK_IDS[number]) for number in range(1, 15)
    }


def test_one_identity_is_generated_per_gameweek_not_per_history_record() -> None:
    generated: list[UUID] = []

    def factory() -> UUID:
        value = UUID(int=len(generated) + 1)
        generated.append(value)
        return value

    stats = extract(fixture_payload(), id_factory=factory)

    assert generated == [record.id for record in stats]
    assert len(generated) == 14


def test_a_double_gameweek_is_aggregated_under_the_natural_key() -> None:
    generated: list[UUID] = []

    def factory() -> UUID:
        value = UUID(int=len(generated) + 1)
        generated.append(value)
        return value

    payload = {
        "history": [
            history_record(
                round=1,
                total_points=2,
                minutes=60,
                goals_scored=1,
                assists=0,
                clean_sheets=0,
                goals_conceded=1,
                own_goals=0,
                penalties_saved=0,
                penalties_missed=0,
                yellow_cards=0,
                red_cards=0,
                saves=0,
                bonus=0,
                bps=10,
                influence="5.0",
                creativity="2.0",
                threat="3.0",
                ict_index="1.0",
                starts=0,
                expected_goals="0.10",
                expected_assists="0.20",
                expected_goal_involvements="0.30",
                expected_goals_conceded="0.40",
                defensive_contribution=1,
            ),
            history_record(
                round=1,
                total_points=3,
                minutes=30,
                goals_scored=0,
                assists=1,
                clean_sheets=1,
                goals_conceded=0,
                own_goals=1,
                penalties_saved=1,
                penalties_missed=0,
                yellow_cards=1,
                red_cards=1,
                saves=2,
                bonus=1,
                bps=-2,
                influence="1.5",
                creativity="0.5",
                threat="0.0",
                ict_index="0.2",
                starts=1,
                expected_goals="0.00",
                expected_assists="0.10",
                expected_goal_involvements="0.10",
                expected_goals_conceded="0.20",
                defensive_contribution=2,
            ),
            history_record(round=2, total_points=4),
        ]
    }

    stats = extract(payload, id_factory=factory)

    assert len(stats) == 2
    assert len(generated) == 2

    double = stats[0]
    assert double.id == generated[0]
    assert double.key == (PLAYER_SEASON_ID, GAMEWEEK_IDS[1])
    assert double.total_points == 5
    assert double.minutes_played == 90
    assert double.goals == 1
    assert double.assists == 1
    assert double.clean_sheets == 1
    assert double.goals_conceded == 1
    assert double.own_goals == 1
    assert double.penalties_saved == 1
    assert double.penalties_missed == 0
    assert double.yellow_cards == 1
    assert double.red_cards == 1
    assert double.saves == 2
    assert double.bonus == 1
    assert double.bps == 8
    assert double.influence == Decimal("6.5")
    assert double.creativity == Decimal("2.5")
    assert double.threat == Decimal("3.0")
    assert double.ict_index == Decimal("1.2")
    assert double.starts == 1
    assert double.expected_goals == Decimal("0.10")
    assert double.expected_assists == Decimal("0.30")
    assert double.expected_goal_involvements == Decimal("0.40")
    assert double.expected_goals_conceded == Decimal("0.60")
    assert double.defensive_contribution == 3

    single = stats[1]
    assert single.id == generated[1]
    assert single.key == (PLAYER_SEASON_ID, GAMEWEEK_IDS[2])
    assert single.total_points == 4


def test_gameweek_order_follows_first_appearance_and_interleaving_is_grouped() -> None:
    payload = {
        "history": [
            history_record(round=2, total_points=1),
            history_record(round=1, total_points=2),
            history_record(round=2, total_points=3),
        ]
    }

    stats = extract(payload)

    assert [record.gameweek_id for record in stats] == [
        GAMEWEEK_IDS[2],
        GAMEWEEK_IDS[1],
    ]
    assert by_round(stats, 2).total_points == 4


def test_an_empty_history_returns_no_records() -> None:
    assert extract({"history": []}) == ()


def test_a_non_mapping_payload_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError, match="mapping"):
        extract([])  # pyright: ignore[reportArgumentType]


def test_a_missing_history_is_reported_with_its_exact_path() -> None:
    with pytest.raises(FplApiPayloadError, match=r"payload\.history"):
        extract({})


def test_history_must_be_a_list() -> None:
    with pytest.raises(FplApiPayloadError, match=r"payload\.history must be a list"):
        extract({"history": {}})


def test_a_history_record_must_be_a_mapping() -> None:
    with pytest.raises(FplApiPayloadError, match=r"payload\.history\[0\]"):
        extract({"history": [42]})


def test_a_missing_round_is_reported_with_its_exact_path() -> None:
    record = history_record()
    del record["round"]

    with pytest.raises(FplApiPayloadError, match=r"payload\.history\[0\]\.round"):
        extract({"history": [record]})


@pytest.mark.parametrize("value", [0, -1, True, "1", 1.5, None])
def test_a_round_must_be_a_positive_integer(value: object) -> None:
    record = history_record(round=value)

    with pytest.raises(FplApiPayloadError, match=r"payload\.history\[0\]\.round"):
        extract({"history": [record]})


def test_an_unknown_gameweek_number_reports_the_path_and_number() -> None:
    record = history_record(round=99)

    with pytest.raises(FplApiPayloadError) as raised:
        extract({"history": [record]})

    message = str(raised.value)
    assert "payload.history[0].round" in message
    assert "99" in message


@pytest.mark.parametrize("field", INTEGER_API_FIELDS)
def test_a_missing_integer_field_reports_its_exact_path(field: str) -> None:
    record = history_record()
    del record[field]

    with pytest.raises(FplApiPayloadError, match=rf"payload\.history\[0\]\.{field}"):
        extract({"history": [record]})


@pytest.mark.parametrize("field", DECIMAL_API_FIELDS)
def test_a_missing_decimal_field_reports_its_exact_path(field: str) -> None:
    record = history_record()
    del record[field]

    with pytest.raises(FplApiPayloadError, match=rf"payload\.history\[0\]\.{field}"):
        extract({"history": [record]})


@pytest.mark.parametrize("field", INTEGER_API_FIELDS)
def test_an_integer_field_rejects_a_string(field: str) -> None:
    record = history_record(**{field: "90"})

    with pytest.raises(FplApiPayloadError, match=rf"payload\.history\[0\]\.{field}"):
        extract({"history": [record]})


@pytest.mark.parametrize("field", DECIMAL_API_FIELDS)
def test_a_decimal_field_rejects_a_number_type(field: str) -> None:
    record = history_record(**{field: 1.5})

    with pytest.raises(FplApiPayloadError, match=rf"payload\.history\[0\]\.{field}"):
        extract({"history": [record]})


@pytest.mark.parametrize("value", [True, 1.5, "90", None])
def test_an_integer_field_rejects_every_non_integer_type(value: object) -> None:
    record = history_record(minutes=value)

    with pytest.raises(FplApiPayloadError, match=r"payload\.history\[0\]\.minutes"):
        extract({"history": [record]})


@pytest.mark.parametrize(
    "value",
    [1, 1.0, True, None, "", "not-a-number", "NaN", "Infinity"],
)
def test_a_decimal_field_rejects_non_decimal_strings_and_other_types(
    value: object,
) -> None:
    record = history_record(expected_goals=value)

    with pytest.raises(
        FplApiPayloadError, match=r"payload\.history\[0\]\.expected_goals"
    ):
        extract({"history": [record]})


def test_a_negative_count_is_rejected_even_when_aggregation_would_offset_it() -> None:
    payload = {
        "history": [
            history_record(round=1, minutes=-10),
            history_record(round=1, minutes=90),
        ]
    }

    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload)

    assert "payload.history[0]" in str(raised.value)
    assert isinstance(raised.value.__cause__, InvalidPlayerGameweekStats)


def test_a_negative_expected_value_is_rejected_by_the_domain() -> None:
    payload = {"history": [history_record(expected_goals="-0.1")]}

    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload)

    assert "payload.history[0]" in str(raised.value)
    assert isinstance(raised.value.__cause__, InvalidPlayerGameweekStats)


def test_negative_score_and_bps_values_are_preserved_not_clamped() -> None:
    payload = {"history": [history_record(total_points=-1, bps=-1)]}

    stats = extract(payload)[0]

    assert stats.total_points == -1
    assert stats.bps == -1


def test_extra_precision_and_signed_ict_values_are_preserved_exactly() -> None:
    payload = {
        "history": [
            history_record(
                expected_goals="0.1234",
                influence="-1.5",
                creativity="-0.25",
                threat="-2.0",
                ict_index="-0.123",
            )
        ]
    }

    stats = extract(payload)[0]

    assert stats.expected_goals == Decimal("0.1234")
    assert stats.influence == Decimal("-1.5")
    assert stats.creativity == Decimal("-0.25")
    assert stats.threat == Decimal("-2.0")
    assert stats.ict_index == Decimal("-0.123")


def test_unknown_history_fields_are_ignored() -> None:
    payload = {
        "history": [
            history_record(
                fixture=1,
                opponent_team=2,
                was_home=True,
                value=75,
                unknown_field="ignored",
            )
        ]
    }

    stats = extract(payload)

    assert len(stats) == 1
    assert stats[0].minutes_played == 60


def test_player_gameweek_stats_has_no_per_row_provenance_fields() -> None:
    names = {field.name for field in fields(PlayerGameweekStats)}

    assert not names & {
        "provider",
        "source",
        "source_url",
        "retrieved_at",
        "data_cutoff",
        "dataset_version",
        "quality",
        "snapshot",
    }


def test_extraction_does_not_mutate_its_inputs() -> None:
    payload = fixture_payload()
    before = copy.deepcopy(payload)
    gameweek_ids = dict(GAMEWEEK_IDS)

    extract(payload, gameweek_ids=gameweek_ids)

    assert payload == before
    assert gameweek_ids == GAMEWEEK_IDS


def test_player_season_id_must_be_a_uuid() -> None:
    with pytest.raises(ValueError, match="player_season_id"):
        extract(
            {"history": []},
            player_season_id="not-a-uuid",  # pyright: ignore[reportArgumentType]
        )


def test_gameweek_ids_must_be_a_mapping() -> None:
    with pytest.raises(ValueError, match="gameweek_ids"):
        extract(
            {"history": []},
            gameweek_ids=[1, 2],  # pyright: ignore[reportArgumentType]
        )


@pytest.mark.parametrize(
    "gameweek_ids",
    [
        {0: UUID(int=1)},
        {-1: UUID(int=1)},
        {True: UUID(int=1)},
        {1: "not-a-uuid"},
    ],
)
def test_gameweek_ids_must_map_positive_integers_to_uuids(
    gameweek_ids: object,
) -> None:
    with pytest.raises(ValueError, match="gameweek_ids"):
        extract(
            {"history": []},
            gameweek_ids=gameweek_ids,  # pyright: ignore[reportArgumentType]
        )


def test_id_factory_must_be_callable() -> None:
    with pytest.raises(ValueError, match="id_factory"):
        extract(
            {"history": []},
            id_factory=42,  # pyright: ignore[reportArgumentType]
        )

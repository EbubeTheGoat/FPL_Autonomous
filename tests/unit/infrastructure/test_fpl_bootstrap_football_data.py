"""Mapping and validation tests for ``bootstrap-static`` football data.

Only a captured or synthetic payload is used; the extractor never touches HTTP.
Fixture difficulty/result values and availability/news fields are deliberately
out of scope for issue 017 and must not appear in the mapping.
"""

from __future__ import annotations

from dataclasses import FrozenInstanceError, fields
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

import pytest
from tests.support.identity import InMemoryIdentityResolver

from fpl.application.ports.identity import IdentityEntityType
from fpl.domain.data_quality import DataQuality
from fpl.domain.football_data import Position, Season
from fpl.domain.provenance import DataSnapshot
from fpl.infrastructure.providers.bootstrap_data import (
    BOOTSTRAP_DATA_PROVIDER,
    IDENTITY_PROVIDER,
    BootstrapFootballData,
    extract_bootstrap_football_data,
)
from fpl.infrastructure.providers.fpl_api import FplApiPayloadError

SEASON = Season(id=UUID(int=7), label="2026/27")
RETRIEVED_AT = datetime(2026, 12, 9, 12, 0, tzinfo=UTC)
SNAPSHOT = DataSnapshot(
    id=UUID(int=8),
    provider=BOOTSTRAP_DATA_PROVIDER,
    retrieved_at=RETRIEVED_AT,
    data_cutoff=RETRIEVED_AT,
    dataset_version="test-dataset",
    quality=DataQuality.CONFIRMED,
)

DEFAULT_ELEMENT_TYPES = [
    {"id": 1, "singular_name_short": "GKP"},
    {"id": 2, "singular_name_short": "DEF"},
    {"id": 3, "singular_name_short": "MID"},
    {"id": 4, "singular_name_short": "FWD"},
]


def team(team_id: int = 1, name: str = "Alpha FC") -> dict[str, object]:
    return {"id": team_id, "name": name}


def element_type(type_id: int = 1, short_name: str = "GKP") -> dict[str, object]:
    return {"id": type_id, "singular_name_short": short_name}


def element(
    element_id: int = 10,
    *,
    web_name: str = "Keeper",
    team_id: int = 1,
    element_type_id: int = 1,
    now_cost: int = 45,
) -> dict[str, object]:
    return {
        "id": element_id,
        "web_name": web_name,
        "team": team_id,
        "element_type": element_type_id,
        "now_cost": now_cost,
    }


def event(
    event_id: int = 1,
    deadline: str = "2026-08-14T17:30:00Z",
) -> dict[str, object]:
    return {"id": event_id, "deadline_time": deadline}


def payload(
    *,
    teams: list[dict[str, object]] | None = None,
    element_types: list[dict[str, object]] | None = None,
    elements: list[dict[str, object]] | None = None,
    events: list[dict[str, object]] | None = None,
) -> dict[str, object]:
    data: dict[str, object] = {
        "teams": [team(1, "Alpha FC"), team(2, "Beta FC")],
        "element_types": list(DEFAULT_ELEMENT_TYPES),
        "elements": [element()],
        "events": [event()],
    }
    if teams is not None:
        data["teams"] = teams
    if element_types is not None:
        data["element_types"] = element_types
    if elements is not None:
        data["elements"] = elements
    if events is not None:
        data["events"] = events
    return data


def only(section: str, record: dict[str, object]) -> dict[str, object]:
    """Return a payload whose ``section`` contains exactly ``record``."""
    data = payload()
    data[section] = [record]
    return data


def extract(
    data: dict[str, object],
    *,
    resolver: InMemoryIdentityResolver | None = None,
) -> tuple[BootstrapFootballData, InMemoryIdentityResolver]:
    actual = InMemoryIdentityResolver() if resolver is None else resolver
    result = extract_bootstrap_football_data(
        data,
        season=SEASON,
        resolver=actual,
        snapshot=SNAPSHOT,
    )
    return result, actual


def test_clubs_are_mapped_from_official_teams() -> None:
    result, _ = extract(payload())

    assert [club.name for club in result.clubs] == ["Alpha FC", "Beta FC"]
    assert [dict(club.external_ids.values) for club in result.clubs] == [
        {"fpl": "1"},
        {"fpl": "2"},
    ]


def test_players_and_player_seasons_are_mapped_from_official_elements() -> None:
    elements = [
        element(
            10,
            web_name="Striker",
            team_id=2,
            element_type_id=4,
            now_cost=120,
        )
    ]
    result, _ = extract(payload(elements=elements))

    player = result.players[0]
    player_season = result.player_seasons[0]
    assert player.name == "Striker"
    assert dict(player.external_ids.values) == {"fpl": "10"}
    assert player_season.player_id == player.id
    assert player_season.season_id == SEASON.id
    assert player_season.club_id == result.clubs[1].id
    assert player_season.position is Position.FORWARD
    assert player_season.price == Decimal("12.0")


@pytest.mark.parametrize(
    ("short_name", "position"),
    [
        ("GKP", Position.GOALKEEPER),
        ("DEF", Position.DEFENDER),
        ("MID", Position.MIDFIELDER),
        ("FWD", Position.FORWARD),
    ],
)
def test_element_type_short_names_map_to_domain_positions(
    short_name: str,
    position: Position,
) -> None:
    result, _ = extract(
        payload(
            element_types=[element_type(1, short_name)],
            elements=[element(10, element_type_id=1)],
        )
    )

    assert result.player_seasons[0].position is position


def test_gameweeks_are_mapped_from_events_with_utc_deadlines() -> None:
    events = [
        event(1, "2026-08-14T17:30:00Z"),
        event(2, "2026-08-21T18:30:00+01:00"),
    ]
    result, _ = extract(payload(events=events))

    assert [gameweek.number for gameweek in result.gameweeks] == [1, 2]
    assert [gameweek.deadline for gameweek in result.gameweeks] == [
        datetime(2026, 8, 14, 17, 30, tzinfo=UTC),
        datetime(2026, 8, 21, 17, 30, tzinfo=UTC),
    ]
    assert all(gameweek.season_id == SEASON.id for gameweek in result.gameweeks)


def test_input_order_is_preserved() -> None:
    result, _ = extract(
        payload(
            teams=[team(2, "Beta FC"), team(1, "Alpha FC")],
            events=[event(5), event(3)],
        )
    )

    assert [club.name for club in result.clubs] == ["Beta FC", "Alpha FC"]
    assert [gameweek.number for gameweek in result.gameweeks] == [5, 3]


def test_identities_are_reused_across_repeated_ingestion() -> None:
    resolver = InMemoryIdentityResolver()
    first, _ = extract(payload(), resolver=resolver)
    second, _ = extract(payload(), resolver=resolver)

    assert [club.id for club in first.clubs] == [club.id for club in second.clubs]
    assert [player.id for player in first.players] == [
        player.id for player in second.players
    ]
    assert [record.id for record in first.player_seasons] == [
        record.id for record in second.player_seasons
    ]
    assert [gameweek.id for gameweek in first.gameweeks] == [
        gameweek.id for gameweek in second.gameweeks
    ]


def test_gameweek_and_player_season_identities_are_season_scoped() -> None:
    resolver = InMemoryIdentityResolver()
    first, _ = extract(payload(), resolver=resolver)
    other_season = Season(id=uuid4(), label="2027/28")

    second = extract_bootstrap_football_data(
        payload(),
        season=other_season,
        resolver=resolver,
        snapshot=SNAPSHOT,
    )

    assert first.gameweeks[0].id != second.gameweeks[0].id
    assert first.player_seasons[0].id != second.player_seasons[0].id
    assert first.clubs[0].id == second.clubs[0].id
    assert first.players[0].id == second.players[0].id


def test_club_identities_are_resolved_through_the_identity_port() -> None:
    result, resolver = extract(payload())
    key = (IdentityEntityType.CLUB, IDENTITY_PROVIDER, "1", None)

    assert result.clubs[0].id == resolver.identities[key]


def test_the_result_carries_only_the_agreed_entities() -> None:
    assert [record.name for record in fields(BootstrapFootballData)] == [
        "season",
        "snapshot",
        "clubs",
        "players",
        "player_seasons",
        "gameweeks",
    ]


def test_the_result_preserves_the_supplied_season_and_snapshot() -> None:
    result, _ = extract(payload())

    assert result.season is SEASON
    assert result.snapshot is SNAPSHOT


def test_the_result_is_immutable() -> None:
    result, _ = extract(payload())

    with pytest.raises(FrozenInstanceError):
        result.season = SEASON  # pyright: ignore[reportAttributeAccessIssue]


def test_a_non_mapping_payload_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract_bootstrap_football_data(
            [],  # pyright: ignore[reportArgumentType]
            season=SEASON,
            resolver=InMemoryIdentityResolver(),
            snapshot=SNAPSHOT,
        )

    assert "must be a mapping" in str(raised.value)


def test_a_non_season_context_is_rejected() -> None:
    with pytest.raises(ValueError):
        extract_bootstrap_football_data(
            payload(),
            season="2026/27",  # pyright: ignore[reportArgumentType]
            resolver=InMemoryIdentityResolver(),
            snapshot=SNAPSHOT,
        )


def test_a_non_snapshot_context_is_rejected() -> None:
    with pytest.raises(ValueError):
        extract_bootstrap_football_data(
            payload(),
            season=SEASON,
            resolver=InMemoryIdentityResolver(),
            snapshot="snapshot",  # pyright: ignore[reportArgumentType]
        )


@pytest.mark.parametrize("section", ["teams", "element_types", "elements", "events"])
def test_a_missing_required_section_is_rejected(section: str) -> None:
    data = payload()
    del data[section]

    with pytest.raises(FplApiPayloadError) as raised:
        extract(data)

    assert f"payload.{section}" in str(raised.value)


@pytest.mark.parametrize("section", ["teams", "element_types", "elements", "events"])
def test_a_non_list_section_is_rejected(section: str) -> None:
    data = payload()
    data[section] = {}

    with pytest.raises(FplApiPayloadError) as raised:
        extract(data)

    assert f"payload.{section} must be a list" in str(raised.value)


@pytest.mark.parametrize("section", ["teams", "element_types", "elements", "events"])
def test_a_non_mapping_entry_is_rejected(section: str) -> None:
    data = payload()
    data[section] = ["not a record"]

    with pytest.raises(FplApiPayloadError) as raised:
        extract(data)

    assert f"payload.{section}[0] must be a mapping" in str(raised.value)


@pytest.mark.parametrize("field_name", ["id", "name"])
def test_a_missing_required_team_field_is_rejected(field_name: str) -> None:
    record = team()
    del record[field_name]

    with pytest.raises(FplApiPayloadError) as raised:
        extract(only("teams", record))

    assert f"payload.teams[0].{field_name}" in str(raised.value)


@pytest.mark.parametrize("name", ["", "   "])
def test_a_blank_club_name_is_rejected(name: str) -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(only("teams", team(1, name)))

    assert "payload.teams[0].name must be a non-blank string" in str(raised.value)


@pytest.mark.parametrize("value", [True, 1.5, "1", None])
def test_a_non_integer_club_id_is_rejected(value: object) -> None:
    record = team()
    record["id"] = value

    with pytest.raises(FplApiPayloadError) as raised:
        extract(only("teams", record))

    assert "payload.teams[0].id must be an integer" in str(raised.value)


@pytest.mark.parametrize("value", [0, -1])
def test_a_non_positive_club_id_is_rejected(value: int) -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(only("teams", team(value)))

    assert "payload.teams[0].id must be a positive integer" in str(raised.value)


def test_a_duplicate_club_id_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(teams=[team(1, "Alpha FC"), team(1, "Alpha Again")]))

    assert "duplicates club identifier 1" in str(raised.value)


@pytest.mark.parametrize("field_name", ["id", "singular_name_short"])
def test_a_missing_required_element_type_field_is_rejected(field_name: str) -> None:
    record = element_type()
    del record[field_name]

    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(element_types=[record]))

    assert f"payload.element_types[0].{field_name}" in str(raised.value)


def test_an_unsupported_element_type_short_name_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(element_types=[element_type(1, "COACH")]))

    assert "is not a supported position" in str(raised.value)


def test_a_duplicate_element_type_id_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(element_types=[element_type(1), element_type(1)]))

    assert "duplicates element type identifier 1" in str(raised.value)


@pytest.mark.parametrize(
    "field_name",
    ["id", "web_name", "team", "element_type", "now_cost"],
)
def test_a_missing_required_element_field_is_rejected(field_name: str) -> None:
    record = element()
    del record[field_name]

    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(elements=[record]))

    assert f"payload.elements[0].{field_name}" in str(raised.value)


@pytest.mark.parametrize("name", ["", "   "])
def test_a_blank_player_name_is_rejected(name: str) -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(elements=[element(10, web_name=name)]))

    assert "payload.elements[0].web_name must be a non-blank string" in str(
        raised.value
    )


def test_an_element_referencing_an_unknown_club_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(elements=[element(10, team_id=99)]))

    assert "payload.elements[0].team refers to unknown club 99" in str(raised.value)


def test_an_element_referencing_an_unknown_element_type_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(elements=[element(10, element_type_id=9)]))

    assert "payload.elements[0].element_type refers to unknown element type 9" in str(
        raised.value
    )


@pytest.mark.parametrize("value", [True, "45", 45.5, None])
def test_a_non_integer_price_is_rejected(value: object) -> None:
    record = element()
    record["now_cost"] = value

    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(elements=[record]))

    assert "payload.elements[0].now_cost must be an integer" in str(raised.value)


@pytest.mark.parametrize("value", [0, -5])
def test_a_non_positive_price_is_rejected(value: int) -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(elements=[element(10, now_cost=value)]))

    assert "payload.elements[0].now_cost must be a positive integer" in str(
        raised.value
    )


def test_a_duplicate_player_id_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(elements=[element(10), element(10)]))

    assert "duplicates player identifier 10" in str(raised.value)


@pytest.mark.parametrize("field_name", ["id", "deadline_time"])
def test_a_missing_required_event_field_is_rejected(field_name: str) -> None:
    record = event()
    del record[field_name]

    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(events=[record]))

    assert f"payload.events[0].{field_name}" in str(raised.value)


@pytest.mark.parametrize(
    "value",
    [None, 123, "", "not-a-timestamp", "2026-13-01T00:00:00Z"],
)
def test_an_invalid_deadline_is_rejected(value: object) -> None:
    record = event()
    record["deadline_time"] = value

    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(events=[record]))

    assert "payload.events[0].deadline_time" in str(raised.value)


def test_a_naive_deadline_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(events=[event(1, "2026-08-14T17:30:00")]))

    assert "payload.events[0].deadline_time must be timezone-aware" in str(raised.value)


def test_a_duplicate_event_id_is_rejected() -> None:
    with pytest.raises(FplApiPayloadError) as raised:
        extract(payload(events=[event(1), event(1)]))

    assert "duplicates event identifier 1" in str(raised.value)


def test_a_malformed_payload_creates_no_identities() -> None:
    resolver = InMemoryIdentityResolver()

    with pytest.raises(FplApiPayloadError):
        extract(payload(elements=[element(10, team_id=99)]), resolver=resolver)

    assert resolver.identities == {}

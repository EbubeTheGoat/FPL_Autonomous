"""Ingest official ``bootstrap-static`` data into football-data records.

Retrieval and interpretation stay separate. :func:`ingest_bootstrap_football_data`
retrieves one payload through the reviewed :class:`BootstrapStaticClient`, while
:func:`extract_bootstrap_football_data` maps an already-retrieved mapping and
never touches HTTP. Tests therefore run offline against a captured payload.

Only the agreed sections are interpreted: ``teams`` become :class:`Club`,
``element_types`` and ``elements`` become :class:`Player` and
:class:`PlayerSeason`, and ``events`` become :class:`Gameweek`. Fixture data and
player availability/news fields are deliberately not mapped here; both are
tracked separately and remain undecided.

Validation runs to completion before any identity is resolved, so a malformed
payload never creates partial identities.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fpl.application.ports.identity import IdentityEntityType, IdentityResolver
from fpl.domain.data_quality import DataQuality
from fpl.domain.football_data import (
    Club,
    Gameweek,
    Player,
    PlayerSeason,
    Position,
    Season,
    price_from_api_now_cost,
)
from fpl.domain.identity import ExternalIdentifiers
from fpl.domain.provenance import DataSnapshot
from fpl.infrastructure.providers.fpl_api import (
    BootstrapStaticClient,
    BootstrapStaticResult,
    FplApiPayloadError,
)

__all__ = [
    "BOOTSTRAP_DATA_PROVIDER",
    "IDENTITY_PROVIDER",
    "BootstrapFootballData",
    "extract_bootstrap_football_data",
    "ingest_bootstrap_football_data",
]

# The provider identifier matches the provenance used for season rules.
BOOTSTRAP_DATA_PROVIDER = "official-fpl-api"
IDENTITY_PROVIDER = "fpl"

_POSITION_BY_SHORT_NAME = {
    "GKP": Position.GOALKEEPER,
    "DEF": Position.DEFENDER,
    "MID": Position.MIDFIELDER,
    "FWD": Position.FORWARD,
}


@dataclass(frozen=True)
class BootstrapFootballData:
    """Validated football-data records produced from one bootstrap payload."""

    season: Season
    snapshot: DataSnapshot
    clubs: tuple[Club, ...]
    players: tuple[Player, ...]
    player_seasons: tuple[PlayerSeason, ...]
    gameweeks: tuple[Gameweek, ...]


@dataclass(frozen=True)
class _ClubValues:
    external_id: str
    name: str


@dataclass(frozen=True)
class _PlayerValues:
    external_id: str
    name: str
    club_external_id: str
    position: Position
    price: Decimal


@dataclass(frozen=True)
class _GameweekValues:
    external_id: str
    number: int
    deadline: datetime


def ingest_bootstrap_football_data(
    client: BootstrapStaticClient,
    *,
    season: Season,
    resolver: IdentityResolver,
    dataset_version: str,
    quality: DataQuality = DataQuality.CONFIRMED,
    data_cutoff: datetime | None = None,
    snapshot_id_factory: Callable[[], UUID] | None = None,
) -> BootstrapFootballData:
    """Retrieve one bootstrap payload and map it into football-data records.

    One :class:`DataSnapshot` describes the single retrieved payload. The
    caller supplies ``dataset_version`` because the dataset version/content-hash
    scheme is not settled; when ``data_cutoff`` is omitted it defaults to the
    retrieval time, because the payload carries no dataset-level timestamp.
    """
    if snapshot_id_factory is not None and not callable(snapshot_id_factory):
        raise ValueError("snapshot_id_factory must be callable")

    retrieved = client.retrieve()
    snapshot = _snapshot_for(
        retrieved,
        dataset_version=dataset_version,
        quality=quality,
        data_cutoff=data_cutoff,
        snapshot_id_factory=snapshot_id_factory,
    )
    return extract_bootstrap_football_data(
        retrieved.payload,
        season=season,
        resolver=resolver,
        snapshot=snapshot,
    )


def _snapshot_for(
    retrieved: BootstrapStaticResult,
    *,
    dataset_version: str,
    quality: DataQuality,
    data_cutoff: datetime | None,
    snapshot_id_factory: Callable[[], UUID] | None,
) -> DataSnapshot:
    factory = uuid4 if snapshot_id_factory is None else snapshot_id_factory
    return DataSnapshot(
        id=factory(),
        provider=BOOTSTRAP_DATA_PROVIDER,
        retrieved_at=retrieved.retrieved_at,
        data_cutoff=retrieved.retrieved_at if data_cutoff is None else data_cutoff,
        dataset_version=dataset_version,
        quality=quality,
    )


def extract_bootstrap_football_data(
    payload: Mapping[str, object],
    *,
    season: Season,
    resolver: IdentityResolver,
    snapshot: DataSnapshot,
) -> BootstrapFootballData:
    """Map an already-retrieved bootstrap payload into football-data records."""
    if not isinstance(season, Season):
        raise ValueError("season must be a Season value")
    if not isinstance(snapshot, DataSnapshot):
        raise ValueError("snapshot must be a DataSnapshot value")
    if not isinstance(payload, Mapping):
        raise FplApiPayloadError("The FPL API payload must be a mapping")

    club_values = _club_values(payload)
    position_by_type_id = _element_type_values(payload)
    player_values = _player_values(
        payload,
        club_ids={club.external_id for club in club_values},
        position_by_type_id=position_by_type_id,
    )
    gameweek_values = _gameweek_values(payload)

    internal_club_ids: dict[str, UUID] = {}
    clubs: list[Club] = []
    for values in club_values:
        identity = _resolve(IdentityEntityType.CLUB, values.external_id, resolver)
        internal_club_ids[values.external_id] = identity
        clubs.append(
            Club(
                id=identity,
                name=values.name,
                external_ids=ExternalIdentifiers({"fpl": values.external_id}),
            )
        )

    internal_player_ids: dict[str, UUID] = {}
    players: list[Player] = []
    for values in player_values:
        identity = _resolve(IdentityEntityType.PLAYER, values.external_id, resolver)
        internal_player_ids[values.external_id] = identity
        players.append(
            Player(
                id=identity,
                name=values.name,
                external_ids=ExternalIdentifiers({"fpl": values.external_id}),
            )
        )

    player_seasons = tuple(
        PlayerSeason(
            id=resolver.resolve(
                IdentityEntityType.PLAYER_SEASON,
                provider=IDENTITY_PROVIDER,
                external_id=values.external_id,
                season_id=season.id,
            ),
            player_id=internal_player_ids[values.external_id],
            season_id=season.id,
            club_id=internal_club_ids[values.club_external_id],
            position=values.position,
            price=values.price,
        )
        for values in player_values
    )

    gameweeks = tuple(
        Gameweek(
            id=resolver.resolve(
                IdentityEntityType.GAMEWEEK,
                provider=IDENTITY_PROVIDER,
                external_id=values.external_id,
                season_id=season.id,
            ),
            season_id=season.id,
            number=values.number,
            deadline=values.deadline,
        )
        for values in gameweek_values
    )

    return BootstrapFootballData(
        season=season,
        snapshot=snapshot,
        clubs=tuple(clubs),
        players=tuple(players),
        player_seasons=player_seasons,
        gameweeks=gameweeks,
    )


def _resolve(
    entity_type: IdentityEntityType,
    external_id: str,
    resolver: IdentityResolver,
) -> UUID:
    return resolver.resolve(
        entity_type,
        provider=IDENTITY_PROVIDER,
        external_id=external_id,
    )


def _section(
    payload: Mapping[str, object],
    name: str,
) -> tuple[Mapping[str, object], ...]:
    if name not in payload:
        raise FplApiPayloadError(f"Missing required API field payload.{name}")
    value = payload[name]
    if not isinstance(value, list):
        raise FplApiPayloadError(f"payload.{name} must be a list")
    return tuple(
        _mapping_entry(entry, f"payload.{name}[{index}]")
        for index, entry in enumerate(value)
    )


def _mapping_entry(value: object, path: str) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise FplApiPayloadError(f"{path} must be a mapping")
    return value


def _required(record: Mapping[str, object], key: str, path: str) -> object:
    if key not in record:
        raise FplApiPayloadError(f"Missing required API field {path}.{key}")
    return record[key]


def _positive_integer(record: Mapping[str, object], key: str, path: str) -> int:
    value = _required(record, key, path)
    if isinstance(value, bool) or not isinstance(value, int):
        raise FplApiPayloadError(f"{path}.{key} must be an integer")
    if value < 1:
        raise FplApiPayloadError(f"{path}.{key} must be a positive integer")
    return value


def _text(record: Mapping[str, object], key: str, path: str) -> str:
    value = _required(record, key, path)
    if not isinstance(value, str) or not value.strip():
        raise FplApiPayloadError(f"{path}.{key} must be a non-blank string")
    return value


def _timestamp(record: Mapping[str, object], key: str, path: str) -> datetime:
    value = _required(record, key, path)
    if not isinstance(value, str) or not value:
        raise FplApiPayloadError(f"{path}.{key} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        message = f"{path}.{key} must be an ISO-8601 timestamp"
        raise FplApiPayloadError(message) from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise FplApiPayloadError(f"{path}.{key} must be timezone-aware")
    return parsed.astimezone(UTC)


def _unique(
    seen: set[int],
    identifier: int,
    *,
    kind: str,
    section: str,
    index: int,
) -> None:
    if identifier in seen:
        raise FplApiPayloadError(
            f"payload.{section}[{index}] duplicates {kind} identifier {identifier}"
        )
    seen.add(identifier)


def _club_values(payload: Mapping[str, object]) -> tuple[_ClubValues, ...]:
    records = _section(payload, "teams")
    seen: set[int] = set()
    clubs: list[_ClubValues] = []
    for index, record in enumerate(records):
        path = f"payload.teams[{index}]"
        team_id = _positive_integer(record, "id", path)
        _unique(seen, team_id, kind="club", section="teams", index=index)
        clubs.append(
            _ClubValues(
                external_id=str(team_id),
                name=_text(record, "name", path),
            )
        )
    return tuple(clubs)


def _element_type_values(
    payload: Mapping[str, object],
) -> Mapping[int, Position]:
    records = _section(payload, "element_types")
    seen: set[int] = set()
    positions: dict[int, Position] = {}
    for index, record in enumerate(records):
        path = f"payload.element_types[{index}]"
        type_id = _positive_integer(record, "id", path)
        _unique(
            seen,
            type_id,
            kind="element type",
            section="element_types",
            index=index,
        )
        short_name = _text(record, "singular_name_short", path)
        position = _POSITION_BY_SHORT_NAME.get(short_name)
        if position is None:
            raise FplApiPayloadError(
                f"{path}.singular_name_short {short_name!r} "
                "is not a supported position"
            )
        positions[type_id] = position
    return positions


def _player_values(
    payload: Mapping[str, object],
    *,
    club_ids: set[str],
    position_by_type_id: Mapping[int, Position],
) -> tuple[_PlayerValues, ...]:
    records = _section(payload, "elements")
    seen: set[int] = set()
    players: list[_PlayerValues] = []
    for index, record in enumerate(records):
        path = f"payload.elements[{index}]"
        element_id = _positive_integer(record, "id", path)
        _unique(seen, element_id, kind="player", section="elements", index=index)
        name = _text(record, "web_name", path)

        team_id = _positive_integer(record, "team", path)
        if str(team_id) not in club_ids:
            raise FplApiPayloadError(f"{path}.team refers to unknown club {team_id}")

        type_id = _positive_integer(record, "element_type", path)
        position = position_by_type_id.get(type_id)
        if position is None:
            raise FplApiPayloadError(
                f"{path}.element_type refers to unknown element type {type_id}"
            )

        now_cost = _positive_integer(record, "now_cost", path)
        players.append(
            _PlayerValues(
                external_id=str(element_id),
                name=name,
                club_external_id=str(team_id),
                position=position,
                price=price_from_api_now_cost(now_cost),
            )
        )
    return tuple(players)


def _gameweek_values(
    payload: Mapping[str, object],
) -> tuple[_GameweekValues, ...]:
    records = _section(payload, "events")
    seen: set[int] = set()
    gameweeks: list[_GameweekValues] = []
    for index, record in enumerate(records):
        path = f"payload.events[{index}]"
        event_id = _positive_integer(record, "id", path)
        _unique(seen, event_id, kind="event", section="events", index=index)
        gameweeks.append(
            _GameweekValues(
                external_id=str(event_id),
                number=event_id,
                deadline=_timestamp(record, "deadline_time", path),
            )
        )
    return tuple(gameweeks)

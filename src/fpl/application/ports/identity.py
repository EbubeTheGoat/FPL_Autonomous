"""Lookup-or-create internal identity for externally identified records.

Ingestion retrieves provider identifiers (for example an FPL element id) but
domain entities own internal UUID identities. This port separates the two: a
persistence adapter can later map provider identifiers onto stored identities,
while ingestion only asks for the identity of one external record.

The port deliberately says nothing about how identities are stored or whether
new identities are persisted. It only guarantees that repeated resolution of the
same provider record returns the same internal identity. Records that are scoped
to a season (player seasons and gameweeks) must also pass that season, because
provider identifiers such as event numbers repeat across seasons.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Protocol
from uuid import UUID


class IdentityEntityType(StrEnum):
    """The kind of domain entity an external identifier refers to."""

    CLUB = "club"
    PLAYER = "player"
    PLAYER_SEASON = "player-season"
    GAMEWEEK = "gameweek"


class IdentityResolver(Protocol):
    """Resolve provider identifiers to stable internal identities."""

    def resolve(
        self,
        entity_type: IdentityEntityType,
        *,
        provider: str,
        external_id: str,
        season_id: UUID | None = None,
    ) -> UUID:
        """Return the internal identity, creating one when it is unknown.

        ``season_id`` scopes providers whose identifiers repeat per season. It
        must be supplied for :attr:`IdentityEntityType.PLAYER_SEASON` and
        :attr:`IdentityEntityType.GAMEWEEK`.
        """
        ...

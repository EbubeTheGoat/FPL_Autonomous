"""In-memory identity resolution for offline adapter tests.

The production identity store is a persistence concern (issue 019). Tests only
need a deterministic lookup-or-create implementation that survives repeated
ingestion within one test.
"""

from __future__ import annotations

from collections.abc import Callable
from uuid import UUID, uuid4

from fpl.application.ports.identity import IdentityEntityType

IdentityKey = tuple[IdentityEntityType, str, str, UUID | None]


class InMemoryIdentityResolver:
    """A deterministic in-memory implementation of the identity port."""

    def __init__(self, id_factory: Callable[[], UUID] | None = None) -> None:
        self._id_factory = uuid4 if id_factory is None else id_factory
        self.identities: dict[IdentityKey, UUID] = {}

    def resolve(
        self,
        entity_type: IdentityEntityType,
        *,
        provider: str,
        external_id: str,
        season_id: UUID | None = None,
    ) -> UUID:
        key = (entity_type, provider, external_id, season_id)
        identity = self.identities.get(key)
        if identity is None:
            identity = self._id_factory()
            self.identities[key] = identity
        return identity

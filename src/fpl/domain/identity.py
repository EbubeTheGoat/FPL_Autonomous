"""External provider identity mapping.

Domain entities own an internal UUID identity. External provider identifiers,
such as an FPL element or club identifier, are mapped onto that identity rather
than becoming the identity itself.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType

from fpl.domain.errors import DomainError


class ExternalIdentityError(DomainError):
    """Base class for external-identifier violations."""


class InvalidExternalIdentifier(ExternalIdentityError):
    """Raised when an external provider identifier is malformed."""


class MissingExternalIdentifier(ExternalIdentityError):
    """Raised when a required external provider identifier is absent."""


@dataclass(frozen=True)
class ExternalIdentifiers:
    """Immutable mapping of provider name to provider-specific identifier."""

    values: Mapping[str, str]

    def __post_init__(self) -> None:
        snapshot = dict(self.values)
        for provider, identifier in snapshot.items():
            if not provider.strip():
                raise InvalidExternalIdentifier(
                    "External identifier provider must not be blank"
                )
            if not identifier.strip():
                raise InvalidExternalIdentifier(
                    f"External identifier for provider {provider!r} must not be blank"
                )
        object.__setattr__(self, "values", MappingProxyType(snapshot))

    def require(self, provider: str) -> str:
        """Return the identifier for ``provider`` or raise when it is absent."""
        try:
            return self.values[provider]
        except KeyError:
            raise MissingExternalIdentifier(
                f"No external identifier is registered for provider {provider!r}"
            ) from None

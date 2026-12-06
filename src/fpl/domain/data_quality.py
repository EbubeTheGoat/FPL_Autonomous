"""Explicit data-quality states.

The states keep confirmed, stale and missing information distinguishable so
that callers never treat unknown data as confirmed. Freshness thresholds are
business rules and are intentionally not defined here.
"""

from __future__ import annotations

from enum import Enum

from fpl.domain.errors import DomainError


class UnknownDataQuality(DomainError):
    """Raised when a value is not one of the defined data-quality states."""


class DataQuality(Enum):
    """Quality of a piece of information relative to its source."""

    CONFIRMED = "confirmed"
    STALE = "stale"
    MISSING = "missing"

    @property
    def is_confirmed(self) -> bool:
        """Whether the information has been verified from a source."""
        return self is DataQuality.CONFIRMED

    @classmethod
    def from_value(cls, value: str) -> DataQuality:
        """Return the state matching ``value`` or reject unknown states."""
        try:
            return cls(value)
        except ValueError:
            raise UnknownDataQuality(
                f"{value!r} is not a known data-quality state"
            ) from None

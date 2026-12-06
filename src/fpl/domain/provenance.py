"""Provenance for data used by predictions.

A :class:`DataSnapshot` identifies the dataset used to produce predictions.
It does not contain the dataset itself; it records enough information to
identify and assess the data used at a particular cutoff.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from fpl.domain.data_quality import DataQuality
from fpl.domain.errors import DomainError


class InvalidDataSnapshot(DomainError):
    """Raised when snapshot provenance is malformed."""


def _as_utc(value: datetime, field_name: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise InvalidDataSnapshot(f"{field_name} must be timezone-aware")
    return value.astimezone(UTC)


def _require_text(value: str, field_name: str) -> str:
    if not value.strip():
        raise InvalidDataSnapshot(f"{field_name} must not be blank")
    return value


@dataclass(frozen=True)
class DataSnapshot:
    """Immutable provenance for one dataset used by a prediction run.

    ``dataset_version`` holds either a dataset version label or a content
    hash. ``quality`` records whether the information is confirmed, stale or
    missing.
    """

    id: UUID
    provider: str
    retrieved_at: datetime
    data_cutoff: datetime
    dataset_version: str
    quality: DataQuality

    def __post_init__(self) -> None:
        _require_text(self.provider, "Data provider")
        _require_text(self.dataset_version, "Dataset version")
        object.__setattr__(
            self,
            "retrieved_at",
            _as_utc(self.retrieved_at, "Retrieval timestamp"),
        )
        object.__setattr__(
            self,
            "data_cutoff",
            _as_utc(self.data_cutoff, "Data cutoff timestamp"),
        )
        if not isinstance(self.quality, DataQuality):
            raise InvalidDataSnapshot("Snapshot quality must be a data-quality state")

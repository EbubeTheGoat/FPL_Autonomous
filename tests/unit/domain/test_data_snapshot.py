from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone
from typing import cast
from uuid import uuid4

import pytest

from fpl.domain.data_quality import DataQuality
from fpl.domain.provenance import (
    DataSnapshot,
    InvalidDataSnapshot,
)


def _set_attribute(instance: object, name: str, value: object) -> None:
    setattr(instance, name, value)


def make_snapshot(**overrides: object) -> DataSnapshot:
    values: dict[str, object] = {
        "id": uuid4(),
        "provider": "official-fpl",
        "retrieved_at": datetime(2026, 8, 15, 10, 5, tzinfo=UTC),
        "data_cutoff": datetime(2026, 8, 15, 10, 0, tzinfo=UTC),
        "dataset_version": "sha256:abc123",
        "quality": DataQuality.CONFIRMED,
    }
    values.update(overrides)
    return DataSnapshot(**values)  # type: ignore[arg-type]


def test_snapshot_preserves_provenance_identity_and_quality() -> None:
    snapshot_id = uuid4()

    snapshot = make_snapshot(id=snapshot_id)

    assert snapshot.id == snapshot_id
    assert snapshot.provider == "official-fpl"
    assert snapshot.retrieved_at == datetime(2026, 8, 15, 10, 5, tzinfo=UTC)
    assert snapshot.data_cutoff == datetime(2026, 8, 15, 10, 0, tzinfo=UTC)
    assert snapshot.dataset_version == "sha256:abc123"
    assert snapshot.quality is DataQuality.CONFIRMED


def test_snapshot_timestamps_are_normalised_to_utc() -> None:
    local_offset = timezone(timedelta(hours=2))

    snapshot = make_snapshot(
        retrieved_at=datetime(2026, 8, 15, 12, 5, tzinfo=local_offset),
        data_cutoff=datetime(2026, 8, 15, 12, 0, tzinfo=local_offset),
    )

    assert snapshot.retrieved_at == datetime(2026, 8, 15, 10, 5, tzinfo=UTC)
    assert snapshot.data_cutoff == datetime(2026, 8, 15, 10, 0, tzinfo=UTC)


@pytest.mark.parametrize("field", ["provider", "dataset_version"])
def test_required_text_fields_must_not_be_blank(field: str) -> None:
    with pytest.raises(InvalidDataSnapshot):
        make_snapshot(**{field: "   "})


def test_retrieval_timestamp_must_be_timezone_aware() -> None:
    with pytest.raises(InvalidDataSnapshot):
        make_snapshot(retrieved_at=datetime(2026, 8, 15, 10, 5))


def test_cutoff_timestamp_must_be_timezone_aware() -> None:
    with pytest.raises(InvalidDataSnapshot):
        make_snapshot(data_cutoff=datetime(2026, 8, 15, 10, 0))


def test_snapshot_rejects_an_unknown_quality_state() -> None:
    with pytest.raises(InvalidDataSnapshot):
        make_snapshot(quality=cast(DataQuality, "assumed"))


def test_snapshot_is_immutable() -> None:
    snapshot = make_snapshot()

    with pytest.raises(AttributeError):
        _set_attribute(snapshot, "provider", "other")

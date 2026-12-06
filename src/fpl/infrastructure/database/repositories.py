"""SQLAlchemy repositories for versioned season rules and audit failures."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import fields
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from fpl.application.ports.season_rules import SeasonRulesValidationFailure
from fpl.domain.football_data import (
    ChipRules,
    InvalidSeasonRules,
    LineupRules,
    RuleFieldProvenance,
    RuleValueSource,
    ScoringRules,
    SeasonRules,
    SeasonRuleSet,
    SeasonRulesNotFound,
    SeasonRulesReference,
    SeasonRulesSource,
    SeasonRulesVersionConflict,
    SquadRules,
    TransferRules,
)
from fpl.infrastructure.database.models import (
    SeasonRulesProvenanceRow,
    SeasonRulesRow,
    SeasonRulesValidationFailureRow,
)

_RULE_GROUPS: tuple[tuple[str, type[Any]], ...] = (
    ("squad", SquadRules),
    ("lineup", LineupRules),
    ("transfers", TransferRules),
    ("chips", ChipRules),
    ("scoring", ScoringRules),
)


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _utc_optional(value: datetime | None) -> datetime | None:
    return None if value is None else _utc(value)


def _rules_document(rules: SeasonRuleSet) -> dict[str, dict[str, object]]:
    return {
        group_name: {
            rule_field.name: getattr(getattr(rules, group_name), rule_field.name)
            for rule_field in fields(group_type)
        }
        for group_name, group_type in _RULE_GROUPS
    }


def _rules_from_document(document: Mapping[str, Any]) -> SeasonRuleSet:
    try:
        return SeasonRuleSet(
            squad=SquadRules(**cast(Any, document["squad"])),
            lineup=LineupRules(**cast(Any, document["lineup"])),
            transfers=TransferRules(**cast(Any, document["transfers"])),
            chips=ChipRules(**cast(Any, document["chips"])),
            scoring=ScoringRules(**cast(Any, document["scoring"])),
        )
    except (KeyError, TypeError, InvalidSeasonRules) as exc:
        raise InvalidSeasonRules(f"Stored season rules are invalid: {exc}") from exc


def _to_domain(row: SeasonRulesRow) -> SeasonRules:
    source: SeasonRulesSource | None = None
    if row.provider is not None:
        if row.endpoint is None or row.retrieved_at is None:
            raise InvalidSeasonRules("Stored season rules source is incomplete")
        source = SeasonRulesSource(
            provider=row.provider,
            endpoint=row.endpoint,
            retrieved_at=_utc(row.retrieved_at),
            payload_version=row.payload_version,
        )

    return SeasonRules(
        season_id=row.season_id,
        version=row.version,
        rules=_rules_from_document(row.rules),
        source=source,
        effective_from=_utc_optional(row.effective_from),
        effective_until=_utc_optional(row.effective_until),
        change_summary=tuple(row.change_summary),
        provenance=tuple(
            RuleFieldProvenance(
                field=entry.field,
                source=RuleValueSource(entry.source),
            )
            for entry in row.provenance
        ),
    )


class SqlAlchemySeasonRulesRepository:
    """Persist immutable season-rules versions through a session."""

    def __init__(self, session: Session) -> None:
        if not isinstance(session, Session):
            raise TypeError("session must be a SQLAlchemy Session")
        self._session = session

    def get(self, reference: SeasonRulesReference) -> SeasonRules:
        row = self._session.get(
            SeasonRulesRow,
            (reference.season_id, reference.version),
            options=[selectinload(SeasonRulesRow.provenance)],
        )
        if row is None:
            raise SeasonRulesNotFound(
                f"SeasonRules version {reference.version} is not stored"
            )
        return _to_domain(row)

    def latest(self, season_id: UUID) -> SeasonRules:
        row = self._session.scalars(
            select(SeasonRulesRow)
            .where(SeasonRulesRow.season_id == season_id)
            .order_by(SeasonRulesRow.version.desc())
            .limit(1)
            .options(selectinload(SeasonRulesRow.provenance))
        ).first()
        if row is None:
            raise SeasonRulesNotFound(
                f"No SeasonRules are stored for season {season_id}"
            )
        return _to_domain(row)

    def add(self, rules: SeasonRules) -> None:
        if not isinstance(rules, SeasonRules):
            raise TypeError("rules must be a SeasonRules value")

        latest_version = self._session.scalar(
            select(func.max(SeasonRulesRow.version)).where(
                SeasonRulesRow.season_id == rules.season_id
            )
        )
        expected_version = 1 if latest_version is None else latest_version + 1
        if rules.version != expected_version:
            raise SeasonRulesVersionConflict(
                f"The next SeasonRules version must be {expected_version}"
            )

        source = rules.source
        row = SeasonRulesRow(
            season_id=rules.season_id,
            version=rules.version,
            rules=_rules_document(rules.rules),
            provider=None if source is None else source.provider,
            endpoint=None if source is None else source.endpoint,
            retrieved_at=None if source is None else source.retrieved_at,
            payload_version=None if source is None else source.payload_version,
            effective_from=rules.effective_from,
            effective_until=rules.effective_until,
            change_summary=list(rules.change_summary),
        )
        row.provenance = [
            SeasonRulesProvenanceRow(
                season_id=rules.season_id,
                version=rules.version,
                field=entry.field,
                source=entry.source.value,
                position=position,
            )
            for position, entry in enumerate(rules.provenance)
        ]
        self._session.add(row)
        try:
            self._session.flush()
        except IntegrityError as exc:
            raise SeasonRulesVersionConflict(
                f"SeasonRules version {rules.version} could not be appended"
            ) from exc

    def list_versions(self, season_id: UUID) -> tuple[SeasonRules, ...]:
        rows = self._session.scalars(
            select(SeasonRulesRow)
            .where(SeasonRulesRow.season_id == season_id)
            .order_by(SeasonRulesRow.version)
            .options(selectinload(SeasonRulesRow.provenance))
        ).all()
        return tuple(_to_domain(row) for row in rows)


class SqlAlchemySeasonRulesValidationFailureRepository:
    """Persist rejected rules retrievals for audit and reporting."""

    def __init__(self, session: Session) -> None:
        if not isinstance(session, Session):
            raise TypeError("session must be a SQLAlchemy Session")
        self._session = session

    def add(self, failure: SeasonRulesValidationFailure) -> None:
        if not isinstance(failure, SeasonRulesValidationFailure):
            raise TypeError("failure must be a SeasonRulesValidationFailure value")

        self._session.add(
            SeasonRulesValidationFailureRow(
                season_id=failure.season_id,
                provider=failure.source.provider,
                endpoint=failure.source.endpoint,
                retrieved_at=failure.source.retrieved_at,
                payload_version=failure.source.payload_version,
                reason=failure.reason,
                attempted_version=failure.attempted_version,
                payload_fingerprint=failure.payload_fingerprint,
            )
        )
        self._session.flush()

    def list_for_season(
        self,
        season_id: UUID,
    ) -> tuple[SeasonRulesValidationFailure, ...]:
        rows = self._session.scalars(
            select(SeasonRulesValidationFailureRow)
            .where(SeasonRulesValidationFailureRow.season_id == season_id)
            .order_by(SeasonRulesValidationFailureRow.id)
        ).all()
        return tuple(
            SeasonRulesValidationFailure(
                season_id=row.season_id,
                source=SeasonRulesSource(
                    provider=row.provider,
                    endpoint=row.endpoint,
                    retrieved_at=_utc(row.retrieved_at),
                    payload_version=row.payload_version,
                ),
                reason=row.reason,
                attempted_version=row.attempted_version,
                payload_fingerprint=row.payload_fingerprint,
            )
            for row in rows
        )

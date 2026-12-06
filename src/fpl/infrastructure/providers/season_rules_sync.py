"""Compose the reviewed supplement, the live API check and rules publication.

The application workflow in :mod:`fpl.application.season_rules` knows how to
validate and publish rules, but it deliberately does not know where a
supplement or API values come from. This provider-level composition is the
joining point: it loads the reviewed per-season bundle, retrieves the official
`bootstrap-static` rule values, records the retrieval source and hands both to
the application workflow through a caller-supplied unit of work.

Persistence technology is not chosen here. Any object that satisfies the
approved :class:`SeasonRulesUnitOfWork` port can be supplied, so the same path
works with the in-memory adapter today and with a production adapter later.
"""

from __future__ import annotations

from datetime import datetime
from uuid import UUID

from fpl.application.ports.unit_of_work import SeasonRulesUnitOfWork
from fpl.application.season_rules import (
    SeasonRulesRefreshResult,
    refresh_season_rules,
)
from fpl.domain.football_data import SeasonRulesSource
from fpl.infrastructure.providers.fpl_api import BootstrapStaticClient
from fpl.infrastructure.providers.season_rules_supplement import (
    SeasonRulesSupplement,
    load_2026_27_supplement,
)

OFFICIAL_FPL_API_PROVIDER = "official-fpl-api"


def refresh_reviewed_season_rules(
    *,
    unit_of_work: SeasonRulesUnitOfWork,
    season_id: UUID,
    client: BootstrapStaticClient,
    supplement: SeasonRulesSupplement | None = None,
    effective_from: datetime | None = None,
    effective_until: datetime | None = None,
) -> SeasonRulesRefreshResult:
    """Retrieve live rule values and publish the reviewed bundle if valid.

    The reviewed bundle defaults to the packaged 2026/27 supplement. Every API
    value is treated as an authoritative cross-check: a conflict, an unknown
    field or a malformed value rejects the retrieval through
    :func:`refresh_season_rules` instead of replacing the bundle.

    Retrieval and payload failures propagate to the caller. They happen before
    any rule is assembled, so no snapshot or validation-failure record is
    written; freshness and last-known-snapshot handling remain a separate,
    still-unapproved policy.
    """

    bundle = load_2026_27_supplement() if supplement is None else supplement
    retrieved = client.retrieve_rule_values()

    return refresh_season_rules(
        unit_of_work=unit_of_work,
        season_id=season_id,
        supplement=bundle.rules,
        api_values=retrieved.values,
        source=SeasonRulesSource(
            provider=OFFICIAL_FPL_API_PROVIDER,
            endpoint=retrieved.source_url,
            retrieved_at=retrieved.retrieved_at,
        ),
        effective_from=effective_from,
        effective_until=effective_until,
    )

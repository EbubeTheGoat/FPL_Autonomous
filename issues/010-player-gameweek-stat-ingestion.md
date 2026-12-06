---
id: 010
title: Ingest official element-summary history into PlayerGameweekStats
status: proposed
owner: agent
priority: 2
depends_on: [006]
---

## Goal

Add an offline-testable adapter that retrieves the official
`element-summary/{player_id}` payload and maps its `history` records to the complete
`PlayerGameweekStats` model defined by ADR 001, so the new statistic fields are populated from
their canonical source.

## Acceptance criteria
- [ ] The adapter validates the payload structure and numeric field types before mapping, and reports
      the exact missing or malformed field path.
- [ ] Every field mapping in `docs/DECISIONS/001-player-price-units-and-stat-set.md` is implemented,
      including conversion of official decimal strings to `Decimal` and `defensive_contribution`.
- [ ] Multiple history records for the same player season and gameweek (a double gameweek) are
      aggregated into one record under the existing `(player_season_id, gameweek_id)` natural key.
- [ ] Domain validation failures reject the record rather than clamping, rounding or inventing values.
- [ ] Retrieval provenance is represented once through `DataSnapshot`; no per-row provenance fields
      are added to `PlayerGameweekStats`.
- [ ] Unit tests use a captured fixture and a controlled fake transport; ordinary runs make no live
      network calls. Any live check remains opt-in.

## Context

- `docs/DECISIONS/001-player-price-units-and-stat-set.md` records the source, field mapping and
  double-gameweek rule.
- `src/fpl/domain/football_data/__init__.py` contains the completed `PlayerGameweekStats` model.
- `src/fpl/infrastructure/providers/fpl_api.py` establishes the existing pattern: a transport-neutral
  client plus a payload-only extractor with explicit path errors.
- `CONTRACTS.md` and `ARCHITECTURE.md` govern adapter boundaries and provenance.

## Out of scope
- Persistence of `PlayerGameweekStats`.
- Changing the statistic set, price units or scoring rules.
- Scheduled polling and gameweek-transition triggers.
- Live FPL credentials or real team actions.

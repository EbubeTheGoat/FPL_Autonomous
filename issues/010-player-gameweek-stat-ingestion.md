---
id: 010
title: Ingest official element-summary history into PlayerGameweekStats
status: done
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
- [x] The adapter validates the payload structure and numeric field types before mapping, and reports
      the exact missing or malformed field path.
- [x] Every field mapping in `docs/DECISIONS/001-player-price-units-and-stat-set.md` is implemented,
      including conversion of official decimal strings to `Decimal` and `defensive_contribution`.
- [x] Multiple history records for the same player season and gameweek (a double gameweek) are
      aggregated into one record under the existing `(player_season_id, gameweek_id)` natural key.
- [x] Domain validation failures reject the record rather than clamping, rounding or inventing values.
- [x] Retrieval provenance is represented once through `DataSnapshot`; no per-row provenance fields
      are added to `PlayerGameweekStats`.
- [x] Unit tests use a captured fixture and a controlled fake transport; ordinary runs make no live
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

## Agent log

### Plan (2026-12-06)

READY. ADR 001 and the issue-006 answer Q6 already settle the source, field mapping, double
gameweek rule, decimal-string handling and provenance (no per-row fields; `DataSnapshot` stays
the single retrieval-provenance record). The adapter is an infrastructure concern and needs no new
business decision.

1. Add a captured `element-summary/124` payload under `tests/fixtures/fpl/` and write new tests
   first for retrieval, exact field mapping, decimal conversion, double-gameweek aggregation,
   payload path errors, domain-failure propagation, identity/order and provenance.
2. Run the new tests and record the red phase.
3. Implement a transport-neutral `ElementSummaryClient` plus a payload-only
   `extract_player_gameweek_stats` in `src/fpl/infrastructure/providers/`, following the existing
   `fpl_api.py` split and reusing its API error types.
4. Run the focused tests, the full suite, Ruff lint/format, Pyright and compileall.
5. Update `IMPLEMENTATION.md`, record the result here and mark the issue `ready_for_gate`.

### Result (2026-12-06)

Added:

- `src/fpl/infrastructure/providers/element_summary.py` — `ElementSummaryClient` retrieves one
  official player payload through the transport-neutral HTTP port; `extract_player_gameweek_stats`
  is a payload-only extractor.
- `tests/fixtures/fpl/element_summary_124_2026_27.json` — captured live `element-summary/124`
  payload (14 history rounds) used by the offline tests.
- `tests/unit/infrastructure/test_fpl_element_summary_client.py` — retrieval, transport errors,
  status handling, payload parsing and `player_id` validation.
- `tests/unit/infrastructure/test_fpl_element_summary_stats.py` — every ADR 001 field, decimal
  conversion, double-gameweek aggregation, ordering, exact payload paths, domain-failure
  propagation and absence of per-row provenance fields.
- `tests/integration/test_fpl_element_summary_live.py` — opt-in live check, skipped unless
  `FPL_LIVE_API_INTEGRATION=1` and `FPL_API_CONTACT` are set.

Red phase (before implementation):

```
python -m pytest tests/unit/infrastructure/test_fpl_element_summary_client.py tests/unit/infrastructure/test_fpl_element_summary_stats.py -q
```

Failed as expected with `ModuleNotFoundError: No module named
'fpl.infrastructure.providers.element_summary'` (2 collection errors).

Verification (after implementation):

- Focused tests: `119 passed`.
- Full suite: `721 passed, 7 skipped` (the skips are the live FPL checks and PostgreSQL checks).
- `ruff check .`: all checks passed.
- `ruff format --check .`: 121 files already formatted.
- Pyright: `0 errors, 0 warnings, 0 informations`.
- `python -m compileall -q src tests`: exit 0.

Notes and limitations:

- The fixture was captured once during development from the live endpoint; the tests themselves are
  offline and use `FakeHttpTransport`.
- The extractor requires the caller to supply `player_season_id` and the `round` -> `gameweek_id`
  mapping, consistent with external identifiers being resolved outside the adapter. `DataSnapshot`
  construction and persistence remain out of scope.
- Unknown `round` numbers and non-finite decimal strings are rejected at the adapter boundary;
  negative counts and negative expected values are rejected by domain validation and wrapped with
  the exact payload path.

## Gate result (written by the driver)
Independent quality gate PASSED at 2026-12-06 13:39:44 after 1 attempt(s).

---
id: 017
title: Bootstrap-static ingestion for players/clubs/events/fixtures
status: proposed
owner: agent
priority: 2
depends_on: []
---

## Goal
Add adapters/application workflow to ingest official bootstrap-static (and fixtures/events endpoints as needed) into football-data domain records with provenance and freshness snapshots.

## Acceptance criteria
- [ ] Endpoint/field mapping is documented for each ingested entity; ambiguous mappings marked undecided.
- [ ] Validation rejects malformed/missing required fields; no fabricated values.
- [ ] Produces DataSnapshot provenance and is freshness-guard compatible.
- [ ] Tests use captured fixtures/fake transport; opt-in live smoke check follows existing pattern.

## Context
USE_CASES.md UC-005, ARCHITECTURE.md 5.2/8.2, CONTRACTS.md external integration. Existing: pl_api.py bootstrap rule extraction, element_summary.py. Fixture difficulty/result representation is separate (issue 003).

## Out of scope
- No optimisation. No DB schema beyond what is needed and approved.

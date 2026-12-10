---
id: 047
title: Fixture ingestion after result/difficulty representation is agreed
status: proposed
owner: agent
priority: 3
depends_on: [3, 17]
---

## Goal
Ingest official fixtures into football-data `Fixture` records once fixture result and difficulty representation is agreed.

## Acceptance criteria
- [ ] Fixture result and difficulty representation is resolved by issue 003 and recorded as a decision.
- [ ] The ingestion workflow maps official `/api/fixtures/` data to domain records, reusing the identity-resolution and provenance patterns from issue 017.
- [ ] Validation rejects malformed or missing required fields with exact payload paths and fabricates no values.
- [ ] One `DataSnapshot` describes the retrieved fixtures payload and is freshness-guard compatible.
- [ ] Tests use a captured fixture payload with the fake transport; an opt-in live check follows the existing pattern.

## Context
ADR 005 (Q1 A) deliberately limited issue 017 to `bootstrap-static` and deferred fixture ingestion until issue 003 resolves fixture result and difficulty representation. Undecided: result/difficulty fields, fixture identity across postponements/reschedules, and whether score fields belong on `Fixture`. Existing patterns: `fpl_api.py`, `element_summary.py` and `bootstrap_data.py`.

## Out of scope
- Fixture difficulty/result domain fields before issue 003 is agreed.
- Optimisation, planning or persistence work.

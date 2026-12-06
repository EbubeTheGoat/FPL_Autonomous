---
id: 002
title: Prediction run persistence contract and schema
status: open
owner: agent
priority: 2
depends_on: []
---

## Goal
Store and retrieve completed `PredictionRun` records (with their `DataSnapshot` provenance) so that
runs can be reused by optimisation.

## Acceptance criteria
- [ ] A repository port and unit-of-work usage consistent with the approved season-rules decisions
      (one repository per aggregate responsibility; workflows own transactions).
- [ ] SQLAlchemy adapter plus an Alembic migration, tested on SQLite; opt-in PostgreSQL test following
      the existing pattern in `tests/integration/`.
- [ ] Completed runs are immutable once stored; history is never silently overwritten.

## Context
- `IMPLEMENTATION.md`: "Prediction persistence contract and schema" is UNRESOLVED.
- Existing pattern: Units 6 and 12 (season rules repository, SQLAlchemy adapter, migration).
- `DOMAIN.md` (PredictionRun is shared across teams), `CONTRACTS.md` section 5.

## Out of scope
- The model adapter (issue 001).
- Any schema for other aggregates.

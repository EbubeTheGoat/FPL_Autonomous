---
id: 019
title: Persistence for football-data entities (players/fixtures/gameweeks/stats)
status: proposed
owner: agent
priority: 2
depends_on: [17, 10]
---

## Goal
Define repositories and SQLAlchemy schemas for football-data records needed by prediction/optimisation, following aggregate/UoW rules.

## Acceptance criteria
- [ ] Scope which entities need persistence now is agreed (minimal set for UC-006/007).
- [ ] Migrations + SQLite tests; opt-in PostgreSQL integration test.
- [ ] Natural keys/uniqueness match domain identities (player-season/gameweek, fixture IDs, etc.).
- [ ] Immutable historical stats rows are not overwritten silently.

## Context
ARCHITECTURE.md 9, CONTRACTS.md 5, IMPLEMENTATION.md unresolved DB schemas. Existing pattern: season-rules SQLAlchemy adapter. Depends on ingestion shapes (017) and stats adapter (issue 010 done).

## Out of scope
- No team/plan/prediction schemas (separate issues).

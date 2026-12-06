---
id: 015
title: TeamSnapshot domain model and persistence (UC-021)
status: proposed
owner: agent
priority: 2
depends_on: [12]
---

## Goal
Add an immutable TeamSnapshot record capturing team state at a gameweek/event point and a persistence contract/adapter for storing and retrieving snapshots.

## Acceptance criteria
- [ ] Domain tests cover snapshot creation, required fields, immutability, and duplicate-event handling policy (undecided: reject or allow with unique key ? must be decided before implementation).
- [ ] Repository/port follows aggregate responsibility and UoW transaction rules (CONTRACTS/ARCH decisions used for season rules).
- [ ] SQLAlchemy migration + SQLite tests; opt-in PostgreSQL integration test pattern.
- [ ] Snapshots are never silently overwritten.

## Context
DOMAIN.md TeamSnapshot, USE_CASES.md UC-021, ARCHITECTURE.md 5.3/5.8/9.4, BUSINESS_RULES.md BR-008. Persistence pattern: season rules (src/fpl/infrastructure/database/, tests).

## Out of scope
- No reporting UI/API. No automatic snapshot scheduling.

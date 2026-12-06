---
id: 014
title: Initial team synchronisation application service (UC-003)
status: proposed
owner: agent
priority: 2
depends_on: [12, 13]
---

## Goal
Implement an application use case that synchronises current official FPL team state into the application's FPLTeam representation with provenance/freshness metadata.

## Acceptance criteria
- [ ] Tests cover successful sync, invalid auth, malformed response, missing optional data, stale-vs-current distinction, and idempotent re-sync.
- [ ] Service uses ports for FPL reads and persistence; no direct HTTP/SQLAlchemy in application layer.
- [ ] Synchronisation does not overwrite historical snapshots (none yet) and records sync timestamp/source.
- [ ] On missing/stale data, result is explicit (not silently "current").

## Context
USE_CASES.md UC-003, BUSINESS_RULES.md BR-006..BR-010, ARCHITECTURE.md 5.3/6.2. Depends on FPLTeam model (012) and read adapter/auth (013/004).

## Out of scope
- No external team-change diffing beyond storing current state (UC-004). No execution.

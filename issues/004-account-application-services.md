---
id: 004
title: Account application services (link, reconnect) and authentication flow
status: escalated
owner: agent
priority: 3
depends_on: []
---

## Goal
Application services for UC-001 and UC-002 (linking and reconnecting an FPL account), built on the
existing accounts domain model.

## Acceptance criteria
- [ ] The authentication flow and account repository method signatures are agreed first.
- [ ] Tests cover linking, idempotent re-link, ownership conflicts and reconnection.
- [ ] Security tests added under `tests/security/` for authentication and authorisation.

## Context
- `IMPLEMENTATION.md`: "Authentication flow and account-specific repository method signatures" UNRESOLVED.
- `USE_CASES.md` UC-001, UC-002; `CONTRACTS.md` open items; `AGENTS.md` section 11 (secrets handling).

## Out of scope
- API routes.
- Executing any real FPL action.

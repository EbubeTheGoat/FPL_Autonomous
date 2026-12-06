---
id: 013
title: FPL read adapter for authenticated team state (entry/picks)
status: proposed
owner: agent
priority: 2
depends_on: [4, 12]
---

## Goal
Add an infrastructure adapter that retrieves the current user's official FPL team state (entry, picks, bank, transfers/chips as exposed) through the FPL API behind an application port.

## Acceptance criteria
- [ ] The exact FPL endpoints/fields used (entry, entry event picks, bootstrap elements/prices where needed) are confirmed against official API responses and recorded in the issue/ADR note as needed; any ambiguous field is marked undecided before mapping.
- [ ] Adapter validates/parses external responses at the boundary and maps to application/domain DTOs without leaking raw API schemas.
- [ ] Handles auth failure, 404/private team, rate limit, timeout, malformed payload with explicit errors.
- [ ] Tests use fake HTTP transport/fixtures; no live network except existing opt-in pattern.

## Context
CONTRACTS.md (FPL API adapter), ARCHITECTURE.md 8.2, USE_CASES.md UC-003, AGENTS.md 11. Existing patterns: src/fpl/infrastructure/providers/fpl_api.py, element_summary.py, pl_api_runtime.py. Depends on account/auth decision (issue 004) for authenticated requests.

## Out of scope
- No write/transfer execution. No direct DB writes.

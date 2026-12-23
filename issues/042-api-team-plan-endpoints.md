---
id: 042
title: API endpoints for team, plans, approvals, execution status
status: open
owner: agent
priority: 2
depends_on: [14, 28, 29, 35, 40, 41]
---

## Goal
Expose application use cases through API endpoints with request/response schemas and a single-operator access boundary.

## Acceptance criteria
- [ ] Endpoints map to use cases; no business logic in routes.
- [ ] Schemas separate from domain/persistence models.
- [ ] Security tests cover authz and input validation.

## Context
ARCHITECTURE.md 14, CONTRACTS.md API contracts (to be detailed). Single-user conversion approved (ADR 006): one owner/account, no cross-user endpoints.

## Out of scope
- No frontend.

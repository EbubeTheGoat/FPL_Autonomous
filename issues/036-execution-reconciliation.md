---
id: 036
title: Uncertain-outcome reconciliation workflow (UC-018)
status: proposed
owner: agent
priority: 2
depends_on: [14, 32, 33]
---

## Goal
Reconcile uncertain external actions by fetching authoritative team state and mapping observed state to action outcomes.

## Acceptance criteria
- [ ] Tests cover confirmed success, confirmed failure, still uncertain; unresolved leads to human-intervention state.
- [ ] No blind retry; no further conflicting actions before reconciliation.
- [ ] Evidence recorded.

## Context
USE_CASES.md UC-018, AGENTS.md 10, ARCHITECTURE.md 13.3.

## Out of scope
- No automatic unsafe continuation.

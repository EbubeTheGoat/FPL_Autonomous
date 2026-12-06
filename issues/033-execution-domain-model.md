---
id: 033
title: ExecutionAttempt/ExecutionAction domain model
status: proposed
owner: agent
priority: 2
depends_on: [27]
---

## Goal
Model execution attempts and per-action outcomes with confirmed/failed/partial/uncertain/reconciled states.

## Acceptance criteria
- [ ] Domain tests cover state transitions, immutability/audit fields, action ordering metadata, and forbidden transitions (e.g. uncertain -> blindly retried).
- [ ] Distinguishes plan approval from execution outcome.

## Context
DOMAIN.md ExecutionAttempt/ExecutionAction, ARCHITECTURE.md 13.3, USE_CASES.md UC-015-020.

## Out of scope
- No FPL calls.

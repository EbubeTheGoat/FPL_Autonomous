---
id: 040
title: Historical records and reporting read models (UC-022)
status: open
owner: agent
priority: 2
depends_on: [2, 15, 27, 33]
---

## Goal
Provide query/read services for snapshots, predictions, plans, approvals, executions, and actual-vs-predicted points.

## Acceptance criteria
- [ ] Read models are separate from write models; no mutation.
- [ ] Tests cover incomplete history, provenance display, and single-operator access protection.
- [ ] Depends on persisted historical records.

## Context
USE_CASES.md UC-022, ARCHITECTURE.md 5.8, DOMAIN.md historical records.

## Out of scope
- No UI.

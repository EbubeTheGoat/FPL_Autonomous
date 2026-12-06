---
id: 016
title: Detect and reconcile external team changes (UC-004)
status: proposed
owner: agent
priority: 2
depends_on: [14, 15]
---

## Goal
Detect differences between latest official team state and stored current team state, update current state, record relevant changes, and flag affected plans.

## Acceptance criteria
- [ ] Tests cover no-change, change detected, change invalidating pending plan, and change not affecting plan.
- [ ] Comparison is explicit and based on authoritative FPL state.
- [ ] Plan impact handling integrates with plan lifecycle once plans exist; until then interface is a port with a no-op/test double and limitation is recorded (undecided integration detail).
- [ ] No silent overwrite of historical records.

## Context
USE_CASES.md UC-004, BUSINESS_RULES.md BR-010, ARCHITECTURE.md 5.3. Depends on sync (014) and snapshots (015).

## Out of scope
- No automatic plan regeneration unless separately specified.

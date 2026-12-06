---
id: 039
title: Human intervention escalation for unresolved execution (UC-020)
status: proposed
owner: agent
priority: 2
depends_on: [33, 36]
---

## Goal
Record unresolved execution cases, notify operators/users, and require explicit human resolution before resuming.

## Acceptance criteria
- [ ] Tests cover unresolved outcome creating intervention-required state and blocking further auto actions.
- [ ] Notification mechanism is behind a port; actual channel decision may be undecided.
- [ ] Resolution is auditable.

## Context
USE_CASES.md UC-020, ARCHITECTURE.md 13.3/15.

## Out of scope
- No autonomous override of unresolved state.

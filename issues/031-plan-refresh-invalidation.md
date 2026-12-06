---
id: 031
title: Plan refresh and invalidation workflows (UC-013/014)
status: proposed
owner: agent
priority: 2
depends_on: [14, 27, 28]
---

## Goal
Reassess plans on new data/team changes; invalidate or supersede when required; preserve history.

## Acceptance criteria
- [ ] Tests cover no-material-change, better plan found, marginal improvement, invalidated plan, affected/unaffected by team change.
- [ ] Invalidated plans cannot execute; approval history preserved.
- [ ] Replacement-plan creation is explicit and audited.

## Context
USE_CASES.md UC-013/014, BUSINESS_RULES.md invalidation rules, AGENTS.md 10.

## Out of scope
- No execution.

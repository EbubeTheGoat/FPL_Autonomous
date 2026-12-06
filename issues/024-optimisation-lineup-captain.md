---
id: 024
title: Lineup, bench order, captain and vice-captain selector
status: proposed
owner: agent
priority: 2
depends_on: [12, 22]
---

## Goal
Select valid starting XI, formation, bench order, captain and vice-captain maximizing expected points under rules.

## Acceptance criteria
- [ ] Tests cover formation validity, bench ordering, captain/vice constraints, DGW/blank handling as data provides.
- [ ] Uses prediction/valuation inputs only through ports/data structures.
- [ ] No side effects.

## Context
USE_CASES.md UC-007, BUSINESS_RULES.md lineup/captain rules, ARCHITECTURE.md 12.

## Out of scope
- No transfers/chips.

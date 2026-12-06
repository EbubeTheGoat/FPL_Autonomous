---
id: 025
title: Chip strategy evaluation (per chip type)
status: proposed
owner: agent
priority: 2
depends_on: [12, 22]
---

## Goal
Evaluate chip strategies as alternatives with explicit rules/constraints per chip type.

## Acceptance criteria
- [ ] Per-chip applicability rules and timing constraints are confirmed from SeasonRules/API (undecided where not explicit).
- [ ] Tests cover each supported chip type's legal/illegal cases and expected-point comparison.
- [ ] Chip recommendation never activates chip (AGENTS 10).

## Context
AGENTS.md 9/10, BUSINESS_RULES.md chip rules, USE_CASES.md UC-007/017, ARCHITECTURE.md 12.

## Out of scope
- No chip execution.

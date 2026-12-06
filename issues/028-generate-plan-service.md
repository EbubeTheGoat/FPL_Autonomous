---
id: 028
title: Generate team-management plan service (UC-008)
status: proposed
owner: agent
priority: 2
depends_on: [26, 27]
---

## Goal
Convert optimisation output into a validated TeamManagementPlan with provenance and initial status.

## Acceptance criteria
- [ ] Tests cover transfer/no-transfer/chip-recommended/validation-failure/stale-baseline cases.
- [ ] Validation enforces SeasonRules, budget, squad legality, chip rules.
- [ ] Plan records inputs/provenance (prediction run, rules version, team snapshot/state ref, preferences version).

## Context
USE_CASES.md UC-008, ARCHITECTURE.md 6.3/5.6.

## Out of scope
- No user interaction. No execution.

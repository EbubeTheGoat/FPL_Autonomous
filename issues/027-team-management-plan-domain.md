---
id: 027
title: TeamManagementPlan aggregate and lifecycle
status: proposed
owner: agent
priority: 2
depends_on: [12]
---

## Goal
Model proposed plan versions, actions (transfers/lineup/captain/chip), status lifecycle, approval records, invalidation, and provenance.

## Acceptance criteria
- [ ] Domain tests cover creation, versioning, approval binding to exact version, invalidation, rejection, material-change approval reset, and immutability of historical versions.
- [ ] Plan does not mutate FPLTeam.
- [ ] Lifecycle states and allowed transitions are explicit and tested.

## Context
DOMAIN.md TeamManagementPlan, BUSINESS_RULES.md approval/invalidation rules, ARCHITECTURE.md 5.6/13.4, USE_CASES.md UC-008-014.

## Out of scope
- No optimisation logic. No execution.

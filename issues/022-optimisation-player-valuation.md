---
id: 022
title: Player valuation and planning-horizon heuristic
status: escalated
owner: agent
priority: 2
depends_on: []
---

## Goal
Implement the player valuation component combining next-GW XGBoost prediction with future-gameweek heuristic over a dynamic horizon.

## Acceptance criteria
- [ ] Heuristic inputs/weights/horizon formula are agreed and recorded (undecided now) before implementation.
- [ ] Domain/application tests cover calculation, horizon boundaries, missing future data handling.
- [ ] No fabricated XGBoost future-gameweek predictions (AGENTS 9).

## Context
AGENTS.md 9, ARCHITECTURE.md 12.1/12.2, BUSINESS_RULES.md optimisation rules, USE_CASES.md UC-007. Depends on predictions and fixture data.

## Out of scope
- No transfer selection. No team mutation.

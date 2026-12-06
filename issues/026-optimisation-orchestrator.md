---
id: 026
title: Optimise squad use case orchestration (UC-007)
status: proposed
owner: agent
priority: 2
depends_on: [21, 22, 23, 24, 25]
---

## Goal
Orchestrate optimisation inputs and produce a recommended feasible strategy with explanations/assumptions.

## Acceptance criteria
- [ ] Tests cover current-squad-best, transfer improvement, no-valid-candidate, uncertain-data, chip-preferable, preference-constrained cases from UC-007.
- [ ] Respects hard/soft preferences (undecided preference model until specified).
- [ ] No mutation of FPLTeam, no execution, no model retraining.

## Context
USE_CASES.md UC-007, ARCHITECTURE.md 12, AGENTS.md 9.

## Out of scope
- No plan persistence. No API.

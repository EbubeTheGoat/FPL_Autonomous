---
id: 037
title: Partial execution recovery workflow (UC-019)
status: proposed
owner: agent
priority: 2
depends_on: [35, 36, 31]
---

## Goal
Handle mixed outcomes by reconciling, updating state, reassessing remaining actions, and safely continuing or stopping.

## Acceptance criteria
- [ ] Tests cover remaining-valid continuation, remaining-invalid stop/replan, uncertain-action halt.
- [ ] Completed actions never repeated; budget/free transfers recalculated from actual state.

## Context
USE_CASES.md UC-019, AGENTS.md 10.

## Out of scope
- No forced continuation on unsafe state.

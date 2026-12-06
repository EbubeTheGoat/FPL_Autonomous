---
id: 023
title: Transfer combination evaluator with costs/hits
status: proposed
owner: agent
priority: 2
depends_on: [12, 22]
---

## Goal
Evaluate feasible transfer combinations including free transfers, hits, selling-price/budget constraints, and horizon expected points.

## Acceptance criteria
- [ ] Transfer legality/cost rules used are traced to BUSINESS_RULES/SeasonRules; any ambiguous rule marked undecided.
- [ ] Tests cover no-transfer, single, multi-transfer, hit, insufficient budget, max transfers, selling-price edge cases.
- [ ] Evaluates whole-squad outcome, not isolated player swaps (AGENTS 9).

## Context
AGENTS.md 9, ARCHITECTURE.md 12.4, USE_CASES.md UC-007, BUSINESS_RULES.md BR-015+ transfer rules.

## Out of scope
- No chip logic. No execution.

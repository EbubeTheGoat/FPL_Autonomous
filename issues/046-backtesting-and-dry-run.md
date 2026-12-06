---
id: 046
title: Backtesting and dry-run safety harness
status: proposed
owner: agent
priority: 2
depends_on: [20, 26, 35]
---

## Goal
Build an offline backtesting/dry-run harness to evaluate prediction and optimiser outcomes against historical gameweeks before live execution.

## Acceptance criteria
- [ ] Data sources and evaluation metrics agreed (undecided).
- [ ] Can replay historical gameweeks without live FPL writes.
- [ ] Reports prediction error and simulated decision outcomes; no fabricated results.

## Context
AGENTS.md 10/11 safety-first; issue 011 context asks for trustworthiness/backtesting. Depends on prediction pipeline and optimiser.

## Out of scope
- No live execution.

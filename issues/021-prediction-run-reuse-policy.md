---
id: 021
title: Prediction-run reuse/freshness selection policy
status: proposed
owner: agent
priority: 2
depends_on: [2]
---

## Goal
Define and implement how optimisation selects a valid PredictionRun for a gameweek (latest valid vs specific run) using freshness/provenance rules.

## Acceptance criteria
- [ ] Policy for "valid for optimisation" is agreed (freshness threshold, same gameweek, required coverage) and documented.
- [ ] Application service returns selected run or explicit refusal; no stale run used silently.
- [ ] Tests cover fresh/missing/stale/wrong-gameweek/incomplete scenarios.

## Context
USE_CASES.md UC-006/007, AGENTS.md freshness/decisions, src/fpl/application/freshness.py, issue 002 for persistence.

## Out of scope
- No model training/generation.

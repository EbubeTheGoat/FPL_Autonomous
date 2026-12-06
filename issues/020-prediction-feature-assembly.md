---
id: 020
title: Prediction feature assembly and eligible-player selection (UC-006)
status: proposed
owner: agent
priority: 2
depends_on: [1, 17, 19]
---

## Goal
Build the application workflow that selects eligible players for a target gameweek, assembles model features from stored football data, invokes the model port, and passes outputs to create_prediction_run.

## Acceptance criteria
- [ ] Feature schema comes from the approved model-adapter contract (issue 001); no guessed features.
- [ ] Tests cover eligible-player selection, missing feature handling (fail closed), provenance snapshot creation, and integration with create_prediction_run.
- [ ] No second model; XGBoost next-gameweek only.

## Context
USE_CASES.md UC-006, AGENTS.md 9, src/fpl/application/predictions.py. Blocked by issue 001 schema decision and data ingestion/persistence.

## Out of scope
- No retraining. No optimisation.

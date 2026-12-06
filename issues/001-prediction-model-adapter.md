---
id: 001
title: Prediction model adapter (load XGBoost model, produce predictions)
status: open
owner: agent
priority: 2
depends_on: []
---

## Goal
An infrastructure adapter that loads the existing XGBoost model artifact and produces next-gameweek
point predictions for the eligible player seasons, feeding `create_prediction_run`.

## Acceptance criteria
- [ ] The adapter's input feature schema and output schema are agreed and recorded before implementation.
- [ ] Missing features, wrong feature order and a corrupt or missing model artifact fail explicitly.
- [ ] The application layer depends only on a port, not on XGBoost.
- [ ] No second prediction model is introduced.

## Context
- `IMPLEMENTATION.md`: "Prediction model adapter input/output schema and artifact lifecycle" is UNRESOLVED.
- `AGENTS.md` section 9: XGBoost predicts the next gameweek only.
- `src/fpl/application/predictions.py` (`create_prediction_run`), `CONTRACTS.md`, `ARCHITECTURE.md`.
- A model artifact `best_fpl_xgboost_model.json` exists in the repository root.

## Out of scope
- Retraining the model.
- Persisting prediction runs (issue 002).

# ADR 002: Prediction-run persistence contract and schema

## Status

Accepted

Approved by the human answers to issue `002-prediction-run-persistence` on 2026-12-06
(round 1, questions Q1-Q8).

## Context

`PredictionRun` records were immutable domain objects but there was no approved persistence
contract, schema, or workflow for storing them. `IMPLEMENTATION.md` listed "Prediction persistence
contract and schema" as unresolved, and issue 002 required an explicit decision before code.

## Decision

- Storage shape (Q1, A): one `prediction_runs` row per run (run metadata plus embedded
  `DataSnapshot` provenance fields) and one `player_predictions` child row per prediction, with a
  unique `(run_id, player_season_id)` primary key. Predictions are relational and auditable.
- Provenance location (Q2, A): embed snapshot fields (`data_snapshot_id`, provider, retrieved/cutoff
  timestamps, dataset version, quality) on the `prediction_runs` row. A snapshot reused by multiple
  runs is stored redundantly, but the run remains self-contained and no shared-snapshot upsert rule
  is introduced.
- Repository surface (Q3, A): `PredictionRunRepository` exposes `get(run_id)`,
  `latest_for_gameweek(target_gameweek_id)`, `list_for_gameweek(target_gameweek_id)` ordered by
  prediction timestamp, and append-only `add(run)`. Candidate validity/selection policy remains in
  issue 021.
- Immutability (Q4, A): append-only port/adapter. No update/delete methods. `add` rejects an
  existing run id and database primary/unique constraints prevent duplicate rows/predictions. No
  DB triggers.
- Identity/uniqueness (Q5, A): only `PredictionRun.id` is unique. Multiple runs may target the same
  gameweek, model version and dataset; duplicate-run avoidance is a selection rule (issue 021).
- External references (Q6, A): `target_gameweek_id` and `player_season_id` are stored as opaque UUID
  columns with no foreign keys until `Gameweek`/`PlayerSeason` schemas exist (issue 019).
- Transaction boundary (Q7, A): add a separate `PredictionRunUnitOfWork` port exposing
  `prediction_runs`, mirroring `SeasonRulesUnitOfWork`. Workflows own transactions.
- Workflow shape (Q8, A): keep `create_prediction_run` unchanged and add a separate
  `store_prediction_run` use case that appends a completed run through `PredictionRunUnitOfWork`
  and commits.

## Consequences

- Adds Alembic migration `0002_prediction_runs` creating `prediction_runs` and
  `player_predictions`.
- Provides SQLAlchemy and in-memory adapters plus an opt-in PostgreSQL integration test.
- `create_prediction_run` remains the validated assembly service; persistence is an explicit second
  step.
- Cross-aggregate transactions (e.g. reading rules and storing runs atomically) need a later combined
  UoW decision; not invented here.
- Shared snapshot deduplication and run-validity selection are deferred to future issues.

## Related documents

- `issues/002-prediction-run-persistence.md` (approval record)
- `IMPLEMENTATION.md`
- `DOMAIN.md` (PredictionRun aggregate)
- `CONTRACTS.md` section 5
- `DECISIONS` in AGENTS history: issue 021 will define reuse/validity selection.

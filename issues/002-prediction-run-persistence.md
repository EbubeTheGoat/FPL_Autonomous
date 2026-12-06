---
id: 002
title: Prediction run persistence contract and schema
status: done
owner: agent
priority: 2
depends_on: []
---

## Goal
Store and retrieve completed `PredictionRun` records (with their `DataSnapshot` provenance) so that
runs can be reused by optimisation.

## Acceptance criteria
- [x] A repository port and unit-of-work usage consistent with the approved season-rules decisions
      (one repository per aggregate responsibility; workflows own transactions).
- [x] SQLAlchemy adapter plus an Alembic migration, tested on SQLite; opt-in PostgreSQL test following
      the existing pattern in `tests/integration/`.
- [x] Completed runs are immutable once stored; history is never silently overwritten.

## Context
- `IMPLEMENTATION.md`: "Prediction persistence contract and schema" is UNRESOLVED.
- Existing pattern: Units 6 and 12 (season rules repository, SQLAlchemy adapter, migration).
- `DOMAIN.md` (PredictionRun is shared across teams), `CONTRACTS.md` section 5.

## Out of scope
- The model adapter (issue 001).
- Any schema for other aggregates.

## Questions (round 1, answered)

`IMPLEMENTATION.md` still lists "Prediction persistence contract and schema" under
"Pending architectural decisions", the issue itself says it is UNRESOLVED, and there is no
`## Answers` section. The schema, port shape and workflow wiring are therefore not approved.
No production code and no tests have been written.

### Q1. How should a prediction run and its predictions be stored?

- A. One `prediction_runs` row per run (run metadata plus embedded snapshot) and one
  `player_predictions` child row per prediction, with a unique `(run_id, player_season_id)`.
  Consequence: predictions stay relational, queryable and individually auditable.
- B. One `prediction_runs` row with the complete predictions array stored as one JSON document,
  mirroring the season-rules `rules` JSON column. Consequence: simple whole-run read/write, but
  predictions are not individually queryable or constrained.
- C. One `prediction_runs` row plus one child row holding the predictions as a JSON document.
  Consequence: keeps the payload separate from the metadata row but adds a table without a distinct
  concept.

Recommendation: A — it follows the existing relational child pattern, lets the database enforce one
prediction per player season and supports later historical reporting.

### Q2. Where should `DataSnapshot` provenance live?

- A. Embed the snapshot fields (`snapshot_id`, provider, `retrieved_at`, `data_cutoff`,
  `dataset_version`, quality) in the `prediction_runs` row. Consequence: one row per run, but a
  snapshot used by several runs is stored repeatedly.
- B. Add a `data_snapshots` table keyed by snapshot id, referenced from `prediction_runs`, and reuse
  the row when another run inserts the same snapshot id. Consequence: provenance is shared and
  queryable, but insertion must define idempotent/shared-snapshot semantics.
- C. Add a `data_snapshots` table but only persist snapshots from this workflow, rejecting a
  duplicate snapshot id. Consequence: normalised provenance, but reuse across runs is blocked until
  that policy is agreed.

Recommendation: A — the run's provenance is immutable and this issue is scoped to prediction
persistence, so embedding avoids inventing shared-snapshot upsert rules now.

### Q3. What retrieval methods should `PredictionRunRepository` expose?

- A. `get(run_id)`, `latest_for_gameweek(target_gameweek_id)` and
  `list_for_gameweek(target_gameweek_id)` ordered by prediction timestamp, plus append-only
  `add(run)`. Consequence: issue 021 can obtain a specific run or candidates, while the validity
  policy stays in 021.
- B. Only `get(run_id)` and `add(run)`; all search is added with the reuse policy in issue 021.
- C. A wider query surface by model version, data cutoff, snapshot and date range. Consequence: more
  indexes and tests before any caller needs them.

Recommendation: A — it provides exactly the candidate retrieval the issue goal needs without
deciding which run is valid.

### Q4. How should immutability of a stored run be enforced?

- A. Append-only at the port and adapter: no update/delete methods, `add` rejects an existing run id,
  and primary/unique constraints protect the rows. Consequence: portable across SQLite and
  PostgreSQL with no trigger parity burden.
- B. Also add database triggers/rules that reject UPDATE and DELETE. Consequence: extra protection,
  but SQLite and PostgreSQL trigger behaviour becomes another thing to maintain and test.
- C. Make `add` idempotent: an identical re-insert is a no-op and a different run with the same id is
  rejected. Consequence: safer retries, but "identical" must be compared field by field.

Recommendation: A — the port cannot overwrite history and constraints already prevent duplicate
predictions, without platform-specific triggers.

### Q5. Should a run's natural identity be unique, or only its UUID?

- A. Only `PredictionRun.id` is unique; several runs may target the same gameweek, model version and
  dataset. Consequence: reruns are always possible and issue 021 selects the valid one.
- B. Also enforce uniqueness on `(target_gameweek_id, model_version, dataset_version)`. Consequence:
  prevents accidental duplicate generation but blocks a corrected rerun over the same dataset
  version.
- C. Also enforce uniqueness on `(target_gameweek_id, model_version, data_cutoff)`. Consequence:
  similar protection, but two genuinely different datasets with the same cutoff cannot produce
  separate runs.

Recommendation: A — DOMAIN 3.5 treats duplicate-run avoidance as a sharing/selection rule
(issue 021), not a schema rule.

### Q6. How should references to aggregates without a schema be stored?

`target_gameweek_id` and `player_season_id` refer to `Gameweek` and `PlayerSeason`, whose
persistence is issue 019 and outside this issue's scope.

- A. Store opaque UUID columns with no foreign-key constraints and document that constraints follow
  when those aggregates have tables. Consequence: the migration is self-contained; referential
  integrity is enforced by the domain/caller for now.
- B. Create minimal `gameweeks`/`player_seasons` tables solely to carry foreign keys. Consequence:
  stronger integrity but adds schemas for other aggregates, which the issue puts out of scope.
- C. Store the identifiers as strings/JSON rather than typed UUID columns. Consequence: loses UUID
  typing and clean indexing.

Recommendation: A — it keeps the increment scoped while preserving the real identities for a later
migration.

### Q7. How should the transaction boundary be exposed?

- A. Add a separate `PredictionRunUnitOfWork` port with a `prediction_runs` property, mirroring
  `SeasonRulesUnitOfWork`. Consequence: one responsibility per workflow; a cross-aggregate
  transaction needs a later combined port.
- B. Extend `SeasonRulesUnitOfWork` with a `prediction_runs` property. Consequence: one transaction
  can read rules and write runs, but the port name no longer describes its full responsibility and
  existing implementations must change.
- C. Replace it with a general `ApplicationUnitOfWork` exposing all repositories. Consequence:
  future-proof, but a broader architectural change that affects existing tests and adapters.

Recommendation: A — it is the smallest change consistent with "one repository per aggregate
responsibility; workflows own transactions".

### Q8. Should this increment persist inside `create_prediction_run` or add a separate workflow?

- A. Leave `create_prediction_run` unchanged and add a separate `store_prediction_run` use case that
  accepts a completed run and a `PredictionRunUnitOfWork`, appends it and commits. Consequence:
  generation and storage stay independently testable; callers invoke both.
- B. Change `create_prediction_run` to accept a `PredictionRunUnitOfWork` and persist before
  returning. Consequence: one call generates and stores, but the published service contract and its
  25 tests must be extended without weakening them.
- C. Provide only the repository/UoW ports and adapters, with no application workflow. Consequence:
  smallest change, but "unit-of-work usage" is not demonstrated by a use case.

Recommendation: A — CONTRACTS 4.3 names persistence as a side effect of generating predictions while
leaving the already-approved Unit 14 generation service unchanged avoids re-opening it.

## Answers (round 1, from the human, 2026-12-06 21:37:47)
Q1: A,Q2:A,Q3:A,Q4:A,Q5:A,Q6:A,Q7:A,Q8:A

## Agent log
- Read AGENTS.md, IMPLEMENTATION.md, issue, DOMAIN/CONTRACTS/USE_CASES context in codebase, existing season-rules persistence pattern (ports, memory, SQLAlchemy repo/UoW/models, migration, tests) and prediction domain/application.
- Triage: READY. The human answered Q1-Q8 (A) on 2026-12-06 21:37:47; no new blocking decision remained.
- Plan (small increment): add prediction-run repository port + PredictionRunUnitOfWork port; add `store_prediction_run` workflow; add in-memory adapter; add SQLAlchemy models/repo/UoW + Alembic migration 0002; tests first (red) then implement.
- Tests added (new files only): `tests/unit/application/test_prediction_run_storage.py`, `tests/unit/infrastructure/test_in_memory_prediction_runs.py`, `tests/unit/infrastructure/test_sqlalchemy_prediction_runs.py`, `tests/unit/infrastructure/test_sqlalchemy_prediction_runs_migration.py`, `tests/integration/test_postgresql_prediction_runs.py`.
- RED phase (before implementation): `python -m pytest -q tests/unit/application/test_prediction_run_storage.py tests/unit/infrastructure/test_in_memory_prediction_runs.py` => 2 collection errors: `ModuleNotFoundError: No module named 'fpl.application.prediction_runs'` and `ImportError: cannot import name 'PredictionRunNotFound' from 'fpl.domain.predictions'` (expected missing symbols/modules).
- Implementation (minimal): domain `PredictionRunNotFound`/`PredictionRunVersionConflict`; `PredictionRunRepository` port (get/latest_for_gameweek/list_for_gameweek/add); `PredictionRunUnitOfWork` port; `store_prediction_run` use case (append+commit, create_prediction_run unchanged); in-memory prediction-run repo/UoW; SQLAlchemy `prediction_runs`+`player_predictions` rows (embedded snapshot fields, UUID ids, no FKs to missing aggregates), repo+UoW; Alembic migration `0002_prediction_runs`; exported SQLAlchemy prediction UoW from database package. Recorded ADR `docs/DECISIONS/002-prediction-run-persistence.md`.
- Commands/results:
  - `python -m pytest -q tests/unit/application/test_prediction_run_storage.py tests/unit/infrastructure/test_in_memory_prediction_runs.py` => 12 passed.
  - `python -m pytest -q tests/unit/infrastructure/test_sqlalchemy_prediction_runs.py` => 6 passed.
  - `python -m pytest -q tests/unit/infrastructure/test_sqlalchemy_prediction_runs_migration.py` => 1 passed.
  - `python -m pytest -q tests/unit/infrastructure/test_sqlalchemy_prediction_runs.py tests/unit/application/test_prediction_run_storage.py tests/unit/infrastructure/test_in_memory_prediction_runs.py` => 18 passed.
  - `python -m pytest -q` => 740 passed, 10 skipped, 1 warning in 15.71s (skips are existing opt-in live FPL/PG tests; new PG prediction-runs test also skips without env).
  - `python -m ruff check ...` (touched files) => All checks passed (after autofix/format).
  - `python -m ruff format --check ...` (touched files) => passed after formatting.
  - `python -m compileall -q ...` (touched files) => passed.
  - `.\.venv\Scripts\python.exe -m pyright ...` (touched files) => 0 errors, 0 warnings, 0 informations.
- Limitations: opt-in PostgreSQL integration for prediction runs not executed here (no `FPL_POSTGRES_INTEGRATION`/`FPL_TEST_DATABASE_URL`); test added following existing pattern. `PredictionRun` aggregate still allows missing snapshot for protected-test compatibility; persistence stores nullable snapshot fields. No cross-aggregate UoW; no FK constraints to future gameweek/player_seasons tables (per approved scope).

## Gate result (written by the driver)
Independent quality gate PASSED at 2026-12-06 21:59:11 after 1 attempt(s).

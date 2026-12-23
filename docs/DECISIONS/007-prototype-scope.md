# ADR 007: Read-only feasibility prototype

## Status

Accepted

Approved by the human during prototype scoping: read-only plan and backtest,
no FPL writes or login, public team-ID reads, CLI + JSON, next-gameweek
horizon, 5-10 completed gameweeks for backtesting, chips advised but not
optimised.

## Context

The production system is a single-user, execution-safe FPL manager. Before
committing further production work, the owner wants evidence that the existing
XGBoost approach, the official data sources and exact optimisation can produce a
credible next-gameweek plan. Building that evidence directly into the production
execution path would mix a disposable experiment with high-risk code.

The prototype therefore needs to:

- reuse the existing domain types, prediction-model adapter, provider adapters
  and season rules rather than fork them;
- run entirely offline for training and backtesting;
- read the owner's public team by team ID without authenticating;
- stay outside the production planning/approval/execution workflow; and
- leave the protected dependency manifests untouched while the experiment is
  evaluated.

## Decision

### P1 - Prototype is a separate, local package

The prototype lives in `src/fpl/prototype/` and is not imported by the
production application, entrypoints or execution path. It reuses production
code where that code is a stable boundary: the XGBoost adapter
(`XGBoostPredictionModel`) and the season-rules supplement remain shared. Its
feature assembly and live-payload normalisation are prototype-local so the
experiment can change without touching production behaviour. The prototype
never writes to the official FPL API and never creates a `TeamManagementPlan`
or `ExecutionAttempt`.

Consequence: prototype failures cannot corrupt production state, and prototype
code can be removed without a data migration.

### P2 - Hybrid data source with one normaliser

Training and backtesting read local `merged_gw_<season>.csv` files from
`data/prototype/history/`. Next-gameweek features come from the official
public endpoints (`bootstrap-static`, `fixtures`, `element-summary`), cached to
disk under `data/prototype/cache/`. Both paths feed the same
`build_feature_rows` normaliser so a feature definition cannot drift between
training and inference.

### P3 - Retrain without `index` and `GW`

The original `best_fpl_xgboost_model.json` is not reused. A new artifact is
trained from the notebook's feature definitions minus the `index` and `GW`
columns. `GW` is not a legitimate next-gameweek feature and `index` carries no
predictive meaning. The new artifact records its 147 ordered feature names and
its one-hot schema in a sidecar `*.meta.json`.

Training window: 2022-23 through 2025-26, inclusive. The 2026-27 gameweeks are
held out for the walk-forward backtest. Earlier seasons are absent after the
notebook's non-null `expected_assists` filter. The feature set uses the 22
rollback columns present in every training season; the four defensive columns
that first appear in 2025-26 are excluded so training and serving schemas match.

### P4 - PuLP/CBC is an undeclared prototype dependency

The prototype uses PuLP with its bundled CBC solver for exact squad, transfer
and lineup optimisation. PuLP is imported behind a guard and raises
`OptimiserUnavailable` if absent. `pyproject.toml` and `uv.lock` are deliberately
not modified, mirroring the existing undeclared `xgboost` runtime, so the
`uv-lock-check` gate stays green. Promoting either dependency requires a
separate, approved manifest change.

### P5 - Public team-ID reads are provisional

The owner's FPL team is read from `entry/{team_id}/event/{gameweek}/picks/`.
The team ID is supplied on the command line; no login, session cookie or
personal token is stored. This keeps the prototype read-only and avoids
touching the deferred access-mechanism decision (issue 041).

Known live-data limitations, also emitted in every plan JSON:

- the picks payload does not expose purchase prices, so selling prices are
  approximated by current prices;
- the picks payload does not expose the saved free-transfer balance, so the
  CLI's `--free-transfers` value is used;
- double gameweeks are collapsed to one row and treated as home if either
  fixture is home; and
- blank-gameweek players cannot receive a prediction and are excluded unless
  they are owned, in which case the plan fails loudly.

### P6 - Chips are advice only

Chip output never enters the optimiser. Triple Captain and Bench Boost are
reported from simple, configurable illustrative thresholds on the proposed
plan. Free Hit and Wildcard are reported as not recommended because their
evaluation needs information outside one gameweek. These are prototype
heuristics, not agreed production chip rules.

### P7 - Backtest is walk-forward and leakage-free

The backtest trains only through 2025-26, then evaluates 2026-27 gameweeks 1-10
one gameweek at a time. Features for a gameweek use only strictly earlier rows.
For each gameweek it compares the XI and captain chosen from predictions with an
oracle XI and captain chosen from actual points, and reports MAE and RMSE.

The backtest isolates prediction and XI-selection quality from budget, transfer
and chip decisions: it selects from the full player universe rather than
simulating a legal squad across the season. Transfer-plan backtesting remains
future work.

## Alternatives considered

- **Build the prototype inside the production planning path.** Rejected: it
  would mix disposable feature and threshold choices into high-risk execution
  code and complicate approval semantics.
- **Use only the original artifact.** Rejected: it depends on `GW` and `index`,
  which are not valid next-gameweek inputs.
- **Fetch history from the live API instead of local CSVs.** Rejected: the
  public API does not expose complete prior-season per-player gameweek history,
  and local files make the backtest reproducible.
- **Declare PuLP in the protected manifests now.** Rejected: it would force a
  lock regeneration and gate churn before the experiment demonstrates value.
- **Optimise chips inside the solver.** Rejected: the prototype scope is a
  read-only plan; chip evaluation needs multi-gameweek reasoning.

## Consequences

- The prototype is reproducible offline, testable without network access and
  separable from production.
- Exact optimisation and model inference are exercised end to end.
- Live planning still requires an outbound network run by the owner; the
  sandboxed development shell cannot validate live responses.
- Selling-price and free-transfer approximations can change the recommended
  transfers. The plan JSON states these limitations explicitly.
- The prototype's feature set is intentionally narrower than a full production
  model and may be replaced before production use.

## Related documents

- `docs/DECISIONS/003-prediction-model-adapter-contract.md`
- `docs/DECISIONS/006-single-user-architecture.md`
- `AGENTS.md` sections 9-11 and 15
- `IMPLEMENTATION.md`
- `src/fpl/prototype/`
- `data/prototype/reports/`

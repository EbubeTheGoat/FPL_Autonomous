# ADR 003: Prediction model adapter contract and artifact lifecycle

## Status

Accepted

Approved by the human answers to issue `001-prediction-model-adapter` on 2026-12-06
(round 1, questions Q1-Q8), 2026-12-06 (round 2, Q9) and 2026-12-07 (round 3, Q10).

## Context

`IMPLEMENTATION.md` listed "Prediction model adapter input/output schema and artifact
lifecycle" as unresolved. The repository contains the existing XGBoost artifact
`best_fpl_xgboost_model.json` (XGBoost model format version `[3, 4, 1]`, 170 ordered
feature names, objective `reg:squarederror`), but no training pipeline or
feature-engineering code. The prediction application service starts from
already-produced model output, so the application needs a port that isolates the
model runtime from the domain and application layers.

This ADR records the contract for the first approved increment (Q8 A): an application
port plus an infrastructure XGBoost adapter that validates the exact 170-feature
schema and performs inference over a caller-supplied complete feature matrix.

It does **not** define how each feature value is derived. Answer Q1 A requires the
original training/feature-engineering definition (including window, EWM, per-90 and
short-history behaviour) before feature assembly can be implemented; that work
belongs to issue 020. No derivation formula is invented here.

## Decision

### Port (application layer)

- `fpl.application.ports.prediction_model` owns the boundary:
  - `PredictionModel` protocol with `model_version`, `feature_names` and
    `predict(request)`.
  - Immutable input types `PredictionRequest` and `PlayerSeasonFeatureRow`.
  - Immutable output type `PredictionResult`.
  - Error hierarchy `PredictionModelError` with explicit subclasses for an
    unavailable artifact, an invalid artifact, a feature-schema mismatch, invalid
    feature values, inference failure and invalid model output.
- The domain and application layers must not import `xgboost`. `xgboost` may only be
  imported by the infrastructure adapter (Q9 A; `CONTRACTS.md` 6.3; `ARCHITECTURE.md`
  8.3).
- No second prediction model or hand-written inference engine is introduced. The
  existing XGBoost artifact is the only model.

### Input schema

`PredictionRequest` carries:

- `target_gameweek_id`: the gameweek the predictions target (next gameweek only).
- `feature_names`: the ordered feature names supplied by the caller.
- `rows`: one `PlayerSeasonFeatureRow` per player season, each with
  `player_season_id` and a tuple of numeric values in the same order as
  `feature_names`.

The authoritative ordered feature list is the `learner.feature_names` array embedded
in the approved artifact. The adapter validates the request against the loaded
artifact; the request must match **exactly**, including order. The 170 names are:

```text
index, GW, position_DEF, position_FWD, position_GK, position_MID,
team_Arsenal, team_Aston Villa, team_Bournemouth, team_Brentford, team_Brighton,
team_Burnley, team_Chelsea, team_Coventry City, team_Crystal Palace, team_Everton,
team_Fulham, team_Hull City, team_Ipswich, team_Ipswich Town, team_Leeds,
team_Leicester, team_Liverpool, team_Luton, team_Man City, team_Man Utd,
team_Newcastle, team_Nott'm Forest, team_Sheffield Utd, team_Southampton,
team_Spurs, team_Sunderland, team_West Ham, team_Wolves, was_home_False,
was_home_True, assists_l1, assists_r3, assists_r5, assists_s3, assists_s5,
bonus_l1, bonus_r3, bonus_r5, bonus_s3, bonus_s5, bps_l1, bps_r3, bps_r5, bps_s3,
bps_s5, clean_sheets_l1, clean_sheets_r3, clean_sheets_r5, clean_sheets_s3,
clean_sheets_s5, creativity_l1, creativity_r3, creativity_r5, creativity_s3,
creativity_s5, goals_conceded_l1, goals_conceded_r3, goals_conceded_r5,
goals_conceded_s3, goals_conceded_s5, total_points_l1, total_points_r3,
total_points_r5, total_points_s3, total_points_s5, goals_scored_l1,
goals_scored_r3, goals_scored_r5, goals_scored_s3, goals_scored_s5, ict_index_l1,
ict_index_r3, ict_index_r5, ict_index_s3, ict_index_s5, influence_l1,
influence_r3, influence_r5, influence_s3, influence_s5, own_goals_l1,
own_goals_r3, own_goals_r5, own_goals_s3, own_goals_s5, penalties_missed_l1,
penalties_missed_r3, penalties_missed_r5, penalties_missed_s3,
penalties_missed_s5, penalties_saved_l1, penalties_saved_r3, penalties_saved_r5,
penalties_saved_s3, penalties_saved_s5, red_cards_l1, red_cards_r3, red_cards_r5,
red_cards_s3, red_cards_s5, saves_l1, saves_r3, saves_r5, saves_s3, saves_s5,
threat_l1, threat_r3, threat_r5, threat_s3, threat_s5, yellow_cards_l1,
yellow_cards_r3, yellow_cards_r5, yellow_cards_s3, yellow_cards_s5,
expected_assists_l1, expected_assists_r3, expected_assists_r5,
expected_assists_s3, expected_assists_s5, expected_goal_involvements_l1,
expected_goal_involvements_r3, expected_goal_involvements_r5,
expected_goal_involvements_s3, expected_goal_involvements_s5, expected_goals_l1,
expected_goals_r3, expected_goals_r5, expected_goals_s3, expected_goals_s5,
expected_goals_conceded_l1, expected_goals_conceded_r3,
expected_goals_conceded_r5, expected_goals_conceded_s3,
expected_goals_conceded_s5, starts_l1, starts_r3, starts_r5, starts_s3, starts_s5,
clearances_blocks_interceptions_l1, clearances_blocks_interceptions_r3,
clearances_blocks_interceptions_r5, clearances_blocks_interceptions_s3,
clearances_blocks_interceptions_s5, defensive_contribution_l1,
defensive_contribution_r3, defensive_contribution_r5,
defensive_contribution_s3, defensive_contribution_s5, recoveries_l1,
recoveries_r3, recoveries_r5, recoveries_s3, recoveries_s5, tackles_l1,
tackles_r3, tackles_r5, tackles_s3, tackles_s5, total_points_ewm,
expected_goals_ewm, expected_assists_ewm, pts_per_90_r5
```

Input rules:

- `feature_names` must be non-empty, unique and non-blank.
- `feature_names` must equal the artifact's names exactly. Missing, extra or
  reordered names fail with `FeatureSchemaMismatch`; a row whose value count differs
  from the declared names also fails explicitly.
- Each value must be an integer or float, not a boolean, finite, and representable as
  an IEEE-754 `float32`. Otherwise the request fails with
  `InvalidPredictionFeatures`.
- A player season may appear at most once in a batch; duplicates fail explicitly.
- An empty batch is accepted by the port. `create_prediction_run` remains the place
  that rejects an empty completed run.

Feature values that are not defined by this adapter are supplied by the caller:

- `index` is supplied as a fixed `0` for every inference row (Q2 A). The adapter does
  not invent a row position and therefore predictions stay batch-independent.
- Team one-hot columns are supplied by feature assembly through an explicit
  club-to-training-column mapping (Q3 A), including all-zero columns for unmapped
  clubs. The mapping itself is not defined here.
- `was_home_False` / `was_home_True` are supplied per player season by the caller
  (Q5 A); the adapter performs no fixture lookup.
- The three statistics not yet modelled by `PlayerGameweekStats`
  (`clearances_blocks_interceptions`, `recoveries`, `tackles`) will be modelled and
  ingested as approved by Q4 A when feature assembly (issue 020) is implemented.
  This increment consumes their values if supplied and does not zero-fill anything.

### Output schema

`PredictionResult` carries:

- `model_version`: the `ModelVersion` derived from the loaded artifact.
- `predictions`: one `PlayerPrediction` per supplied row, in the same order, with the
  request's `target_gameweek_id`.

Each predicted point value is a finite, unrounded `float`; negative values are
allowed (Q6 A). The adapter does not round, clip or otherwise transform model output.
Model output with a different row count or a non-finite value fails with
`InvalidModelOutput`.

### Artifact lifecycle and identity

- The artifact path is read from the environment variable
  `FPL_PREDICTION_MODEL_PATH`. There is no hardcoded fallback (Q7 A; `ARCHITECTURE.md`
  8.3). A missing or blank variable is a configuration error.
- The model version is `xgboost-sha256:<first 12 lowercase hex characters>` of the
  SHA-256 digest of the artifact file bytes (Q7 A). The verified artifact digest
  prefix is `a594863ca5a3`.
- The adapter loads the artifact once at construction and holds it immutably; it does
  not reload or silently switch model versions.
- A missing or unreadable file fails with `ModelArtifactUnavailable`. A corrupt,
  unparseable, featureless, duplicate-named or feature-count-inconsistent artifact
  fails with `InvalidModelArtifact`. Inference failures fail with
  `InferenceFailure`.

### Dependency

Q9 A approves the `xgboost` runtime dependency. Q10 A records that the human applies
the protected `pyproject.toml` / `uv.lock` edit and re-runs the loop with
protected-change approval for those files. This ADR does not authorise any other
dependency change.

## Alternatives considered

- Inferring feature-engineering formulas from the feature names (Q1 B). Rejected:
  the formulas could silently differ from training.
- Supplying the row position as `index` (Q2 B) or treating the artifact as unusable
  (Q2 C). Rejected: non-deterministic predictions or blocking an approved increment.
- Fuzzy club-name matching (Q3 B) or failing every unmapped club (Q3 C). Rejected:
  silent miscoding or unpredicted promoted clubs.
- Zero-filling the three unmodelled statistics (Q4 B). Rejected: knowingly wrong
  inputs.
- Resolving `was_home` from fixture records inside the adapter (Q5 B). Rejected:
  expands scope and duplicates feature-assembly responsibility.
- Rounding predictions (Q6 B/C). Rejected: loses expected value and has no approved
  business reason.
- Packaging the artifact with sidecar metadata (Q7 B) or trusting a caller-supplied
  version (Q7 C). Rejected: a new file format or unverifiable provenance.
- Including feature assembly in this increment (Q8 B) or limiting it to artifact
  loading only (Q8 C). Rejected: depends on unresolved work or misses the goal.

## Consequences

- The application layer can depend on `PredictionModel` without importing XGBoost.
- Inference is deterministic for a supplied matrix and model version.
- Feature assembly, eligible-player selection, club mapping and the three additional
  statistics remain outstanding in issue 020. Feature derivation is still blocked on
  the original training/feature-engineering definition required by Q1 A.
- The adapter requires `xgboost` at runtime; until the approved dependency edit is
  applied, the provisioned environment must supply it.

## Related documents

- `issues/001-prediction-model-adapter.md` (approval record, rounds 1-3)
- `CONTRACTS.md` section 6.3
- `ARCHITECTURE.md` section 8.3
- `IMPLEMENTATION.md`
- `AGENTS.md` section 9

# Roadmap / Gap Analysis

## Scope and method

This document maps the current repository state (inspected 2026-12-06) to the target described in
AGENTS.md, ARCHITECTURE.md, USE_CASES.md, DOMAIN.md, BUSINESS_RULES.md, CONTRACTS.md, and
IMPLEMENTATION.md. It is **analysis only**.

Evidence sources checked:
- src/fpl/ (all non-__pycache__ modules) and 	ests/ (all test modules).
- IMPLEMENTATION.md (verified implementation record, 2026-12-06).
- Existing issues issues/001-issues/011 and issues/README.md.
- docs/DECISIONS/001-player-price-units-and-stat-set.md.
- Protected specs: ARCHITECTURE.md, USE_CASES.md, DOMAIN.md, BUSINESS_RULES.md, CONTRACTS.md,
  AGENTS.md, TESTING.md, QUALITY_CONTROL.md.

Status meanings:
- implemented ? working code exists and is covered by tests/evidence named below.
- partial ? some foundation exists but the capability is not usable end-to-end for its stated purpose.
- missing ? no implementation evidence found.
- unverified ? cannot be confirmed from repository evidence alone (called out explicitly where used).

No src/ or 	ests/ files were changed for this analysis.

## Single-user conversion (approved 2026-12-12)

The human approved converting the project from multi-user to single-user architecture
(ADR 006). The deployment serves one application owner with one FPL account. FPL
authentication, reconnection and account-identity preservation are retained;
cross-user isolation is replaced by single-operator access control. The account domain
and its tests are framed as single-owner invariants. Owner-context configuration and
account persistence remain with issue 004; the API access mechanism remains with
issue 041.

## Current implementation snapshot (evidence)

| Area | Status | Evidence |
|---|---|---|
| Accounts domain model (single-owner link/reconnect invariants) | partial | src/fpl/domain/accounts/__init__.py (single application owner, FPLAccount, status/idempotency/identity-mismatch rules); tests 	ests/unit/domain/accounts/test_account_linking.py, 	ests/unit/domain/accounts/test_account_reconnection.py. No application service, repository, or auth adapter. |
| Prediction domain aggregate | partial | src/fpl/domain/predictions/__init__.py (ModelVersion, PlayerPrediction, PredictionRun); tests 	ests/unit/domain/predictions/test_prediction_run.py, 	est_prediction_provenance.py, 	est_player_prediction_identity.py. No model adapter, no persistence, no generation workflow beyond assembly. |
| Football-data identity/value foundations | partial | src/fpl/domain/identity.py, src/fpl/domain/data_quality.py, src/fpl/domain/provenance.py; tests 	ests/unit/domain/test_external_identifiers.py, 	est_data_quality.py, 	est_data_snapshot.py. |
| Football-data entities (club/season/player/player-season/gameweek/fixture/stats) | partial | src/fpl/domain/football_data/__init__.py (Club, Season, Player, PlayerSeason/changes, Gameweek/deadline changes, Fixture, PlayerGameweekStats, price conversion); tests under 	ests/unit/domain/football_data/ incl. 	est_club.py, 	est_gameweek.py, 	est_player_and_season.py, 	est_player_season.py, 	est_player_price.py, 	est_player_gameweek_stats.py, 	est_player_gameweek_stats_official_set.py, 	est_fixture.py. No fixture result/difficulty; no repositories/ingestion orchestration. |
| Season-rules domain + history/versioning | implemented | src/fpl/domain/football_data/season_rules.py; tests 	ests/unit/domain/football_data/test_season_rules.py, 	est_season_rules_metadata.py, 	est_season_rules_provenance.py. |
| Season-rules application ports/workflow | implemented | src/fpl/application/ports/season_rules.py, src/fpl/application/ports/unit_of_work.py, src/fpl/application/season_rules.py; tests 	ests/unit/application/test_season_rules_assembly.py, 	est_season_rules_refresh.py, 	ests/unit/infrastructure/test_in_memory_season_rules_repository.py. |
| Season-rules supplement + live sync composition | implemented | src/fpl/data/season_rules/2026_27.json, src/fpl/infrastructure/providers/season_rules_supplement.py, season_rules_sync.py; tests 	ests/unit/infrastructure/test_season_rules_supplement.py, 	est_season_rules_sync.py. |
| FPL HTTP transport + bootstrap-static client/runtime | partial (rules extraction only) | src/fpl/application/ports/http.py, src/fpl/infrastructure/http.py, src/fpl/infrastructure/providers/fpl_api.py, pl_api_runtime.py; tests 	ests/unit/application/test_http_contracts.py, 	ests/unit/infrastructure/test_http_policies.py, 	est_httpx_transport.py, 	est_fpl_bootstrap_client.py, 	est_fpl_api_rule_payload.py, 	est_fpl_api_runtime.py, opt-in 	ests/integration/test_fpl_api_live.py. No general FPL account/team/read/write endpoints beyond bootstrap-static rule extraction. |
| Element-summary stats ingestion adapter | partial | src/fpl/infrastructure/providers/element_summary.py; fixture 	ests/fixtures/fpl/element_summary_124_2026_27.json; tests 	ests/unit/infrastructure/test_fpl_element_summary_client.py, 	est_fpl_element_summary_stats.py, opt-in 	ests/integration/test_fpl_element_summary_live.py. No persistence/orchestration/snapshot creation. |
| Freshness policy/guard | partial | src/fpl/domain/freshness.py, src/fpl/application/freshness.py; tests 	ests/unit/domain/test_freshness.py, 	ests/unit/application/test_freshness_policies.py. Used by prediction assembly only; no optimisation/execution/scheduling callers. |
| Prediction application assembly service | partial | src/fpl/application/predictions.py (create_prediction_run); tests 	ests/unit/application/test_prediction_generation.py. Starts from already-produced predictions; no model port call, no persistence, no eligible-player selection workflow. |
| Persistence (season rules only) | partial | src/fpl/infrastructure/database/* (SQLAlchemy models/repos/UoW/config/migration), src/fpl/infrastructure/persistence/memory.py; tests 	ests/unit/infrastructure/test_sqlalchemy_season_rules_repository.py, 	est_sqlalchemy_season_rules_migration.py, 	est_sqlalchemy_season_rules_publication.py, 	est_database_configuration.py, opt-in 	ests/integration/test_postgresql_season_rules.py. No schemas/repos for teams, predictions, players, fixtures, plans, execution, snapshots. |
| Quality-control/tooling | implemented (separate from product) | quality_control/, scripts/validate.py, 	ests/test_*.py, 	ests/security/test_quality_control_security.py, CI config present. Not an FPL product capability. |

## Use-case coverage (USE_CASES.md)

| Use case | Status | Evidence checked | Gap / note |
|---|---|---|---|
| UC-001 Connect FPL account | partial | Domain only: src/fpl/domain/accounts/__init__.py enforces one-account-per-owner, ownership, identity preservation; tests 	ests/unit/domain/accounts/test_account_linking.py, 	est_account_reconnection.py. | Missing application service, repository port/impl, FPL auth flow, secure credential storage, initial sync trigger. Existing issue: issues/004-account-application-services.md (open). Auth flow/signatures undecided there. |
| UC-002 Reconnect an expired FPL account | partial | Domain reconnect/identity-mismatch rules in src/fpl/domain/accounts/__init__.py; tests in 	est_account_reconnection.py. | Missing application service, auth adapter, sync after reconnect. Covered by issues/004-account-application-services.md. |
| UC-003 Initial team synchronisation | missing | No FPLTeam/squad/lineup/budget/free-transfer/chip-state domain model; no team-sync application service; no FPL team-read adapter; no team persistence. Searched src/fpl for team/squad/lineup/sync: none found. | Needs team-state domain + FPL read adapter + sync/reconciliation service + persistence. Depends on account/auth decisions. |
| UC-004 Detect and reconcile an external team change | missing | No sync comparison logic, no plan invalidation hooks, no team-state storage. | Needs UC-003 foundation plus change detection and plan impact rules integration. |
| UC-005 Retrieve player and fixture information | partial | Domain entities exist for player/season/gameweek/fixture/stats (src/fpl/domain/football_data/__init__.py); element-summary HTTP adapter exists (src/fpl/infrastructure/providers/element_summary.py); bootstrap-static adapter exists for rules payload. | Missing bootstrap/fixtures/players ingestion adapters, missing fixture-result/difficulty representation (issue 003), missing validated-data store/orchestration, missing provenance/DataSnapshot creation during ingestion, missing freshness wiring to scheduled retrieval. Related: issues/003-fixture-results-and-difficulty.md, issues/010-player-gameweek-stat-ingestion.md done for adapter only. |
| UC-006 Generate player-point predictions | partial | Domain PredictionRun and application create_prediction_run exist with freshness/coverage/provenance enforcement; tests in domain/application prediction tests. | Missing model adapter port/impl (issue 001, undecided schema/artifact lifecycle), missing eligible-player selection/data-prep workflow, missing prediction persistence/reuse (issue 002), missing orchestration that builds snapshots and calls model. |
| UC-007 Optimise a user's FPL squad | missing | No optimisation module/service/policy in src/fpl. No candidate evaluation, transfer-cost/points-hit calculator, lineup/captain/chip strategy evaluator. | Large capability; split into proposed issues below. Also blocked by prediction availability, team state, rules/preferences integration. |
| UC-008 Generate a TeamManagementPlan | missing | No TeamManagementPlan domain model, no planning application service. | Needs plan aggregate, versioning, provenance, validation. |
| UC-009 Present a plan for approval | missing | No API/UI/read model for plans; no plan aggregate. | Depends on UC-008 and an interface decision (API/frontend shape undecided). |
| UC-010 Approve a plan | missing | No approval workflow/state transition/audit record implementation. | Needs plan aggregate + authz + persistence. |
| UC-011 Reject a plan | missing | No rejection workflow/record. | Needs plan aggregate. |
| UC-012 Manually modify a proposed plan | missing | No plan versioning/modification/validation workflow. | Needs plan aggregate and optimisation/rule validation services. |
| UC-013 Refresh an existing plan | missing | No refresh/reassessment workflow. | Needs plans, predictions, team sync, comparison rules. |
| UC-014 Invalidate a plan | missing | No invalidation workflow/state. | Needs plan aggregate and change-detection hooks. |
| UC-015 Execute an explicitly approved plan | missing | No execution domain/application/infrastructure. No FPL write adapter. | High-risk; requires explicit FPL auth/write contract, idempotency/reconciliation design, and safety tests before any live use. |
| UC-016 Automatically execute eligible normal team changes | missing | No scheduler/execution eligibility/auto-exec policy implementation. | Depends on execution core + scheduling + user preferences. |
| UC-017 Execute a chip-enabled plan after explicit approval | missing | No chip execution path. | Depends on execution core; chip activation must remain explicitly approved (AGENTS/BR). |
| UC-018 Reconcile an uncertain execution result | missing | No execution attempt/action model or reconciliation workflow. | Safety-critical; must distinguish confirmed/failed/partial/uncertain (ARCH 13.3). |
| UC-019 Recover from partial execution | missing | No partial-execution recovery. | Depends on UC-018 and team sync. |
| UC-020 Request human intervention | missing | No escalation/notification/workflow state for unresolved execution. | Depends on execution records + notification channel decision. |
| UC-021 Create a gameweek TeamSnapshot | missing | No TeamSnapshot model/repository/service. | Needs team-state model and persistence. |
| UC-022 Review historical team performance | missing | No historical read models/APIs; no snapshots/plans/execution/prediction history storage. | Depends on snapshot/prediction/plan/execution persistence. |
| UC-023 Run scheduled planning | missing | No scheduler/jobs. Freshness thresholds exist (src/fpl/application/freshness.py) but no trigger runner. | Existing issue: issues/005-scheduling-and-gameweek-triggers.md (open, scheduler/transition detection undecided). |
| UC-024 Run final pre-deadline validation | missing | No pre-deadline validation workflow/job. | Depends on planning, sync, execution eligibility, scheduling. |

## Architecture / product capability coverage

| Capability (ARCHITECTURE / AGENTS) | Status | Evidence checked | Gap / note |
|---|---|---|---|
| Modular monolith + dependency direction | partial | Package layout exists (domain/, pplication/, infrastructure/); domain modules have no FastAPI/SQLAlchemy imports ( inspected domain files). | No entrypoints layer; only season-rules vertical slice follows ports/adapters end-to-end. |
| Identity and accounts (ARCH 5.1) | partial | Domain model only (src/fpl/domain/accounts/__init__.py), framed as single-owner invariants. | No auth state persistence, no preferences, no account repo/UoW, no secure credential handling. |
| Players and football data (ARCH 5.2) | partial | Domain entities + season-rules snapshot; element-summary adapter; bootstrap-static rule extraction. | No full player/fixture/gameweek ingestion pipeline, no fixture results/difficulty (issue 003), no persistence/read models for football data, no availability/news model beyond unmodeled. |
| Team management / actual FPL team state (ARCH 5.3) | missing | No FPLTeam, Squad, Lineup, Budget, FreeTransferBalance, captain/chip state, team sync, or snapshot. | Core blocker for UC-003/004/007-024. |
| Predictions (ARCH 5.4) | partial | PredictionRun + provenance + assembly service + freshness guard. | Missing model adapter (issue 001), prediction persistence (issue 002), feature preparation, eligible-player selection, run reuse. |
| Optimisation (ARCH 5.5) | missing | No optimisation code. | Needs objective/constraints implementation aligned to BR/AGENTS section 9; must not modify team or call FPL. |
| Planning (ARCH 5.6) | missing | No plan aggregate/service/lifecycle. | Needs TeamManagementPlan versions, approval state, invalidation, reassessment. |
| Execution (ARCH 5.7) | missing | No execution attempt/action models, no FPL write adapter, no reconciliation. | Safety-critical; must follow AGENTS section 10/ARCH 13 exactly. |
| Historical records and reporting (ARCH 5.8) | missing | No snapshots/plans/execution/prediction history storage or read APIs. | PredictionRun/season-rules history exist as domain concepts only (predictions not persisted). |
| Data ingestion (AGENTS responsibility) | partial | Rule-values extraction + element-summary adapter + supplement loader. | No scheduled/commanded ingestion for bootstrap fixtures/events/elements/teams, no team/picks ingestion, no persistence. |
| Squad optimisation (AGENTS) | missing | No code. | See UC-007 gaps. |
| Transfer planning (AGENTS) | missing | No code. | Depends on optimisation + plan model. |
| Chip timing/strategy (AGENTS) | missing | Season-rules model chip counts/sets only; no chip availability state, no timing/strategy evaluation, no execution. | Needs chip-state model, rules windows from API (undecided source detail), optimiser policy. |
| Captain and vice-captain selection (AGENTS) | missing | No code. | Part of optimisation/lineup selection. |
| Execution of decisions (AGENTS) | missing | No code. | Safety-critical boundary; no live FPL writes. |
| API (FastAPI) (ARCH 14) | missing | No pp/api, no FastAPI routes/schemas/dependencies, no auth middleware. pyproject.toml has no FastAPI dependency. | Requires decision on API scope/auth contract; do not add deps without approval. |
| Frontend (AGENTS) | missing | No frontend code/assets. | Requires product/UX/stack decision. |
| Scheduling (ARCH 10, AGENTS) | missing | No scheduler/job runner. Freshness default 24h approved in code comments/docs only as policy. | Issue 005 open; scheduler technology undecided. |
| Monitoring/observability (ARCH 15.5, 21) | missing | No structured logging config, metrics, tracing, alerting. | Needs decision; must not log secrets (AGENTS 11/ARCH 15.5). |
| Deployment / runtime entry point (AGENTS) | missing | No app entrypoint, no worker process, no container/deploy config. DB config exists for Neon. | Needs deployment topology decision (ARCH 21). |
| Prediction model integration (XGBoost) | missing | est_fpl_xgboost_model.json exists in repo root but no adapter code loads/validates it. | Issue 001 open (schema/artifact lifecycle undecided). |
| Backtesting predictions/optimiser (trustworthiness) | missing | No backtest harness, no historical outcome comparison pipeline. | Needed before trusting autonomous decisions; requires historical data + prediction persistence. |
| Safety rules before real FPL actions (trustworthiness) | partial | Safety rules documented (AGENTS 10, BR/ARCH/UC execution sections); freshness guard exists. | No execution code to enforce them; no pre-live checklist/kill-switch/dry-run mode implemented. Must be built with execution. |

## Proposed issues created (gap -> issue)

Existing issues (kept, not duplicated): 001 prediction model adapter (open), 002 prediction persistence (open), 003 fixture results/difficulty (open), 004 account application services (open), 005 scheduling/triggers (open), 006 price/stat set (done), 007 human Neon/season seed (open, human), 008 human GitHub protection (open, human), 009 human DECISIONS path reconciliation (open, human), 010 element-summary ingestion adapter (done).

New proposed issues created by this analysis:

| Issue | Covers gap | Depends on (issues) | Key undecided decision before implementation |
|---|---|---:|---|
| 012 FPLTeam domain model | Team state aggregate (UC-003/007 foundation) | - | Purchase/selling-price representation consistent with BR-015/ADR 001; exact budget/free-transfer fields exposed by FPL. |
| 013 FPL read adapter (team/picks) | Official team-state retrieval | 004,012 | Auth mechanism/token storage (004); exact FPL endpoints/fields. |
| 014 Initial team synchronisation (UC-003) | Sync service | 012,013 | Missing-data/staleness policy details; persistence target for current team state. |
| 015 TeamSnapshot model + persistence (UC-021) | Immutable snapshots | 012 | Duplicate-event handling policy; snapshot schema scope. |
| 016 External team-change reconciliation (UC-004) | Detect/reconcile external changes | 014,015 | Plan-impact integration contract before plans exist. |
| 017 Bootstrap-static ingestion (players/clubs/events/fixtures) | UC-005 data ingestion | - | Endpoint/field mapping scope; which entities persisted now. |
| 018 Player availability/news model | Availability for prediction/optimisation | 017 | Availability/status semantics and fields. |
| 019 Football-data persistence | Store football data/history | 017,010 | Minimal schema scope for UC-006/007. |
| 020 Prediction feature assembly (UC-006) | Feature prep + eligible players | 001,017,019 | Model input schema (001). |
| 021 Prediction-run reuse policy | Select valid run for optimisation | 002 | "Valid for reuse" rule (freshness/coverage). |
| 022 Player valuation + horizon heuristic | Optimisation valuation | - | Heuristic formula/weights/horizon (AGENTS 9 allows heuristic but not formula). |
| 023 Transfer combination evaluator | Transfers/costs/hits | 012,022 | Selling-price/budget edge semantics; BR details for hits. |
| 024 Lineup/captain selector | XI/bench/captain | 012,022 | None beyond rules, but DGW/blank data dependency. |
| 025 Chip strategy evaluation | Chip timing/strategy | 012,022 | Per-chip timing/windows and API source; some chip rules unverified (IMPLEMENTATION). |
| 026 Optimisation orchestrator (UC-007) | End-to-end optimisation | 021-025 | User preference model (hard/soft) representation. |
| 027 TeamManagementPlan domain | Plan aggregate/lifecycle | 012 | Lifecycle states/transition table. |
| 028 Generate plan service (UC-008) | Plan generation | 026,027 | Provenance completeness requirements. |
| 029 Plan approval/rejection (UC-010/011) | Approval workflows | 027 | Authz model. |
| 030 Manual plan modification (UC-012) | User edits + revalidation | 027 | Points-hit user limit representation. |
| 031 Plan refresh/invalidation (UC-013/014) | Reassessment/invalidation | 014,027,028 | "Material change"/marginal-improvement thresholds (must not invent BR). |
| 032 FPL write adapter contract | Safe FPL mutations | 004 | Official write endpoint behaviour/idempotency; HIGH RISK. |
| 033 ExecutionAttempt/Action domain | Execution audit model | 027 | State machine detail for uncertain/reconciled. |
| 034 Pre-execution validation (UC-024 core) | Eligibility checks | 014,027,029,033 | Deadline source/timezone handling; auto-exec policy inputs. |
| 035 Execute approved plan (UC-015/017) | Execution orchestration | 032,033,034 | Action ordering rules (ARCH 21 unresolved). |
| 036 Reconciliation (UC-018) | Uncertain outcome handling | 014,032,033 | What counts as confirmatory evidence per action type. |
| 037 Partial execution recovery (UC-019) | Recovery | 035,036,031 | Safe-continuation policy. |
| 038 Auto execution/pre-deadline (UC-016/024) | Auto exec | 005,034,035 | Scheduler/trigger (005), auto-exec preferences. |
| 039 Human intervention (UC-020) | Escalation | 033,036 | Notification channel. |
| 040 Historical read models (UC-022) | Reporting/read side | 002,015,027,033 | Which metrics are required for "performance". |
| 041 API single-operator access context | API foundation | 004 | Framework dependency approval; access mechanism (trusted deployment vs operator login). |
| 042 API endpoints | Team/plan/execution APIs | 014,028,029,035,040,041 | API contract scope. |
| 043 Frontend review UI | UI | 042 | Stack/UX decision. |
| 044 Observability/audit | Logs/metrics/tracing | 035 | Tooling/stack decision. |
| 045 Deployment/runtime entrypoint | Runnable service/workers | 005,041 | Deployment topology. |
| 046 Backtesting/dry-run harness | Trust/safety validation | 020,026,035 | Metrics/data scope; historical seasons source. |

## Recommended build order (dependency- and safety-oriented)

1. **Unblock human/protected decisions first (no code):** 007 (rotate Neon credential / approve production season id / seed rules), 009 (reconcile DECISIONS/ path in protected docs), 008 (GitHub protection/Dependabot). Also resolve open decisions in 001/002/003/004/005 before dependent code.
2. **Data + identity foundations:** 017 bootstrap ingestion mapping (fixtures/events/elements) with provenance; 003 fixture result/difficulty decision+model; 018 availability model; 019 football-data persistence (minimal). In parallel, complete 001 (model adapter contract/impl) and 002 (prediction persistence) once decisions are approved.
3. **Prediction pipeline:** 020 feature assembly + eligible-player selection; 021 prediction-run reuse policy; wire freshness into ingestion/prediction flows. Add backtest hooks early (start 046 design) before trusting outputs.
4. **Team state:** 012 FPLTeam domain; 013 FPL read adapter; 014 initial sync (UC-003); 015 snapshots; 016 external-change reconciliation (UC-004).
5. **Optimisation core (small slices):** 022 valuation/horizon heuristic (decision first); 024 lineup/captain; 023 transfer evaluator; 025 chip strategy; 026 orchestrator (UC-007). Keep each independently testable.
6. **Planning + approval:** 027 plan aggregate; 028 plan generation; 029 approve/reject; 030 manual modification; 031 refresh/invalidation.
7. **Execution safety core (highest risk, last before any live action):** 032 FPL write adapter contract (fake transport only) + 033 execution domain; 034 preflight; 036 reconciliation; 035 execute approved plan; 037 partial recovery; 039 human intervention. Require dry-run/backtesting (046) and explicit human go/no-go before any real FPL writes.
8. **Automation and interfaces:** 005 scheduling/trigger decision+impl; 038 auto-exec/pre-deadline; 041 API auth; 042 API; 043 frontend; 040 historical reporting; 044 observability; 045 deployment.

Reasoning: this follows the UC priority in USE_CASES.md (accounts/sync -> data/predictions -> optimisation/plans -> approval -> execution/recovery -> history -> scheduling) while inserting the unresolved decisions that block safe implementation. It keeps AGENTS safety rules central: no execution before reconciliation/idempotency, no chip auto-activation, no live network in tests, and no protected-file/dependency changes without human approval.

## Trustworthiness and pre-live safety checklist (gaps, not implemented)

- Backtesting: no harness exists to compare predicted points vs actuals or to simulate optimiser decisions over past gameweeks (missing). Needs historical data persistence + prediction persistence first.
- Prediction quality evaluation: no metrics/reporting pipeline (missing).
- Optimiser simulation/dry-run: no "what would have happened" replay (missing).
- FPL write safety: no write adapter, no execution state machine, no reconciliation, no kill-switch, no dry-run mode (missing). AGENTS section 10 rules remain unimplemented.
- Security/ops: no authn/authz for API, no rate limiting, no secret store integration, no audit log surfacing (missing/unverified depending on deployment). Protected-file and quality gates exist in-repo.
- Data freshness: policy exists but not wired into optimisation/execution/scheduling (partial).

## Unverified / blocked by decision

- "Best" squad/transfer/chip decisions are not verifiable until valuation heuristic, preference model, and chip timing rules are decided.
- Live FPL write behaviour (idempotency, error payloads, partial acceptance) is unverified from repo; must be confirmed before issue 032/035.
- Whether current season-rules supplement covers all future-season fields is unverified for non-2026/27 seasons (by design).
- Production deployment readiness is unverified; only DB config/migration evidence exists.

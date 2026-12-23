# CONTRACTS.md

# Module and Integration Contracts

## 1. Purpose

This document defines the contracts between the major components of the autonomous FPL Classic team-management system.

It specifies:

- What each module is responsible for.
- What information it accepts.
- What information it returns.
- What dependencies it may use.
- What errors it must communicate.
- How modules interact without violating architectural boundaries.
- How external systems are integrated.

This document complements:

- `DOMAIN.md` — domain concepts and aggregate boundaries.
- `BUSINESS_RULES.md` — business rules and invariants.
- `USE_CASES.md` — system workflows.
- `ARCHITECTURE.md` — architectural structure.
- `TESTING.md` — testing and test-first requirements.

The contracts define expected behaviour, not mandatory class names or exact Python signatures.

The implementation agent must not invent additional business behaviour when translating these contracts into code.

---

# 2. General contract principles

## 2.1 Explicit inputs and outputs

Every application operation and module boundary must have clearly defined inputs and outputs.

A component must not depend on undocumented global state or hidden side effects.

## 2.2 Domain independence

Domain objects must not depend on:

- FastAPI.
- SQLAlchemy.
- PostgreSQL.
- Redis.
- HTTP clients.
- External FPL response schemas.
- XGBoost-specific classes.
- Background-job frameworks.

External representations must be translated at the appropriate boundary.

## 2.3 Ownership

Each module must have a clear responsibility for the information and behaviour it owns.

Another module may request an operation or retrieve information, but must not bypass the owning module's rules.

## 2.4 Explicit failure

A contract must distinguish between:

- Successful result.
- Valid result with warnings or uncertainty.
- Invalid input.
- Business-rule rejection.
- Missing information.
- External dependency failure.
- Uncertain external outcome.

An error must not be silently converted into a successful result.

## 2.5 No unnecessary abstractions

Do not create an interface for every class or operation.

Introduce interfaces where they protect a meaningful boundary, support dependency inversion, or improve testability.

## 2.6 Type and validation

Inputs and outputs must have explicit types and validation requirements.

Pydantic may be used at application and API boundaries.

Domain validation must remain independent of Pydantic where practical.

---

# 3. Core module contracts

## 3.1 Account module

**Owns:** The single application owner (`User`), `FPLAccount` and management preferences.

### Responsibilities

- Maintain application owner identity.
- Associate one FPL account with the single application owner.
- Preserve FPL account identity during reconnection.
- Manage authentication state.
- Retrieve management preferences.
- Record preference versions.

### Required inputs

Depending on the operation:

- Application owner identity.
- FPL authentication information.
- Existing FPL account identity.
- Updated preference values.

### Expected outputs

- Account connection result.
- FPL account identity.
- Authentication status.
- Management preference data.
- Preference version.
- Reconnection result.

### Dependencies

May depend on:

- Account repository abstraction.
- Owner repository abstraction.
- Authentication adapter interface.
- Preference persistence.

Must not depend on:

- Optimisation implementation.
- Team execution implementation.
- Direct FPL HTTP response structures.

### Important constraints

- The single application owner has exactly one associated FPL account.
- Reconnection must preserve account identity.
- A different FPL account must not silently replace the existing one.
- The deployment must prevent unauthorised access to the single owner's data.

---

## 3.2 Player and football-data module

**Owns:** Player, PlayerSeason, PlayerGameweekStats, Fixture, Gameweek, Season and SeasonRules.

### Responsibilities

- Maintain player identity and season-specific information.
- Maintain historical player statistics.
- Represent fixtures and gameweeks.
- Provide applicable season rules.
- Validate and expose relevant football data.

### Required inputs

- External player data.
- External fixture data.
- Gameweek information.
- Season information.
- Relevant historical statistics.

### Expected outputs

- Validated player information.
- Player-season information.
- Historical gameweek statistics.
- Upcoming fixture information.
- Applicable SeasonRules.
- Data freshness and provenance information.

### Dependencies

May depend on:

- Player and fixture repository abstractions.
- FPL data-provider interface.
- External data adapters.

Must not depend on:

- Team-management optimisation.
- Plan approval.
- Execution.

### Important constraints

- Player identity must persist across seasons.
- Season-specific information must remain associated with its season.
- Historical statistics must not be silently overwritten.
- Missing or stale data must be distinguishable from confirmed information.

---

## 3.3 Team-management module

**Owns:** FPLTeam and its current actual team state.

### Responsibilities

- Maintain the application's representation of the actual FPL team.
- Synchronise official team state.
- Validate changes to current team state.
- Manage budget and free-transfer information.
- Create historical TeamSnapshots.
- Expose current team information to planning workflows.

### Required inputs

For synchronisation:

- FPL account identity.
- Authentication context.
- External team-state data.

For team-state operations:

- FPLTeam identity.
- Validated team-state information.
- Applicable SeasonRules.

### Expected outputs

- Current FPLTeam state.
- Synchronisation result.
- Detected team changes.
- TeamSnapshot.
- Relevant validation result.

### Dependencies

May depend on:

- FPL team-provider interface.
- Team repository abstraction.
- SeasonRules provider.
- Snapshot persistence.

Must not depend on:

- XGBoost model implementation.
- Optimisation algorithm.
- Plan execution logic.

### Important constraints

- Official FPL state is authoritative.
- The module must not accept an invalid team state.
- Proposed plans must not mutate actual team state.
- Historical snapshots must remain immutable.

---

## 3.4 Prediction module

**Owns:** PredictionRun, PlayerPrediction and prediction provenance.

### Responsibilities

- Prepare model input.
- Request predictions from the model adapter.
- Validate prediction results.
- Create immutable PredictionRuns.
- Associate predictions with the relevant players and gameweek.
- Preserve model and data provenance.

### Required inputs

- Target gameweek.
- Eligible players.
- Required player features.
- Feature ordering.
- Prediction cutoff.
- Model version or configured model identity.

### Expected outputs

A completed PredictionRun containing:

- PredictionRun identity.
- Target gameweek.
- Model version.
- Data cutoff.
- Prediction timestamp.
- Player predictions.
- Relevant provenance.

### Dependencies

May depend on:

- Player-data provider interface.
- Prediction-model interface.
- Prediction repository abstraction.

Must not depend on:

- FPLTeam.
- User preferences.
- Transfer-planning logic.
- Execution services.

### Important constraints

- The XGBoost model predicts the next gameweek only.
- The module must not generate invented future XGBoost predictions.
- Completed PredictionRuns are immutable.
- Predictions must use information available at the prediction cutoff.
- Invalid or incomplete outputs must not be published as completed runs.

---

## 3.5 Optimisation module

**Owns:** Squad evaluation, candidate strategy evaluation and optimisation policies.

### Responsibilities

- Evaluate candidate squads.
- Evaluate transfer combinations.
- Calculate player future values.
- Apply points-hit costs.
- Evaluate formations and lineups.
- Evaluate captain and vice-captain choices.
- Evaluate chip strategies.
- Apply user preferences.
- Select the best valid strategy.

### Required inputs

- Current FPLTeam state.
- PredictionRun.
- Player and fixture information.
- Applicable SeasonRules.
- User preferences.
- Planning horizon.
- Relevant chip availability.
- Relevant transfer and budget information.

### Expected outputs

An optimisation result containing:

- Proposed squad.
- Proposed transfers.
- Proposed starting XI.
- Formation.
- Bench order.
- Captain.
- Vice-captain.
- Chip recommendation, if applicable.
- Expected-points evaluation.
- Transfer costs and points hits.
- Planning horizon.
- Assumptions and uncertainty.
- References to the inputs used.

### Dependencies

May depend on:

- Domain models and rules.
- Prediction provider interface.
- Player-data provider interface.
- SeasonRules provider.
- User-preference provider.

Must not depend on:

- FastAPI.
- SQLAlchemy.
- Direct FPL API submission.
- ExecutionAttempt persistence.
- External transfer execution.

### Important constraints

- The optimisation objective is expected FPL points over the planning horizon.
- Candidate strategies must be evaluated as complete feasible strategies.
- The optimiser must obey official rules and hard preferences.
- Soft preferences may influence strategy ranking.
- Points hits must respect user-configured allowances.
- Optimisation must not mutate the actual FPLTeam.

---

## 3.6 Planning module

**Owns:** TeamManagementPlan, plan versions and approval history.

### Responsibilities

- Convert optimisation results into proposed plans.
- Validate proposed plans.
- Manage plan lifecycle.
- Record approvals and rejections.
- Support manual modifications.
- Reassess existing plans.
- Invalidate plans when necessary.
- Determine whether previous approval remains applicable.

### Required inputs

- FPLTeam planning baseline.
- Optimisation result.
- Applicable SeasonRules.
- User preferences and version.
- PredictionRun reference.
- Relevant data provenance.
- Manual modifications, if supplied.
- Approval decisions.

### Expected outputs

- TeamManagementPlan.
- Plan version.
- Validation result.
- Plan lifecycle status.
- Approval or rejection record.
- Reassessment result.
- Invalidation reason where applicable.

### Dependencies

May depend on:

- Team-management provider interface.
- Optimisation provider interface.
- Plan repository abstraction.
- SeasonRules provider.
- Preference provider.

Must not depend on:

- Direct FPL API execution.
- HTTP clients.
- XGBoost model implementation.

### Important constraints

- A plan must preserve its planning inputs.
- A plan must not mutate actual team state.
- Approval applies to a specific plan version.
- Material modifications require new approval.
- Invalid plans cannot be executed.
- Plan history must be preserved.

---

## 3.7 Execution module

**Owns:** ExecutionAttempt and ExecutionAction.

### Responsibilities

- Determine execution eligibility.
- Validate current team state.
- Validate plan and approval status.
- Submit eligible actions.
- Track action-level progress.
- Handle external failures.
- Reconcile uncertain outcomes.
- Recover from partial execution.
- Escalate unresolved situations.

### Required inputs

- TeamManagementPlan identity and version.
- Approval or automatic-execution eligibility.
- Current FPLTeam state.
- Authentication context.
- Applicable SeasonRules.
- Relevant execution action details.

### Expected outputs

- ExecutionAttempt.
- Individual ExecutionAction outcomes.
- Reconciliation result.
- Updated actual team state where confirmed.
- Execution status.
- Escalation requirement where applicable.

### Dependencies

May depend on:

- FPL execution-provider interface.
- Team-state provider interface.
- Plan provider interface.
- Execution repository abstraction.
- SeasonRules provider.
- Notification interface.

Must not depend on:

- XGBoost model implementation.
- Direct optimisation algorithm.
- FastAPI request objects.

### Important constraints

- Only eligible plans may execute.
- Actual team state must be checked before execution.
- Every action must be tracked individually.
- Uncertain actions must be reconciled.
- Blind retries are prohibited.
- Completed actions must not be duplicated.
- Chip activation requires explicit approval.

---

## 3.8 Historical and reporting module

**Owns:** Historical retrieval and reporting operations.

### Responsibilities

- Retrieve TeamSnapshots.
- Retrieve historical player statistics.
- Retrieve PredictionRuns.
- Retrieve historical plans and approvals.
- Retrieve ExecutionAttempts.
- Compare predictions with actual points.
- Provide historical information to the user.

### Required inputs

- User identity.
- FPLTeam identity.
- Gameweek or date range.
- Relevant record identifiers.
- Reporting filters.

### Expected outputs

- Historical team state.
- Historical predictions.
- Actual versus predicted points.
- Historical transfer information.
- Plan and approval history.
- Execution outcomes.

### Dependencies

May depend on:

- Read-oriented repository interfaces.
- Historical data repositories.
- Reporting/query services.

Must not mutate historical records as part of ordinary reporting operations.

---

# 4. Application operation contracts

This section defines the expected behaviour of important application operations.

These operations may be implemented as functions, classes or other suitable application-service structures.

They do not imply that every operation needs its own class.

## 4.1 SynchroniseTeam

**Purpose:** Retrieve and reconcile the official FPL team state.

### Input

- Application owner identity or FPL account identity.
- Authentication context.

### Output

- Synchronisation status.
- Updated FPLTeam state where successful.
- Detected changes.
- Data freshness information.
- Relevant warnings.

### Failure conditions

- Invalid authentication.
- FPL platform unavailable.
- Invalid external response.
- Incomplete required team information.

### Side effects

- Updates current team representation.
- May create a TeamSnapshot.
- May trigger plan reassessment or invalidation.

---

## 4.2 RetrievePlayerData

**Purpose:** Obtain validated player, fixture and gameweek information.

### Input

- Target season.
- Target gameweek.
- Required data categories.

### Output

- Validated player data.
- Fixture information.
- Availability information.
- Historical statistics.
- Data freshness and provenance.

### Failure conditions

- External data source unavailable.
- Invalid response.
- Required information missing.
- Data cannot satisfy freshness requirements.

### Side effects

- May update stored player and fixture information.

---

## 4.3 GeneratePredictions

**Purpose:** Produce a valid PredictionRun.

### Input

- Target gameweek.
- Eligible players.
- Feature data.
- Prediction cutoff.
- Model identity or version.

### Output

- Completed PredictionRun.
- Player predictions.
- Model and data provenance.

### Failure conditions

- Model unavailable.
- Invalid model artifact.
- Missing required features.
- Invalid inference output.

### Side effects

- Persists a completed PredictionRun and its predictions.

---

## 4.4 OptimiseSquad

**Purpose:** Identify the best feasible strategy.

### Input

- Current team state.
- PredictionRun.
- Player and fixture information.
- SeasonRules.
- User preferences.
- Planning horizon.

### Output

- Optimisation result.
- Proposed squad.
- Transfers.
- Lineup.
- Captain and vice-captain.
- Chip evaluation.
- Expected-points assessment.
- Assumptions and uncertainty.

### Failure conditions

- Invalid or unavailable inputs.
- No valid candidate strategy.
- Missing critical information.
- Inconsistent team state.

### Side effects

- None on actual FPLTeam state.
- The result may be persisted as part of the planning workflow if required.

---

## 4.5 GenerateTeamManagementPlan

**Purpose:** Create a proposed plan from an optimisation result.

### Input

- Current FPLTeam baseline.
- Optimisation result.
- SeasonRules.
- Preference version.
- PredictionRun reference.
- Planning metadata.

### Output

- New TeamManagementPlan.
- Plan version.
- Validation result.
- Plan lifecycle status.

### Failure conditions

- Invalid optimisation result.
- Stale team baseline.
- Invalid proposed squad.
- Invalid transfers or chip decision.
- Missing required provenance.

### Side effects

- Persists the plan.
- Does not change actual team state.

---

## 4.6 ApprovePlan

**Purpose:** Record explicit approval of a particular plan version.

### Input

- Application owner identity.
- TeamManagementPlan identity.
- Plan version.

### Output

- Approval record.
- Updated plan status.

### Failure conditions

- Plan does not belong to the user.
- Plan is invalidated.
- Plan version has changed.
- Plan is not awaiting approval.

### Side effects

- Records approval history.
- Does not execute the plan by itself.

---

## 4.7 ModifyPlan

**Purpose:** Apply user-requested changes to a proposed plan.

### Input

- User identity.
- Plan identity and version.
- Requested modifications.

### Output

- Modified plan version.
- Validation result.
- Updated approval requirement.

### Failure conditions

- Invalid modifications.
- User lacks ownership.
- Plan is no longer modifiable.
- Changes violate official FPL rules or user hard constraints.

### Side effects

- Records the modified plan version.
- Preserves the previous version and its approval history.
- Requires new approval when materially modified.

---

## 4.8 RefreshPlan

**Purpose:** Reassess an existing plan using updated information.

### Input

- Plan identity and version.
- Current team state.
- Latest valid PredictionRun.
- Updated player and fixture information.
- Current preferences.
- Applicable SeasonRules.

### Output

- Reassessment result.
- Existing plan validity.
- Recommendation to preserve, replace or invalidate.
- Replacement plan where appropriate.

### Failure conditions

- Insufficient data to establish validity.
- Current team state unavailable.
- Required prediction information invalid.

### Side effects

- May create a replacement plan.
- May invalidate an existing plan.
- Must preserve plan and approval history.

---

## 4.9 ExecutePlan

**Purpose:** Execute eligible actions from a valid plan.

### Input

- Plan identity and version.
- Approval or automatic-execution eligibility.
- Current authentication context.

### Output

- ExecutionAttempt.
- Action-level outcomes.
- Reconciliation status.
- Final or unresolved execution state.

### Failure conditions

- Plan invalid.
- Approval invalid or missing.
- Authentication failure.
- Stale team state.
- Deadline passed.
- External execution failure.
- Uncertain action outcome.

### Side effects

- Sends external operations to FPL.
- Records execution actions.
- Updates local team state only after appropriate reconciliation.

---

## 4.10 ReconcileExecution

**Purpose:** Establish actual outcomes of submitted execution actions.

### Input

- ExecutionAttempt identity.
- Expected actions.
- Latest official FPL team state.

### Output

- Confirmed successful actions.
- Confirmed failed actions.
- Uncertain actions.
- Updated actual team state where established.
- Recommended continuation or escalation decision.

### Failure conditions

- Official team state unavailable.
- External data insufficient to establish outcomes.
- Reconciliation remains inconclusive.

### Side effects

- Updates action-level statuses.
- Updates current team representation where confirmed.
- May resume, stop or escalate the execution workflow.

---

# 5. Repository contracts

## 5.1 General

Repositories provide persistence operations for domain aggregates or independently managed entities.

Application operations depend on repository abstractions where persistence is required.

Infrastructure implements those abstractions.

Do not create a repository for every domain class.

## 5.2 Repository responsibilities

A repository should:

- Retrieve the relevant aggregate or entity.
- Persist changes.
- Respect aggregate ownership.
- Support required identity lookups.
- Preserve historical records.
- Avoid exposing infrastructure implementation details.

A repository should not:

- Perform HTTP requests.
- Execute optimisation algorithms.
- Apply unrelated business workflows.
- Decide whether a plan should be approved.
- Perform FPL transfers.

## 5.3 Expected repository boundaries

| Repository responsibility | Primary data |
|---|---|
| Owner/account persistence | Application owner (User), FPLAccount and preferences |
| Player data persistence | Player, PlayerSeason and PlayerGameweekStats |
| Fixture/season persistence | Season, Gameweek, Fixture and SeasonRules |
| Team persistence | FPLTeam |
| Snapshot persistence | TeamSnapshot |
| Prediction persistence | PredictionRun and its predictions |
| Plan persistence | TeamManagementPlan and approval history |
| Execution persistence | ExecutionAttempt and ExecutionActions |

These are logical repository responsibilities. The final number of repository implementations must be determined by access patterns and aggregate boundaries.

## 5.4 Persistence invariants

- Aggregate roots control their own invariants.
- Child value objects must not be independently modified outside their owning aggregate.
- Completed PredictionRuns must remain immutable.
- Historical snapshots must remain immutable.
- Approval history must be preserved.
- Execution action history must be preserved.

---

# 6. External integration contracts

## 6.1 FPL data-provider interface

**Purpose:** Retrieve official FPL information.

### Expected capabilities

- Retrieve current team state.
- Retrieve player information.
- Retrieve fixtures.
- Retrieve gameweek information.
- Retrieve relevant player statistics.
- Retrieve transfer and chip information where available.

### Responsibilities

The adapter must:

- Handle authentication.
- Handle HTTP communication.
- Apply timeouts.
- Parse external responses.
- Validate response structure.
- Translate external data into application-compatible representations.
- Preserve relevant source timestamps and provenance.
- Communicate failures explicitly.

### Constraints

- External API schemas must not leak into the domain.
- The adapter must not make optimisation decisions.
- External data must not be assumed complete or current without validation.

---

## 6.2 FPL execution-provider interface

**Purpose:** Submit eligible team-management actions to the official FPL platform.

### Expected capabilities

Subject to actual official API support:

- Submit transfers.
- Update team selection.
- Update captain and vice-captain.
- Update bench order.
- Activate an approved chip.

### Responsibilities

The adapter must:

- Authenticate requests.
- Translate application actions into external request formats.
- Validate basic request requirements.
- Submit external operations.
- Return external response information.
- Distinguish confirmed responses from uncertain outcomes.
- Preserve relevant response metadata for reconciliation.

### Critical constraint

A successful HTTP response is not necessarily proof that the complete intended team state has been achieved.

The execution workflow must reconcile actual official state after relevant operations.

The adapter must not automatically retry uncertain transfers.

---

## 6.3 Prediction-model interface

**Purpose:** Isolate model inference from the prediction domain.

### Expected capabilities

- Load or access a model version.
- Validate model availability.
- Accept model-compatible features.
- Generate predictions.
- Expose model identity and version information.

### Input

- Validated feature data.
- Expected feature order.
- Model version or model identity.

### Output

- Player prediction values.
- Model metadata.
- Inference status.

### Failure conditions

- Model file missing.
- Model artifact invalid.
- Feature mismatch.
- Inference failure.
- Invalid output.

### Constraints

- Model-specific libraries remain in infrastructure.
- The domain must not import XGBoost.
- Predictions must not silently use a different model version.
- The model must not receive information unavailable at the prediction cutoff.

---

## 6.4 Notification interface

**Purpose:** Notify users about relevant workflow events.

Possible events include:

- FPL account requires reconnection.
- New plan available.
- Plan requires approval.
- Plan invalidated.
- Plan materially changed.
- Execution completed.
- Execution failed.
- Human intervention required.

Notification failure must not reverse an already successful team-management operation.

The system must retain the underlying event or status so that the user can still retrieve the information.

---

# 7. Cross-module communication contracts

## 7.1 Account to team management

The account module provides:

- FPL account identity.
- Authentication context or an appropriate secure credential reference.

The team-management module uses this information to request synchronisation.

It must not access raw account credentials directly unless explicitly required by the authentication boundary.

## 7.2 Team management to prediction

The player-data and team-management capabilities provide relevant information.

The prediction module receives the eligible player data and features required for the target gameweek.

Prediction must not depend on which players a particular user owns.

## 7.3 Prediction to optimisation

The prediction module provides a completed PredictionRun.

The optimiser consumes that run and its associated player predictions.

The optimiser must be able to identify:

- Target gameweek.
- Model version.
- Prediction cutoff.
- Data provenance.

## 7.4 Team management to optimisation

The team-management module provides the current actual team state.

The optimiser uses it as the baseline for candidate strategy evaluation.

The optimiser must not modify that baseline.

## 7.5 Optimisation to planning

The optimisation module returns a strategy result.

The planning module converts that result into a TeamManagementPlan.

The planning module is responsible for plan lifecycle and approval, not the optimisation algorithm.

## 7.6 Planning to execution

The planning module provides:

- Plan identity.
- Plan version.
- Proposed actions.
- Approval status.
- Relevant provenance.
- Current validity status.

The execution module independently verifies that the plan is still eligible before acting.

It must not trust an old approval or cached plan state without checking current validity.

## 7.7 Execution to team management

The execution module submits actions and obtains reconciliation information.

The team-management module updates actual team state based on confirmed official information.

Execution must not directly fabricate a new actual team state from intended actions.

---

# 8. Important data contracts

The following describe the minimum information required at important boundaries.

They are conceptual schemas. Exact Python types, database representations and API schemas must be designed during implementation.

## 8.1 Prediction result

A prediction result must identify:

- Player identity.
- PlayerSeason identity.
- Target gameweek.
- Predicted points.
- PredictionRun identity.
- Model version.
- Prediction cutoff.

## 8.2 Optimisation result

An optimisation result must identify:

- Source FPLTeam state or baseline.
- Source PredictionRun.
- Applicable SeasonRules version.
- Preference version.
- Planning horizon.
- Proposed squad.
- Proposed transfers.
- Proposed lineup.
- Formation.
- Bench order.
- Captain and vice-captain.
- Chip recommendation.
- Expected points evaluation.
- Transfer costs and points hits.
- Assumptions and uncertainty.

## 8.3 TeamManagementPlan

A plan must identify:

- Plan identity.
- FPLTeam identity.
- Plan version.
- Proposed actions.
- Planning baseline.
- PredictionRun reference.
- Model version.
- Preference version.
- SeasonRules version.
- Planning timestamp.
- Data cutoff.
- Planning horizon.
- Lifecycle status.
- Approval history.

## 8.4 ExecutionAttempt

An execution attempt must identify:

- Attempt identity.
- Plan identity and version.
- FPLTeam identity.
- Attempt timestamp.
- Individual actions.
- Action statuses.
- External response information.
- Reconciliation results.
- Overall attempt status.

## 8.5 Synchronisation result

A synchronisation result must identify:

- FPLTeam identity.
- Retrieval timestamp.
- Source.
- Successfully retrieved information.
- Missing information.
- Detected changes.
- Freshness status.
- Failure information, if any.

---

# 9. Error contracts

## 9.1 Error categories

Failures should be distinguishable by category.

| Category | Meaning |
|---|---|
| Validation error | Input or data structure is invalid |
| Domain error | A business rule or invariant was violated |
| Not found | Required entity or resource does not exist |
| Conflict | Current state conflicts with the requested operation |
| Authentication error | Credentials or authentication are invalid |
| Authorisation error | Caller cannot perform the operation |
| External dependency error | An external system failed |
| Data quality error | Required information is incomplete, stale or unreliable |
| Execution uncertainty | External action outcome cannot yet be established |
| Internal error | Unexpected application failure |

## 9.2 Error propagation

- Infrastructure errors must be translated at appropriate boundaries.
- Domain errors must remain meaningful.
- API errors must not expose internal implementation details.
- Background jobs must record failures with sufficient context.
- Execution uncertainty must enter reconciliation rather than generic retry handling.

## 9.3 Error context

Where appropriate, failures should include:

- Operation name.
- Relevant entity identity.
- Error category.
- Timestamp.
- Correlation ID.
- Safe diagnostic information.

Sensitive authentication information must never be included.

---

# 10. API contracts

The API exposes application operations to the authenticated application owner.

The exact routes and JSON schemas will be defined separately.

The API must follow these rules:

1. Request and response schemas are separate from domain entities.
2. Every protected operation enforces the single-operator access boundary.
3. Endpoints invoke application operations rather than implementing business workflows.
4. Responses must communicate validation and business-rule failures clearly.
5. Long-running workflows should not require an HTTP request to remain open.
6. Asynchronous operations must expose a way to retrieve their current status.
7. Approval must identify the exact plan version.
8. Execution requests must not bypass execution eligibility checks.

Potential API capability groups:

| Capability | Example operations |
|---|---|
| Accounts | Connect, reconnect, inspect connection |
| Team | Retrieve current team, synchronise |
| Predictions | Retrieve PredictionRun information |
| Optimisation | Request optimisation |
| Plans | Generate, retrieve, refresh, modify |
| Approval | Approve, reject |
| Execution | Retrieve attempt status, request eligible execution |
| History | Retrieve snapshots, predictions and execution history |

The final API contract must be designed after the corresponding application operations are understood.

---

# 11. Background-job contracts

Background jobs must invoke application operations through the same contracts used by other entrypoints.

Examples:

| Job | Application operation |
|---|---|
| Player-data refresh | RetrievePlayerData |
| Prediction refresh | GeneratePredictions |
| Plan refresh | RefreshPlan |
| Deadline validation | Validate execution eligibility |
| Automatic execution | ExecutePlan |
| Execution reconciliation | ReconcileExecution |
| Snapshot creation | CreateTeamSnapshot |

Jobs must account for:

- Duplicate delivery.
- Concurrent execution.
- Process interruption.
- Missed schedules.
- Expired authentication.
- External service failure.
- Deadline constraints.

A background job must not implement a separate copy of domain rules.

---

# 12. Concurrency and idempotency contracts

## 12.1 Team-level concurrency

Conflicting operations against one FPLTeam must not execute concurrently.

The system must protect against:

- Two execution attempts operating on the same team simultaneously.
- A team synchronisation racing with execution.
- A plan being modified while execution is starting.
- Duplicate scheduled jobs.

The implementation must choose an appropriate concurrency-control mechanism.

## 12.2 Plan-version consistency

Approval and execution must refer to a specific plan version.

A newer plan version must not silently inherit approval for materially changed actions.

## 12.3 Idempotent operations

Operations such as data retrieval, synchronisation and plan-status inspection should be designed to tolerate repeated requests where practical.

Operations that create records must use suitable uniqueness or deduplication controls.

## 12.4 External action uncertainty

External transfer submission is not assumed to be idempotent.

An uncertain operation must be reconciled against official FPL state before any retry or continuation.

---

# 13. Contract testing requirements

Every important module boundary must have tests that verify its contract.

Tests should cover:

- Valid inputs and outputs.
- Invalid inputs.
- Missing information.
- Unexpected external responses.
- Domain-rule violations.
- Dependency failures.
- State changes.
- Duplicate requests.
- Concurrency where relevant.
- Uncertain execution outcomes.

External adapters should be tested against controlled representations of the external system.

Application tests should verify that dependencies are called correctly and that their results are handled appropriately.

Domain tests should verify behaviour without requiring external infrastructure.

All implementation must follow test-first development.

---

# 14. Unresolved contract decisions

The following must be resolved when their implementation becomes necessary.

| Area | Outstanding decision |
|---|---|
| FPL authentication | Exact authentication flow and credential contract |
| FPL API | Verified endpoints, request formats and response formats |
| Transfer execution | Exact external operation sequence and ordering |
| Repository interfaces | Exact method signatures and query capabilities |
| Unit of work | Transaction and persistence coordination contract |
| Prediction model | Exact input and output schema matching the trained artifact |
| Future valuation | Exact heuristic input and output representation |
| Optimisation | Exact representation of candidate strategies and evaluation breakdown |
| Job system | Exact job payloads, retry policy and scheduling contract |
| Notifications | Delivery guarantees and supported channels |
| API | Exact route structure, request schemas and response schemas |
| Concurrency | Exact locking and version-check strategy |

Do not guess these details.

Research external FPL API behaviour where necessary and document assumptions before implementation.

---

# 15. Instructions to the coding agent

Before implementing a module or integration:

1. Identify the relevant domain concepts.
2. Identify the owning module.
3. Read the corresponding business rules.
4. Read the relevant use case.
5. Identify the contract at the boundary.
6. Define the required inputs and outputs.
7. Identify possible failure conditions.
8. Write tests for the contract.
9. Implement the minimum necessary behaviour.
10. Verify that the implementation respects dependency direction.

Do not:

- Make modules access another module's internal persistence models.
- Pass SQLAlchemy models into domain operations.
- Pass raw external FPL response dictionaries into domain entities.
- Allow the optimiser to execute external actions.
- Allow the execution module to bypass plan approval and validation.
- Allow infrastructure to own business rules.
- Introduce unnecessary interfaces or generic abstractions.
- Invent exact API schemas or FPL endpoint behaviour without verification.
- Implement multiple unrelated workflows in one large service.

**Every module must have a clear responsibility, every boundary must have an explicit contract, and every important operation must have testable behaviour.**
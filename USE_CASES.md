# USE_CASES.md

# Use Cases — Autonomous FPL Management System

## 1. Purpose

This document describes the interactions and workflows supported by the autonomous FPL Classic team-management system.

It defines:

- Who or what initiates an operation.
- What must be true before the operation begins.
- The expected sequence of behaviour.
- Alternative and failure scenarios.
- The expected outcome.

This document complements:

- `DOMAIN.md` — domain concepts, identities, relationships and aggregate boundaries.
- `BUSINESS_RULES.md` — business rules and invariants.
- `ARCHITECTURE.md` — architectural boundaries and responsibilities.
- `CONTRACTS.md` — interfaces and external integration contracts.
- `TESTING.md` — test-first development requirements.

Use cases describe observable system behaviour. They do not require every step to become a separate class, service or function.

---

# 2. Actors

| Actor | Responsibility |
|---|---|
| Application User (the single owner) | Connects the FPL account, configures preferences, reviews plans and approves or rejects actions |
| FPL Platform | Provides authoritative team state and accepts team-management operations |
| Prediction System | Generates player-point predictions using the trained XGBoost model |
| Optimisation System | Evaluates candidate squads, transfers, lineups and chips |
| Planning Scheduler | Initiates scheduled planning and refresh operations |
| Execution Scheduler | Initiates eligible execution workflows around gameweek deadlines |
| Application Administrator | Handles exceptional operational issues requiring human intervention |

The Prediction System, Optimisation System and schedulers are internal system responsibilities, not necessarily independent services or agents.

---

# 3. General workflow

The main team-management workflow is:

1. Connect an FPL account.
2. Synchronise the official FPL team.
3. Retrieve relevant player, fixture and gameweek information.
4. Generate a PredictionRun.
5. Optimise the squad and team selection.
6. Generate a TeamManagementPlan.
7. Validate the plan.
8. Present the plan to the user.
9. Receive approval, rejection or manual modifications.
10. Reassess the plan when relevant information changes.
11. Validate the plan again before execution.
12. Execute approved or eligible automatic actions.
13. Reconcile the result with the official FPL platform.
14. Preserve the historical and execution records.

This is the overall workflow. Individual use cases below describe its constituent operations and alternative paths.

---

# 4. Account management

## UC-001: Connect FPL account

**Primary actor:** Application User

**Goal:** Connect an existing FPL account to the application.

### Preconditions

- The user has an application account.
- The user has access to an FPL account.
- The authentication mechanism is available.

### Main flow

1. User initiates FPL account connection.
2. System begins the configured authentication process.
3. User provides the required authentication information or completes the authentication flow.
4. System verifies the credentials or authentication result.
5. System identifies the corresponding FPL account.
6. System associates the FPL account with the application user.
7. System retrieves the associated FPL team identity.
8. System stores the account association.
9. System initiates initial team synchronisation.
10. System informs the user that the account has been connected.

### Alternative flows

**A. Authentication fails**

1. System rejects the authentication attempt.
2. System informs the user.
3. No invalid account association is created.

**B. Account already connected to this user**

1. System recognises the existing account identity.
2. System reauthenticates or refreshes the existing connection.
3. System preserves the existing account association.

**C. Account does not match the configured owner**

1. System rejects the association.
2. System does not expose any other account information.
3. The existing association remains unchanged.

### Postconditions

- The user has one associated FPL account.
- The FPL account identity is preserved.
- The system can attempt authenticated operations.

---

## UC-002: Reconnect an expired FPL account

**Primary actor:** Application User

**Goal:** Restore authentication without replacing the existing FPL account.

### Preconditions

- The user has an existing FPL account association.
- Authentication has expired or become invalid.

### Main flow

1. System detects an authentication failure or expiration.
2. System marks the connection as requiring reauthentication.
3. System informs the user.
4. User completes the configured reauthentication process.
5. System verifies the authenticated FPL identity.
6. System confirms that it matches the previously associated account.
7. System restores the connection.
8. System synchronises the latest team state.

### Alternative flows

**A. Reauthentication identifies a different FPL account**

1. System rejects the reconnection.
2. Existing account association remains unchanged.
3. User is informed that the authenticated account does not match.

**B. Reauthentication fails**

1. System retains the existing account association.
2. Connection remains unauthenticated.
3. Authenticated operations remain unavailable.

### Postconditions

- The original FPL account identity remains associated with the user.
- Authentication is restored only after successful verification.

---

# 5. Team synchronisation

## UC-003: Initial team synchronisation

**Primary actor:** System

**Goal:** Retrieve and establish the application's representation of the user's current FPL team.

### Preconditions

- An FPL account is connected.
- Authentication is valid.
- The FPL platform is accessible.

### Main flow

1. System requests the user's current team information.
2. FPL platform returns available team data.
3. System validates the external response.
4. System translates the external data into the application's domain representation.
5. System identifies the current squad.
6. System retrieves available lineup, captaincy, budget, transfer and chip information.
7. System reconciles the retrieved state with the application's records.
8. System establishes the current FPLTeam state.
9. System records synchronisation metadata.
10. System makes the synchronised team available to planning workflows.

### Alternative flows

**A. Authentication is invalid**

- System stops synchronisation.
- User is asked to reconnect.

**B. External response is malformed**

- System rejects the invalid response.
- It does not corrupt the existing team state.
- The failure is recorded.

**C. Some data is unavailable**

- System records which information is missing.
- Previously retrieved information is distinguishable from current information.
- Planning must respect the resulting uncertainty.

**D. FPL platform is unavailable**

- System retains the last known team state.
- It marks the state as potentially stale.
- It does not claim synchronisation succeeded.

### Postconditions

- Current team state is synchronised where data is available.
- Missing or stale information is identifiable.
- Historical records remain preserved.

---

## UC-004: Detect and reconcile an external team change

**Primary actor:** System

**Goal:** Detect changes made directly on the official FPL platform.

### Preconditions

- The user has a connected FPL account.
- The system has previously synchronised team state.

### Main flow

1. System retrieves current official team state.
2. System compares it with its stored current team state.
3. System identifies changes.
4. System updates the current team representation.
5. System records relevant changes.
6. System identifies affected pending or unexecuted plans.
7. System initiates plan reassessment or invalidation according to business rules.

### Alternative flows

**A. No change detected**

- Current team state remains unchanged.
- No unnecessary plan regeneration occurs.

**B. Change makes an existing plan invalid**

- The affected plan is invalidated.
- Its history is preserved.
- A replacement plan may be generated.

**C. Change does not affect an existing plan**

- The plan remains valid if its approved actions and assumptions remain valid.

### Postconditions

- Application state reflects the latest successfully retrieved official state.
- Affected plans have been reassessed.

---

# 6. Data and prediction workflows

## UC-005: Retrieve player and fixture information

**Primary actor:** System

**Goal:** Obtain the information required for prediction and optimisation.

### Preconditions

- Relevant FPL data sources are accessible.
- The target gameweek is identifiable.

### Main flow

1. System retrieves relevant player information.
2. System retrieves season-specific player information.
3. System retrieves player-gameweek statistics.
4. System retrieves upcoming fixtures.
5. System retrieves fixture difficulty information.
6. System retrieves relevant availability information.
7. System validates and normalises retrieved data.
8. System identifies missing, stale or uncertain information.
9. System makes validated information available to prediction and optimisation workflows.

### Alternative flows

**A. Some player information is missing**

- System records the missing information.
- It does not fabricate values.
- The effect on prediction and planning is evaluated.

**B. Fixture information changes**

- System updates the relevant fixture representation.
- Affected predictions and plans are considered for reassessment.

**C. Data source is unavailable**

- System records the failure.
- It may use previously retrieved information only where freshness and validity requirements permit.

### Postconditions

- Relevant data is available with provenance and freshness information.
- Uncertainty is represented explicitly.

---

## UC-006: Generate player-point predictions

**Primary actor:** Prediction System

**Goal:** Generate next-gameweek player-point predictions.

### Preconditions

- A valid model file is available.
- Required player features are available.
- The target gameweek is known.
- The prediction cutoff is defined.

### Main flow

1. System identifies eligible players for the target gameweek.
2. System retrieves the required features.
3. System verifies feature availability and ordering.
4. System loads or accesses the configured XGBoost model.
5. System generates next-gameweek predictions.
6. System validates the prediction output.
7. System creates a PredictionRun.
8. System associates each prediction with the relevant player and season.
9. System records the model version, target gameweek, prediction cutoff and data provenance.
10. System marks the completed PredictionRun as immutable.
11. System makes the run available to optimisation workflows.

### Alternative flows

**A. Model file is unavailable or invalid**

- Prediction generation fails.
- System records the failure.
- It must not fabricate model predictions.

**B. Required features are missing**

- System identifies affected players or inputs.
- It does not silently substitute arbitrary values.
- The run is rejected or incomplete according to defined prediction validity requirements.

**C. Prediction output is invalid**

- System rejects the invalid output.
- It does not publish an invalid PredictionRun as completed.

**D. An earlier PredictionRun exists**

- System may reuse it only if it satisfies the defined freshness and validity requirements.
- Reuse must be recorded in plan provenance.

### Postconditions

- A valid immutable PredictionRun exists.
- Predictions cover the required eligible players.
- The run is traceable to its model and input data.

---

# 7. Optimisation and planning

## UC-007: Optimise a user's FPL squad

**Primary actor:** Optimisation System

**Goal:** Identify the best feasible squad and team selection for the user.

### Preconditions

- Current FPLTeam state is synchronised.
- A valid PredictionRun exists.
- Applicable SeasonRules are available.
- Relevant player and fixture information is available.
- User preferences are available.

### Main flow

1. System retrieves the current squad and team state.
2. System retrieves the applicable PredictionRun.
3. System retrieves user preferences.
4. System identifies the planning horizon.
5. System calculates player valuations.
6. System combines next-gameweek XGBoost predictions with future-gameweek heuristic estimates.
7. System generates feasible candidate squad strategies.
8. System evaluates normal transfers.
9. System evaluates relevant chip strategies.
10. System validates candidate squads against official FPL rules.
11. System evaluates expected points over the planning horizon.
12. System accounts for transfer costs and applicable points hits.
13. System considers user preferences.
14. System compares feasible candidate strategies.
15. System selects the best valid strategy under the configured objective.
16. System produces the recommended squad strategy and its supporting evaluation information.

### Alternative flows

**A. No better strategy exists**

- System may recommend retaining the current squad.
- It still evaluates the best valid starting XI and captaincy.

**B. No valid candidate is found**

- System reports that no valid candidate was produced.
- It must not return an invalid squad as an acceptable recommendation.

**C. Critical data is uncertain**

- System flags the uncertainty.
- It may generate a reviewable recommendation.
- It must not treat unsafe assumptions as confirmed.

**D. Chip strategy is preferable**

- System includes the chip strategy as a recommendation.
- It does not activate the chip.

**E. User's preferences restrict feasible strategies**

- System obeys hard constraints.
- Soft preferences influence ranking but may be overridden.

### Postconditions

- A recommended feasible strategy exists, or the system reports why it could not produce one.
- The actual FPLTeam remains unchanged.
- The optimisation inputs and results can be traced.

---

## UC-008: Generate a TeamManagementPlan

**Primary actor:** System

**Goal:** Convert an optimisation result into an actionable proposed plan.

### Preconditions

- A valid current team baseline exists.
- A valid optimisation result exists.
- The relevant rules and preferences are known.

### Main flow

1. System retrieves the optimisation result.
2. System compares the proposed squad with the current squad.
3. System identifies proposed transfers.
4. System constructs the proposed squad.
5. System determines the proposed starting XI.
6. System determines formation.
7. System determines bench order.
8. System determines captain and vice-captain.
9. System determines whether a chip is recommended.
10. System calculates relevant transfer costs and points hits.
11. System validates the complete proposed plan.
12. System records the planning inputs and provenance.
13. System creates a TeamManagementPlan.
14. System assigns the appropriate initial lifecycle status.
15. System makes the plan available for user review.

### Alternative flows

**A. No transfers are recommended**

- Plan contains no proposed transfers.
- It may still contain lineup, bench and captaincy changes.

**B. Chip is recommended**

- Plan records the chip decision.
- It remains subject to explicit chip approval.

**C. Validation fails**

- System rejects the invalid plan.
- It records the reason.
- It must not submit the invalid plan for approval.

**D. Current team baseline changes during planning**

- System detects that the planning baseline is stale.
- It must synchronise and reassess before presenting an executable plan.

### Postconditions

- A valid TeamManagementPlan exists.
- The actual FPLTeam remains unchanged.
- The plan records the exact inputs used to generate it.

---

## UC-009: Present a plan for approval

**Primary actor:** Application User

**Goal:** Review the complete proposed team-management plan.

### Preconditions

- A valid TeamManagementPlan exists.
- The plan is eligible for user review.

### Main flow

1. System presents the proposed transfers.
2. System presents the proposed squad.
3. System presents the starting XI and formation.
4. System presents the bench order.
5. System presents captain and vice-captain.
6. System presents any proposed chip.
7. System presents applicable transfer costs and points hits.
8. System presents relevant uncertainty and supporting explanations.
9. User reviews the plan.

### Alternative flows

**A. User requests clarification**

- System provides available explanations and relevant evaluation information.
- The plan remains unchanged.

**B. User does not respond**

- Plan remains pending approval until another lifecycle event occurs.
- Automatic execution rules may apply if enabled.

### Postconditions

- The user has been given the opportunity to review the plan.
- The plan's current version remains identifiable.

---

## UC-010: Approve a plan

**Primary actor:** Application User

**Goal:** Authorise a specific plan version.

### Preconditions

- A valid plan exists.
- The plan is awaiting approval.
- The plan has not been invalidated.

### Main flow

1. User reviews the plan.
2. User explicitly approves it.
3. System verifies that the plan version is still eligible for approval.
4. System records the approval decision.
5. System records the approving user and timestamp.
6. System associates approval with the exact plan version.
7. System changes the plan lifecycle status to approved.

### Alternative flows

**A. Plan was invalidated before approval**

- System rejects the approval operation.
- User is shown the updated plan status.

**B. Plan changed after being displayed**

- System does not apply approval to a materially different version.
- User must review and approve the latest version.

### Postconditions

- The exact plan version is approved.
- Approval history is preserved.

---

## UC-011: Reject a plan

**Primary actor:** Application User

**Goal:** Decline a proposed plan.

### Preconditions

- A plan is awaiting approval.

### Main flow

1. User reviews the plan.
2. User rejects it.
3. System records the rejection.
4. System records the timestamp and relevant feedback if provided.
5. System updates the plan lifecycle status.

### Alternative flows

**A. User requests a revised plan**

- System uses the feedback as input to a new planning operation.
- The rejected plan remains preserved.

### Postconditions

- The rejected plan cannot be executed.
- Its rejection history remains available.

---

## UC-012: Manually modify a proposed plan

**Primary actor:** Application User

**Goal:** Modify proposed team-management actions before approval.

### Preconditions

- A plan exists and is available for review.
- The plan has not already been executed.

### Main flow

1. User selects the plan for modification.
2. User changes one or more proposed actions.
3. System creates or updates the appropriate plan version.
4. System validates the modified squad.
5. System validates transfers and applicable costs.
6. System validates formation, lineup, bench and captaincy.
7. System validates chip availability and approval requirements.
8. System records the modification history.
9. System presents the modified plan for approval.

### Alternative flows

**A. Modification violates official FPL rules**

- System rejects the invalid modification.
- It explains the validation failure.
- The previous valid plan version is preserved.

**B. Modification exceeds the user's points-hit allowance**

- System rejects the modification.

**C. Modification materially changes an already approved plan**

- Previous approval is not carried over.
- New approval is required.

### Postconditions

- A valid modified plan version exists, or the modification is rejected.
- The original plan and its history remain preserved.

---

# 8. Plan refresh and invalidation

## UC-013: Refresh an existing plan

**Primary actor:** Planning Scheduler or Application User

**Goal:** Determine whether an existing plan remains the best appropriate strategy.

### Preconditions

- An existing plan is available.
- Updated data or a scheduled refresh justifies reassessment.

### Main flow

1. System identifies the plan requiring reassessment.
2. System retrieves the latest relevant team state.
3. System retrieves updated predictions and player information.
4. System retrieves current preferences and applicable rules.
5. System evaluates whether the existing plan remains valid.
6. System calculates the effect of relevant changes.
7. System compares the existing plan with a refreshed strategy.
8. System considers expected benefit, execution complexity, risk and remaining time.
9. System determines whether to preserve, reassess or replace the plan.
10. System records the reassessment outcome.

### Alternative flows

**A. No material change**

- Existing plan remains valid.
- Approval may remain valid.

**B. Refreshed plan offers a better strategy**

- System evaluates whether the expected improvement justifies replacing the existing plan.
- If replacement is justified, a new plan version is created.

**C. Refreshed plan offers only a marginal improvement**

- System may preserve the existing plan if the improvement does not justify the additional cost or risk.

**D. Existing plan is no longer valid**

- System invalidates it.
- A replacement plan may be generated.

### Postconditions

- The plan's validity and suitability have been reassessed.
- Previous versions and approval history remain preserved.

---

## UC-014: Invalidate a plan

**Primary actor:** System

**Goal:** Prevent execution of a plan whose approved actions or assumptions are no longer valid.

### Preconditions

- A pending or approved plan exists.
- A relevant change has been detected.

### Main flow

1. System detects a relevant change.
2. System determines whether the change affects plan validity.
3. System identifies affected actions and assumptions.
4. System invalidates the plan if required.
5. System records the reason and timestamp.
6. System preserves existing approval history.
7. System initiates replacement planning when appropriate.
8. System requests new approval if the replacement plan requires it.

### Alternative flows

**A. Change does not affect plan validity**

- Plan remains valid.
- Existing approval may be preserved.

**B. Change requires reassessment but not invalidation**

- System reassesses the plan.
- It preserves the plan if its approved actions remain valid.

### Postconditions

- Invalid plans cannot be executed.
- The invalidation decision is auditable.

---

# 9. Execution workflows

## UC-015: Execute an explicitly approved plan

**Primary actor:** Execution Scheduler or System

**Goal:** Apply approved team-management actions to the official FPL platform.

### Preconditions

- A valid approved plan exists.
- Authentication is valid.
- The deadline has not passed.
- The plan is not invalidated.
- Required external operations are available.
- Relevant execution preconditions are satisfied.

### Main flow

1. System retrieves the approved plan version.
2. System retrieves the latest official FPL team state.
3. System compares actual state with the plan's baseline.
4. System validates the plan against current SeasonRules.
5. System verifies the approval is still valid.
6. System verifies that proposed actions remain appropriate.
7. System creates an ExecutionAttempt.
8. System identifies the individual ExecutionActions.
9. System executes the actions in a safe, valid order.
10. System records each action's progress and result.
11. System retrieves the official FPL team state again.
12. System reconciles actual state with the intended result.
13. System updates the application's current team representation.
14. System records the execution outcome.
15. System marks the plan and attempt with their appropriate final statuses.

### Alternative flows

**A. Team state differs from the planning baseline**

- System stops before executing actions.
- It synchronises and reassesses the plan.
- It generates a replacement plan if necessary.

**B. Authentication expires**

- System stops execution.
- It requests reconnection.
- It does not continue unauthenticated operations.

**C. Plan is invalidated**

- System refuses execution.
- It records the reason.

**D. An action fails**

- System records the failure.
- It follows the execution recovery workflow.

**E. Execution result is uncertain**

- System stops further actions.
- It follows UC-018.

### Postconditions

- Official FPL state is reconciled with the result.
- Each execution action has a recorded outcome.
- The execution attempt is auditable.

---

## UC-016: Automatically execute eligible normal team changes

**Primary actor:** Execution Scheduler

**Goal:** Execute eligible normal team-management changes when the user has enabled automatic execution but has not responded before the deadline.

### Preconditions

- Automatic execution is enabled for the single account.
- A valid plan exists.
- No explicit user response has been received.
- The gameweek deadline is approaching.

### Main flow

1. Scheduler identifies eligible plans.
2. Scheduler checks whether the current time has reached the configured ten-minute-before-deadline execution point.
3. System verifies that automatic execution remains enabled.
4. System verifies that the plan is valid.
5. System checks whether the plan contains chip activation.
6. System excludes unapproved chip activation.
7. System retrieves the latest official team state.
8. System validates the remaining eligible actions.
9. System creates an ExecutionAttempt.
10. System executes eligible normal team changes.
11. System reconciles the official team state.
12. System records the result.
13. System informs the user.

### Alternative flows

**A. Automatic execution is disabled**

- No automatic execution occurs.
- The system waits for explicit approval.

**B. User explicitly rejects the plan**

- No execution occurs.

**C. User approves the plan**

- The explicit approval workflow applies.

**D. Plan is stale or invalid**

- System does not execute it.
- System synchronises and reassesses.

**E. Plan includes a chip**

- Chip activation is excluded unless explicitly approved.
- Eligible normal actions may proceed only if they remain valid independently and the resulting plan is still appropriate.

**F. Critical uncertainty exists**

- System stops automatic execution.
- It requests user intervention where possible.

### Postconditions

- Only eligible normal actions have been executed.
- Unapproved chips remain unactivated.
- Execution results are reconciled and recorded.

---

## UC-017: Execute a chip-enabled plan after explicit approval

**Primary actor:** Application User and Execution Scheduler

**Goal:** Execute a plan that includes chip activation.

### Preconditions

- The proposed chip is available.
- The plan is valid.
- The user has explicitly approved the chip activation.
- All normal execution preconditions are satisfied.

### Main flow

1. User reviews the chip-enabled plan.
2. User explicitly approves the chip activation.
3. System records approval against the exact plan version.
4. System retrieves the latest official team state.
5. System verifies chip availability and plan validity.
6. System creates an ExecutionAttempt.
7. System executes the approved chip-related actions.
8. System reconciles the official FPL team state.
9. System records the result.

### Alternative flows

**A. User has not explicitly approved the chip**

- System refuses chip activation, even when automatic execution is enabled.

**B. Chip is no longer available**

- System stops execution.
- Plan is invalidated or reassessed.

**C. Team state has changed**

- System stops and reassesses before execution.

### Postconditions

- Chip activation occurs only after explicit approval.
- Its execution result is recorded and reconciled.

---

# 10. Execution recovery

## UC-018: Reconcile an uncertain execution result

**Primary actor:** System

**Goal:** Establish whether an action succeeded when the external operation returned an uncertain result.

### Preconditions

- An execution action is in progress.
- The external operation timed out or returned an ambiguous result.

### Main flow

1. System marks the affected action as uncertain.
2. System stops all subsequent execution actions.
3. System retrieves the official FPL team state.
4. System compares the actual state with the expected result.
5. System identifies confirmed successful actions.
6. System identifies confirmed failed actions.
7. System identifies unresolved actions.
8. System records the reconciliation evidence.
9. System updates the application's current team representation.

### Alternative flows

**A. Reconciliation confirms success**

- System marks the action as succeeded or reconciled.
- It does not repeat the action.

**B. Reconciliation confirms failure**

- System records the failure.
- It reassesses whether the action can safely be attempted again as part of a valid continuation.

**C. Reconciliation cannot establish the result**

- System leaves the action uncertain.
- The ExecutionAttempt remains unresolved.
- Human intervention is requested.
- No blind retry occurs.

### Postconditions

- The system has reconciled what it can establish.
- Unresolved outcomes remain explicitly uncertain.
- Further execution is stopped until the situation is safe.

---

## UC-019: Recover from partial execution

**Primary actor:** System

**Goal:** Safely handle a plan where some actions succeeded and others did not.

### Preconditions

- An ExecutionAttempt contains multiple actions.
- At least one action has succeeded.
- At least one action remains pending, failed or uncertain.

### Main flow

1. System stops further execution.
2. System retrieves the official FPL team state.
3. System identifies confirmed successful actions.
4. System identifies remaining actions.
5. System updates the current team representation.
6. System recalculates relevant budget and free-transfer balance.
7. System validates remaining actions against actual team state.
8. System reassesses whether the remaining strategy is still appropriate.
9. System determines whether safe continuation is possible.
10. If safe, system continues with valid remaining actions.
11. If unsafe or no longer appropriate, system stops and generates a replacement plan.
12. System records all actions and recovery decisions.

### Alternative flows

**A. Remaining actions are still valid**

- System may continue execution.
- Previously completed actions must not be repeated.

**B. Remaining actions are no longer valid**

- System stops.
- System generates a replacement plan or requests user intervention.

**C. An action remains uncertain**

- System follows UC-018.
- It does not proceed past an unresolved action when doing so could create an unsafe or invalid state.

### Postconditions

- Actual team state is reconciled.
- Completed actions are preserved.
- Remaining actions are either safely completed or stopped.

---

## UC-020: Request human intervention

**Primary actor:** System / Application Administrator

**Goal:** Escalate an execution or reconciliation problem that cannot be safely resolved automatically.

### Preconditions

- An execution action has an unresolved outcome, or
- The system cannot establish a safe valid continuation.

### Main flow

1. System identifies the unresolved issue.
2. System records the affected plan, attempt and action.
3. System records the available reconciliation evidence.
4. System marks the affected execution as requiring intervention.
5. System notifies the user or administrator.
6. Human reviews the actual FPL state and execution history.
7. Human determines the appropriate next action.
8. System records the resolution and its authorisation.

### Postconditions

- The unresolved issue is visible.
- The system does not silently resume unsafe execution.
- Human resolution is auditable.

---

# 11. Historical and reporting workflows

## UC-021: Create a gameweek TeamSnapshot

**Primary actor:** System

**Goal:** Preserve an immutable record of the team's state at a relevant point in time.

### Preconditions

- A team state has been successfully retrieved.
- A snapshot event is due or required.

### Main flow

1. System retrieves the relevant team state.
2. System identifies the applicable gameweek.
3. System captures squad membership.
4. System captures lineup and formation.
5. System captures captain and vice-captain.
6. System captures relevant budget, transfer and chip information.
7. System records the snapshot timestamp and source.
8. System creates an immutable TeamSnapshot.

### Alternative flows

**A. Synchronisation is incomplete**

- System does not represent missing data as confirmed.
- Snapshot validity requirements determine whether creation is permitted.

**B. Snapshot already exists for the same event**

- System follows an explicit duplicate-handling policy.
- It must not silently overwrite the existing snapshot.

### Postconditions

- Historical team state is preserved.
- The snapshot can be used for later comparison and analysis.

---

## UC-022: Review historical team performance

**Primary actor:** Application User

**Goal:** Review historical team decisions and outcomes.

### Preconditions

- Historical records are available.

### Main flow

1. User requests historical information.
2. System retrieves relevant TeamSnapshots.
3. System retrieves historical transfers and costs.
4. System retrieves historical lineups and captaincy.
5. System retrieves actual gameweek points.
6. System retrieves corresponding predictions where available.
7. System retrieves relevant plan and execution history.
8. System presents the information with its historical context.

### Alternative flows

**A. Historical information is incomplete**

- System identifies missing records.
- It does not fabricate historical values.

### Postconditions

- User can inspect historical decisions and results.
- Historical records remain unchanged.

---

# 12. Scheduling workflows

## UC-023: Run scheduled planning

**Primary actor:** Planning Scheduler

**Goal:** Keep the user's proposed plan up to date before the gameweek deadline.

### Preconditions

- User has a connected FPL account.
- The gameweek is relevant to the planning schedule.

### Main flow

1. Scheduler identifies whether the single connected account requires planning.
2. System retrieves current team state.
3. System retrieves relevant current data.
4. System determines whether a new PredictionRun is required.
5. System generates predictions when required.
6. System evaluates existing plans.
7. System generates or refreshes plans where appropriate.
8. System preserves valid plans and their approval history.
9. System notifies users when relevant plan changes require attention.

### Alternative flows

**A. The owner's account is disconnected**

- Planning requiring authenticated team state is deferred.

**B. No relevant changes**

- Existing plan may remain unchanged.

**C. Data retrieval or prediction fails**

- System records the failure.
- It does not publish an invalid plan.

### Postconditions

- Planning state is updated where possible.
- Existing valid plans are not replaced unnecessarily.

---

## UC-024: Run final pre-deadline validation

**Primary actor:** Execution Scheduler

**Goal:** Ensure that a plan is still safe and valid immediately before execution.

### Preconditions

- A gameweek deadline is approaching.
- A pending or approved plan exists.

### Main flow

1. Scheduler identifies the relevant plan.
2. System retrieves current official team state.
3. System retrieves relevant latest data.
4. System verifies plan validity.
5. System verifies approval or automatic-execution eligibility.
6. System verifies chip approval where applicable.
7. System verifies authentication.
8. System validates remaining actions.
9. System determines whether execution may proceed.
10. System initiates the appropriate execution workflow or stops.

### Alternative flows

**A. Plan is invalid**

- System does not execute it.
- System initiates reassessment where time permits.

**B. Critical information is uncertain**

- System stops unsafe automatic execution.

**C. Deadline has passed**

- System does not submit late actions.

### Postconditions

- Only eligible and valid actions proceed to execution.

---

# 13. Use-case priorities

The following implementation order is recommended. It is a dependency-oriented order, not a requirement to build the entire application at once.

| Priority | Use cases | Reason |
|---|---|---|
| 1 | UC-001, UC-002 | Establish account identity and authentication |
| 2 | UC-003, UC-004 | Establish authoritative current team state |
| 3 | UC-005, UC-006 | Establish data and prediction capabilities |
| 4 | UC-007, UC-008 | Produce a valid optimised plan |
| 5 | UC-009 to UC-012 | Support user review and approval |
| 6 | UC-013, UC-014 | Handle changes to existing plans |
| 7 | UC-015 to UC-017 | Execute approved and eligible actions |
| 8 | UC-018 to UC-020 | Handle failures and recovery safely |
| 9 | UC-021, UC-022 | Preserve and inspect historical information |
| 10 | UC-023, UC-024 | Automate recurring and deadline-driven workflows |

Execution and recovery must be tested before enabling autonomous execution in a live FPL account.

---

# 14. Implementation instructions

## Test-first development

Every use case must be translated into tests before its implementation begins.

For each use case:

1. Identify the expected behaviour.
2. Identify preconditions and postconditions.
3. Identify the main flow.
4. Identify alternative and failure flows.
5. Write tests for the expected outcomes.
6. Run the tests and verify they fail for the expected reason.
7. Implement the minimum code needed.
8. Run the tests again.
9. Refactor without breaking existing tests.
10. Add relevant edge-case tests.

Never weaken or delete valid tests to make an implementation pass.

## Implementation boundaries

- API endpoints must not orchestrate entire business workflows.
- Application use cases coordinate operations.
- Domain rules and invariants belong in the domain layer or appropriate domain policies.
- Infrastructure adapters handle external systems and data translation.
- Use domain concepts to derive meaningful operation names.
- Do not create a class or service for every use case.
- Do not introduce unnecessary abstractions.
- Keep planning and execution separate.
- Do not allow an agent to invent behaviour where a use case or business rule is unresolved.

## Incremental implementation

Do not ask the coding agent to implement all use cases at once.

Implement one coherent workflow at a time, following its dependencies.

The agent must identify which use cases and business rules are relevant to the current task before changing code.

**The system is successful only when it can safely manage actual FPL team state, not merely generate a theoretically optimal squad.**
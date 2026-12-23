# DOMAIN.md

# Domain Model — Autonomous FPL Management System

## 1. Purpose

This document defines the domain model for an autonomous Fantasy Premier League (FPL) Classic team-management system.

It establishes:

- The core domain entities and value objects.
- The relationships between domain objects.
- Aggregate roots and consistency boundaries.
- Ownership and identity.
- Important domain invariants.
- The distinction between actual team state, proposed plans, predictions and execution records.

This document is the domain reference for developers and AI coding agents working on the system.

**Important:** Do not introduce new domain concepts, relationships or business rules without first checking this document and clarifying any ambiguity.

---

## 2. Domain scope

The system manages the owner's FPL Classic team using an existing XGBoost player-points prediction model.

Its responsibilities include:

1. Maintaining a synchronised representation of the owner's actual FPL team.
2. Maintaining historical team and player information.
3. Predicting player points for the next gameweek.
4. Optimising squad composition and team selection.
5. Generating transfer and chip recommendations.
6. Obtaining user approval for proposed changes.
7. Executing approved changes through the FPL platform.
8. Reconciling execution results against the official FPL team state.

The system is single-user. The deployment serves one application owner who has exactly one connected FPL account.

The system manages FPL Classic only. It does not manage FPL Draft.

---

# 3. Domain model

## 3.1 User management

### User

Represents the single application owner who uses the application.

Responsibilities and characteristics:

- Has a persistent identity.
- Owns exactly one FPLAccount.
- Owns their management preferences.
- Can configure automatic execution settings.
- Can configure transfer and chip-management preferences.

### FPLAccount

Represents the application owner's connected Fantasy Premier League account.

Responsibilities and characteristics:

- Has its own identity.
- Belongs to the single application owner.
- Identifies one FPLTeam.
- Contains or references the information required to authenticate with the FPL platform.
- Can become disconnected or require reauthentication.
- Reconnection must preserve the original FPL account identity.

The application owner cannot replace their connected FPL account with a different FPL account.

### Relationship

`User (owner) → FPLAccount → FPLTeam`

User (the single owner), FPLAccount and FPLTeam have separate identities.

---

## 3.2 Player domain

### Player

Represents the persistent identity of a footballer.

A player can appear in multiple FPL seasons.

Player identity must remain consistent across seasons.

### PlayerSeason

Represents a player's FPL-specific information for a particular season.

Examples include:

- FPL position.
- Club.
- Price.
- Availability information.
- Season-specific performance information.

A PlayerSeason belongs to one Player and one Season.

A player's season-specific information must not overwrite information belonging to previous seasons.

### PlayerGameweekStats

Represents a player's statistical record for one gameweek in a particular season.

Characteristics:

- Has an independent identity.
- Belongs to one PlayerSeason.
- Represents one player and one gameweek.
- Preserves historical gameweek statistics.
- Does not replace historical records with cumulative totals.

Examples include minutes played, goals, assists, expected goals and expected assists.

### Relationships

`Player → PlayerSeason → PlayerGameweekStats`

A Player can have multiple PlayerSeason records.

A PlayerSeason can have multiple PlayerGameweekStats records.

Player, PlayerSeason and PlayerGameweekStats are independently identifiable domain entities.

---

## 3.3 Fixture and gameweek domain

### Gameweek

Represents a gameweek within a particular FPL season.

Its identity is scoped to its season.

### Fixture

Represents an individual football fixture.

Characteristics:

- Has an independent identity.
- Identifies the participating teams.
- Belongs to a Gameweek.
- Can contain fixture information such as kickoff time, result and fixture difficulty.

Fixture and Gameweek are independent domain entities.

A fixture references its Gameweek rather than being owned as an internal object by the Gameweek aggregate.

### Season

Represents an FPL season and provides the context for gameweeks, player seasons and applicable rules.

### SeasonRules

Represents the official rules applicable to a particular FPL season.

Characteristics:

- Associated with a season.
- Versioned.
- Immutable once published.
- Preserves the rules applicable to historical seasons and decisions.

The ruleset is a domain configuration/value object rather than an independently managed business aggregate.

The system must not assume that rules from one season automatically apply to another.

---

## 3.4 Actual team domain

### FPLTeam

Represents the user's actual FPL Classic team.

It has a persistent identity and acts as the aggregate root for the current team state.

The official FPL platform is the source of truth for actual team state. The application maintains its own synchronised representation.

FPLTeam owns and manages:

- Current Squad.
- Current Lineup.
- Current Budget.
- Current FreeTransferBalance.
- Current captain and vice-captain selections.
- Current chip state and relevant team-management state.

Changes to the actual team must be made through the FPLTeam aggregate root.

### Squad

Represents the current collection of 15 players in an FPL team.

It is a value object within the FPLTeam aggregate.

Its composition changes when transfers are made.

It must satisfy the applicable SeasonRules.

### Lineup

Represents the team's current gameweek selection.

It includes:

- Starting XI.
- Formation.
- Bench order.
- Captain.
- Vice-captain.

It is part of the FPLTeam aggregate.

### Budget

Represents the team's current financial position.

It is part of the FPLTeam aggregate.

It must remain consistent with the squad and applicable transfer rules.

### FreeTransferBalance

Represents the team's available free transfers.

It is part of the FPLTeam aggregate.

Its calculation must follow the applicable SeasonRules.

### TeamSnapshot

Represents an immutable historical record of an FPLTeam's state at a particular point in time.

Examples include:

- Gameweek deadline snapshots.
- Squad composition.
- Lineup and formation.
- Captain and vice-captain.
- Budget.
- Free-transfer balance.
- Relevant chip state.

Characteristics:

- Has its own identity.
- References the FPLTeam it belongs to.
- Preserves historical state.
- Must not be silently overwritten.
- Can be independently retrieved and stored.

TeamSnapshot is separate from the current FPLTeam aggregate.

---

## 3.5 Prediction domain

### PredictionRun

Represents one coherent batch of player-point predictions.

It is an independent aggregate root.

Characteristics:

- Has its own identity.
- Uses a particular model version.
- Has a defined data cutoff.
- Targets a specific next gameweek.
- Contains predictions for eligible players.
- Can be reused across planning runs.
- Becomes immutable once completed.

The system should not generate duplicate prediction runs when an existing run is still valid.

### PlayerPrediction

Represents the predicted points for one player in one PredictionRun.

It contains or references:

- PlayerSeason.
- Target Gameweek.
- Predicted points.
- PredictionRun.
- Model version through its PredictionRun.

A PlayerPrediction belongs to one PredictionRun.

### ModelVersion

Identifies the version of the prediction model used to generate predictions.

The existing XGBoost model is the initial prediction model.

The model version must be identifiable so that historical predictions can be reproduced or evaluated.

### Prediction boundaries

The XGBoost model predicts player points for the next gameweek only.

Historical three-gameweek and five-gameweek statistics are historical feature windows, not future prediction horizons.

The prediction model and squad optimiser are separate domain responsibilities.

The optimiser uses predictions alongside other information, including:

- Upcoming fixtures.
- Fixture difficulty.
- Player availability.
- Historical performance.
- Transfer costs.
- Squad value.

These additional indicators must not be represented as additional XGBoost predictions unless a separate prediction model is explicitly introduced.

---

## 3.6 Team planning domain

### TeamManagementPlan

Represents a proposed set of changes and selections for an FPLTeam.

It is an independent aggregate root with its own identity and lifecycle.

A plan belongs to one FPLTeam.

It contains or references:

- Proposed Squad.
- Proposed Lineup.
- Proposed Transfers.
- Proposed chip decision.
- PredictionRun used.
- Applicable SeasonRules version.
- User preferences used.
- Actual team state used as the planning baseline.
- Relevant planning timestamps and data cutoff.

The proposed Squad and Lineup belong to the plan, not the actual FPLTeam.

Generating or modifying a plan must not directly mutate the actual FPLTeam.

### Proposed Squad

Represents the squad the optimiser recommends.

It must satisfy applicable squad rules and budget constraints.

It is distinct from the actual Squad.

### Proposed Lineup

Represents the recommended starting XI, formation, bench order, captain and vice-captain.

It is distinct from the actual Lineup.

### Transfer

Represents a proposed transfer within a TeamManagementPlan.

It is a value object, not an independently managed aggregate.

It identifies the outgoing and incoming players and the relevant transfer cost.

The actual execution outcome of a transfer must not be stored as part of the proposed Transfer itself.

### Chip decision

Represents a proposed chip activation, including the chip type.

It is part of the TeamManagementPlan.

The four chips considered by the system are:

- Wildcard.
- Free Hit.
- Triple Captain.
- Bench Boost.

Chip activation requires explicit user approval.

### Plan lifecycle

A TeamManagementPlan has its own lifecycle.

Relevant states include:

- Draft.
- Pending approval.
- Approved.
- Rejected.
- Invalidated.
- Executing.
- Completed.
- Failed.

The lifecycle must prevent invalid state transitions.

### Approval history

The plan preserves its approval and decision history.

This includes relevant events such as:

- Submitted for approval.
- Approved.
- Rejected.
- Manually modified.
- Resubmitted.
- Invalidated.

The current plan status must not erase the historical record of previous decisions.

### Plan input provenance

A plan must preserve enough information to explain why it was generated.

This includes references or immutable snapshots of:

- PredictionRun and model version.
- User preference version.
- SeasonRules version.
- Actual team snapshot or planning baseline.
- Data cutoff.
- Planning timestamp.

A plan must not silently change its original inputs after generation.

---

## 3.7 Execution domain

### ExecutionAttempt

Represents one attempt to execute a TeamManagementPlan against the official FPL platform.

It is a separate domain entity with its own identity and lifecycle.

An ExecutionAttempt:

- Belongs to one TeamManagementPlan.
- Records the execution attempt.
- Tracks individual execution actions.
- Records successful, failed, pending and uncertain outcomes.
- Preserves execution and reconciliation information.

A plan can have multiple ExecutionAttempt records.

### ExecutionAction

Represents an individual operation performed during an ExecutionAttempt.

Examples include:

- Executing a transfer.
- Updating the starting XI.
- Updating the bench order.
- Updating captain and vice-captain.
- Activating an approved chip.

Each action has its own status and outcome.

This is important because a multi-action execution can partially succeed.

For example, three transfers may be proposed:

1. First transfer succeeds.
2. Second transfer times out.
3. Third transfer is not attempted.

The execution record must preserve these different outcomes.

### Execution boundaries

Planning and execution are separate responsibilities.

A TeamManagementPlan describes what should happen.

An ExecutionAttempt records what the system tried to do.

The actual FPLTeam state must be synchronised and reconciled against the official FPL platform.

An uncertain execution outcome must never be treated as a confirmed failure or success without reconciliation.

---

## 3.8 User preferences

Management preferences belong to the User.

They may include:

- Conservative or aggressive transfer management.
- Preference for immediate or long-term value.
- Fixture preference.
- Avoiding rotation risk.
- Avoiding players with uncertain availability.
- Automatic execution settings.
- Whether points hits are permitted.
- Maximum permitted points-hit allowance.

Preferences must be versioned or timestamped so that a plan can identify the preferences used when it was generated.

A TeamManagementPlan must preserve the relevant preference snapshot.

Preferences cannot override official FPL rules.

---

# 4. Aggregate roots and consistency boundaries

An aggregate is a group of domain objects that must maintain their invariants together.

An aggregate root is the entry point through which other parts of the application interact with that group.

The following aggregate boundaries are established.

| Aggregate root | Objects managed within the boundary |
|---|---|
| FPLTeam | Squad, Lineup, Budget, FreeTransferBalance and current team selections |
| TeamManagementPlan | Proposed Squad, Proposed Lineup, Transfers, chip decision and approval lifecycle |
| PredictionRun | PlayerPredictions belonging to that run |
| User | User preferences |
| FPLAccount | Account identity and authentication-related state |

The following are independently identifiable entities or records, but their final persistence and repository arrangements should be determined by their access patterns and invariants:

- Player.
- PlayerSeason.
- PlayerGameweekStats.
- Gameweek.
- Fixture.
- TeamSnapshot.
- ExecutionAttempt.
- ExecutionAction.
- Season.

An entity having an identity does not automatically mean it must be an aggregate root.

Likewise, an aggregate does not mean every object within it requires a separate database table.

## 4.1 Aggregate access rules

1. Changes to actual team state must go through FPLTeam.
2. Changes to a proposed plan must go through TeamManagementPlan.
3. A completed PredictionRun and its predictions are immutable.
4. Historical TeamSnapshots are immutable.
5. Execution outcomes must be recorded separately from proposed transfers.
6. An ExecutionAttempt must preserve individual action outcomes.
7. Independent aggregates must communicate through references or application-level coordination rather than directly modifying each other's internal state.

---

# 5. Core domain invariants

The following invariants must always hold.

## 5.1 Owner and account

- The User (single application owner) has exactly one FPLAccount.
- Each FPLAccount identifies one FPLTeam.
- Reauthentication must preserve the connected FPL account identity.
- A different FPL account cannot silently replace the existing account.

## 5.2 Actual team

- An FPLTeam must have a valid current Squad.
- Squad composition must satisfy the applicable SeasonRules.
- Budget must be consistent with the actual squad and official team state.
- FreeTransferBalance must follow the applicable season rules.
- Lineup must satisfy formation and selection constraints.
- Captain and vice-captain selections must be valid members of the relevant squad.
- Actual team state must reflect synchronised information from the official FPL platform.

## 5.3 Predictions

- Every PlayerPrediction belongs to one PredictionRun.
- Every prediction identifies its player and target Gameweek.
- Every PredictionRun identifies its model version and data cutoff.
- Predictions must only use information available at the prediction cutoff.
- Historical predictions and actual points must remain distinguishable.
- Completed PredictionRuns must not be silently modified.

## 5.4 Plans

- A plan belongs to one FPLTeam.
- A plan must preserve its proposed state separately from the actual team state.
- A plan must identify the inputs used to generate it.
- A plan must satisfy applicable squad, budget, formation and transfer constraints.
- A plan cannot be executed while invalidated or rejected.
- Manual modifications must be validated before resubmission or execution.
- Changes to actual team state or relevant user preferences invalidate unexecuted plans.
- A plan must not be executed against a stale team state.

## 5.5 Execution

- Execution must operate against the official FPL platform.
- Execution must be preceded by synchronisation and validation of the actual team state.
- Chip activation always requires explicit user approval.
- Individual execution actions must preserve their outcomes.
- Uncertain execution outcomes require reconciliation.
- The system must never blindly retry an uncertain transfer.
- Multiple attempts must not result in duplicate execution of already-completed actions.

## 5.6 Historical records

- Historical TeamSnapshots must be immutable.
- Historical player statistics must be preserved.
- Historical predictions must retain their model and data provenance.
- Historical plans and approval decisions must remain auditable.
- Execution outcomes must not be silently overwritten.

---

# 6. Important domain distinctions

These distinctions must be maintained throughout the implementation.

| Concept | Meaning |
|---|---|
| FPLTeam | The user's actual FPL team identity and current state |
| Squad | The actual collection of players |
| TeamSnapshot | An immutable historical representation of team state |
| TeamManagementPlan | A proposed set of team changes and selections |
| Proposed Squad | The squad recommended by a plan |
| PredictionRun | A coherent batch of player predictions |
| PlayerPrediction | A player's predicted points within a prediction run |
| Transfer | A proposed transfer within a plan |
| ExecutionAttempt | An attempt to carry out a plan |
| ExecutionAction | An individual operation within an execution attempt |
| SeasonRules | The versioned rules applicable to an FPL season |

**Critical distinction:** A proposed transfer is not an executed transfer. A plan is not the actual team. An approved plan is not proof that execution succeeded.

---

# 7. Domain modelling principles

AI coding agents and developers must follow these principles.

1. Do not create a class for every noun in the domain vocabulary.
2. Use entities when identity and lifecycle matter.
3. Use value objects when the concept is defined by its attributes and has no independent identity.
4. Protect aggregate invariants through aggregate roots.
5. Do not introduce aggregate boundaries merely to mirror database tables.
6. Do not put every business operation inside FPLTeam or TeamManagementPlan.
7. Keep prediction, optimisation, planning and execution responsibilities separate.
8. Prefer domain operations that express business intent.
9. Avoid introducing abstractions without a clear domain or architectural reason.
10. Preserve historical information and decision provenance.
11. Never invent missing business rules or assume that historical FPL rules remain applicable.
12. When a requirement conflicts with this document or is ambiguous, raise the issue for clarification before implementation.

---

# 8. Scope of this document

This document defines the domain model. It does not attempt to specify every operational workflow.

The following documents should elaborate on the domain:

- `BUSINESS_RULES.md` — detailed FPL rules, optimisation constraints, transfer rules, chip rules and execution conditions.
- `USE_CASES.md` — application workflows such as synchronising a team, generating a plan, approving a plan and executing transfers.
- `ARCHITECTURE.md` — application layers, dependencies, infrastructure and system boundaries.
- `CONTRACTS.md` — interfaces between application components and external systems.
- `TESTING.md` — test strategy and test-first development requirements.
- `AGENTS.md` — instructions governing AI coding-agent behaviour.

These documents must remain consistent with this domain model.

---

**Status:** Domain model consolidated from collaborative domain discovery. Further changes should be made through explicit domain decisions rather than assumptions by the implementation agent.
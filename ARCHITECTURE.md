# ARCHITECTURE.md

# Architecture — Autonomous FPL Management System

## 1. Purpose

This document defines the software architecture of the autonomous FPL Classic team-management system.

It describes:

- Architectural style.
- Application boundaries.
- Module responsibilities.
- Dependency direction.
- Application workflows.
- Domain and infrastructure separation.
- Persistence and external integrations.
- Background processing.
- Error handling.
- Configuration and security.
- Testing boundaries.
- Architectural constraints.

This document guides implementation but does not prescribe every class, method or file.

The coding agent must derive implementation details from the domain model, business rules, use cases and tests.

---

# 2. Architectural style

## 2.1 Modular monolith

The initial application must be built as a modular monolith.

The system will have one deployable application with clearly separated internal modules.

Each module owns a particular area of responsibility and exposes well-defined interfaces to other modules.

The initial architecture must not use microservices.

### Reasons

1. The system is being developed as a single product.
2. Its workflows involve closely related domain concepts.
3. Transactional consistency matters, particularly for team state and execution.
4. Operating multiple independent services would introduce unnecessary deployment and communication complexity.
5. Modular boundaries allow future extraction if a genuine scaling or organisational need emerges.

Modules must remain sufficiently independent that they can be tested and changed without unnecessarily affecting unrelated modules.

## 2.2 Architectural principles

The architecture must follow these principles:

- Separation of concerns.
- High cohesion within modules.
- Low coupling between modules.
- Dependency inversion.
- Explicit domain boundaries.
- Composition over unnecessary inheritance.
- Testability.
- Fail-safe execution.
- Traceability of important decisions.
- Incremental development.

The system should favour straightforward, understandable solutions over unnecessary abstractions and architectural patterns.

---

# 3. High-level architecture

The system has four principal layers.

<escape>
┌─────────────────────────────────────────────────────────────┐
│                    ENTRYPOINTS                              │
│                                                             │
│       FastAPI API     Scheduled Jobs     CLI (if needed)     │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                  APPLICATION LAYER                           │
│                                                             │
│  Use cases / Application Services / Workflow Orchestration  │
│                                                             │
│  Synchronise Team | Generate Predictions | Optimise Squad   │
│  Generate Plan    | Approve Plan         | Execute Plan     │
│  Reconcile State  | Refresh Plan         | Historical Data  │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                     DOMAIN LAYER                             │
│                                                             │
│ Entities | Value Objects | Aggregates | Domain Services     │
│ Domain Rules | Invariants | Domain Exceptions               │
└────────────────────────────┬────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────┐
│                  INFRASTRUCTURE LAYER                        │
│                                                             │
│ PostgreSQL | Redis | FPL API | XGBoost | External Services   │
│ Repository Implementations | Model Adapter | Job Queue       │
└─────────────────────────────────────────────────────────────┘
</escape>

The diagram represents logical responsibilities, not necessarily separate deployments or processes.

Infrastructure implements the interfaces required by the application and domain layers. Dependencies must point inward towards the application's own abstractions, not outward towards infrastructure implementations.

---

# 4. Dependency direction

## 4.1 Dependency rule

The fundamental dependency rule is:

**Outer layers may depend on inner layers. Inner layers must not depend on outer layers.**

For example:

- FastAPI endpoints may invoke application use cases.
- Application use cases may use domain objects and repository interfaces.
- Infrastructure repositories may implement repository interfaces defined by inner layers.
- Domain entities must not import SQLAlchemy models.
- Domain rules must not import FastAPI.
- Domain services must not call the FPL API directly.
- Prediction domain concepts must not depend on XGBoost-specific classes.

## 4.2 Dependency inversion example

The application layer needs to retrieve a user's current FPL team.

It should depend on an abstraction describing the required operation.

The infrastructure layer provides the implementation that communicates with the official FPL platform.

The application layer must not depend directly on a particular HTTP client or FPL API implementation.

Similarly, application use cases should depend on repository interfaces rather than directly constructing SQLAlchemy sessions or issuing database queries.

## 4.3 Avoid unnecessary abstractions

Not every dependency requires an interface.

Introduce an abstraction when it provides meaningful benefits, such as:

- Isolating an external dependency.
- Supporting multiple implementations.
- Enforcing a meaningful module boundary.
- Improving testability.
- Protecting the domain from infrastructure details.

Do not create interfaces, factories, base classes or wrappers merely because a design pattern exists.

---

# 5. Module boundaries

The application should be organised around business capabilities rather than technical categories alone.

The following modules are proposed logical boundaries. They do not necessarily need to be implemented as separate Python packages immediately.

## 5.1 Identity and account

**Responsibility:** The single application owner and their FPL account association.

Owns or coordinates:

- Application owner identity.
- FPL account identity.
- Authentication state.
- Account reconnection.
- Management preferences.

Must enforce:

- One FPL account for the single application owner.
- Account identity preservation during reconnection.
- Single-operator access control.

It must not implement team optimisation or execution logic.

## 5.2 Players and football data

**Responsibility:** Represent players and relevant football/FPL data.

Owns or coordinates:

- Player.
- PlayerSeason.
- PlayerGameweekStats.
- Fixture.
- Gameweek.
- Season.
- SeasonRules.

Responsible for providing validated information to prediction and optimisation workflows.

It must not own prediction algorithms or team-management decisions.

## 5.3 Team management

**Responsibility:** Represent and manage the user's actual FPL team.

Owns:

- FPLTeam.
- Squad.
- Lineup.
- Budget.
- FreeTransferBalance.
- Current captain and vice-captain state.
- Current chip state.

Coordinates:

- Team synchronisation.
- Actual team-state updates.
- TeamSnapshot creation.
- Historical team-state access.

The FPLTeam aggregate protects the invariants of the actual team state.

It must not be modified merely because an optimisation proposal has been generated.

## 5.4 Predictions

**Responsibility:** Generate and manage player-point predictions.

Owns or coordinates:

- PredictionRun.
- PlayerPrediction.
- ModelVersion.
- Prediction provenance.

Responsible for:

- Preparing model inputs.
- Invoking the prediction model through an appropriate boundary.
- Validating prediction output.
- Creating completed PredictionRuns.
- Making predictions available to optimisation.

The prediction module must not decide which players should be transferred into a user's squad.

## 5.5 Optimisation

**Responsibility:** Determine the best feasible team-management strategy.

Responsible for:

- Player valuation.
- Future-value heuristics.
- Candidate squad generation.
- Transfer combination evaluation.
- Points-hit calculations.
- Formation selection.
- Starting XI selection.
- Bench ordering.
- Captain and vice-captain selection.
- Chip strategy evaluation.
- Applying user preferences.
- Comparing candidate strategies.

The optimiser must use the defined expected-points objective and applicable business rules.

It must not directly modify actual FPLTeam state or submit actions to the official FPL platform.

## 5.6 Planning

**Responsibility:** Turn optimisation results into proposed, reviewable and approvable plans.

Owns:

- TeamManagementPlan.
- Proposed squad and lineup.
- Proposed transfers.
- Chip decisions.
- Plan versions.
- Approval and rejection history.

Responsible for:

- Creating plans.
- Validating plans.
- Managing plan lifecycle.
- Recording manual modifications.
- Reassessing plans.
- Invalidating plans when necessary.
- Determining whether previous approval remains valid.

Planning must remain separate from execution.

## 5.7 Execution

**Responsibility:** Apply eligible plan actions to the official FPL platform and reconcile outcomes.

Owns:

- ExecutionAttempt.
- ExecutionAction.

Responsible for:

- Pre-execution validation.
- Execution eligibility.
- Action ordering.
- External operation submission.
- Action-level status tracking.
- Timeout handling.
- Reconciliation.
- Partial-execution recovery.
- Human-intervention escalation.

Execution must never assume that an external request succeeded merely because it was submitted.

It must not blindly retry uncertain actions.

## 5.8 Historical records and reporting

**Responsibility:** Preserve and retrieve historical information.

Responsible for access to:

- TeamSnapshots.
- Historical player-gameweek statistics.
- Historical PredictionRuns.
- Historical plans.
- Approval history.
- Execution attempts and outcomes.
- Actual versus predicted points.

Historical records must be preserved and must not be silently overwritten.

This module may provide read-oriented reporting operations without owning the business decisions that created the records.

---

# 6. Application layer

## 6.1 Responsibility

The application layer coordinates the execution of use cases.

It connects domain behaviour with external capabilities through interfaces.

It is responsible for:

- Retrieving required data.
- Loading relevant aggregates.
- Calling domain operations.
- Coordinating multiple domain objects.
- Persisting changes.
- Managing transaction boundaries.
- Publishing or scheduling follow-up work.
- Returning application-level results.

Application services are workflow coordinators, not containers for all business logic.

## 6.2 Use-case-oriented operations

Examples of application operations include:

| Operation | Responsibility |
|---|---|
| ConnectFPLAccount | Establish account association |
| SynchroniseTeam | Retrieve and reconcile actual team state |
| RetrievePlayerData | Obtain validated player and fixture information |
| GeneratePredictions | Produce a PredictionRun |
| OptimiseSquad | Evaluate candidate team strategies |
| GenerateTeamManagementPlan | Create a proposed plan |
| ApprovePlan | Record approval for a plan version |
| RejectPlan | Record rejection |
| ModifyPlan | Create a validated modified plan |
| RefreshPlan | Reassess an existing plan |
| ExecutePlan | Coordinate execution of eligible actions |
| ReconcileExecution | Compare intended actions with official team state |
| CreateTeamSnapshot | Preserve historical team state |

These are examples of operation names, not mandatory class names or a requirement to create one class per operation.

A use case may be implemented as a function, a class or another suitable structure.

## 6.3 Application workflow example

Consider `GenerateTeamManagementPlan`.

The application operation may:

1. Retrieve the current FPLTeam.
2. Retrieve applicable SeasonRules.
3. Retrieve user preferences.
4. Retrieve a valid PredictionRun.
5. Retrieve relevant player and fixture information.
6. Invoke the optimisation capability.
7. Construct a proposed plan.
8. Validate the plan.
9. Persist the plan.
10. Return the plan for review.

The application layer coordinates these operations.

It should not duplicate squad constraints, transfer rules or optimisation mathematics that belong in the domain or optimisation policies.

## 6.4 API endpoints

FastAPI endpoints are entrypoints into application use cases.

They should:

- Validate request structure.
- Authenticate and authorise the caller.
- Convert requests into application inputs.
- Invoke the relevant use case.
- Translate results into API responses.
- Handle transport-level errors.

They must not coordinate complex business workflows directly.

An endpoint should not independently synchronise a team, calculate transfers, optimise a squad, persist a plan and execute transfers.

That orchestration belongs in the application layer.

---

# 7. Domain layer

## 7.1 Responsibility

The domain layer contains the business concepts and rules that define the system.

It includes:

- Entities.
- Value objects.
- Aggregate roots.
- Domain services and policies.
- Domain exceptions.
- Business invariants.

The domain layer must remain independent of external infrastructure.

## 7.2 Domain logic

Examples of domain responsibilities include:

- Validating squad composition.
- Validating formation.
- Calculating transfer costs.
- Validating points-hit allowance.
- Checking chip availability.
- Determining whether a plan is valid.
- Determining whether an approved plan remains valid.
- Calculating available free transfers according to applicable rules.
- Evaluating whether an execution action is eligible.

Not all of these operations need to become methods on entities.

Use domain services or policies where a rule involves multiple objects or does not naturally belong to one aggregate.

## 7.3 Aggregate boundaries

The architecture must respect the aggregate boundaries defined in `DOMAIN.md`.

In particular:

- FPLTeam protects actual team-state invariants.
- TeamManagementPlan protects proposed plan and approval invariants.
- PredictionRun protects the consistency and immutability of a prediction run.
- User protects owner preferences and relevant owner-level invariants.
- FPLAccount maintains its independent account identity and association constraints.

An application workflow may coordinate multiple aggregates, but it must not bypass their invariants.

## 7.4 Domain exceptions

Domain exceptions should describe meaningful business failures.

Examples:

- InvalidSquad.
- InvalidFormation.
- InsufficientBudget.
- TransferLimitExceeded.
- ChipUnavailable.
- PlanAlreadyInvalidated.
- ApprovalNotApplicable.
- ExecutionNotEligible.

These are illustrative names, not a mandatory exception catalogue.

The domain must not raise FastAPI HTTP exceptions or database-specific exceptions.

Infrastructure and application boundaries translate failures into appropriate responses.

---

# 8. Infrastructure layer

## 8.1 Responsibility

Infrastructure implements the technical mechanisms required by the application.

It includes:

- PostgreSQL persistence.
- SQLAlchemy mappings.
- Repository implementations.
- Database transactions.
- Redis.
- Background-job infrastructure.
- FPL API clients.
- XGBoost model loading and inference.
- External notification integrations.
- Logging and monitoring integrations.

Infrastructure must not become the primary location for business rules.

## 8.2 FPL API adapter

The FPL API adapter is responsible for communicating with the official FPL platform.

It should:

- Manage HTTP communication.
- Handle authentication.
- Handle request and response formats.
- Apply timeouts.
- Handle external API errors.
- Parse external responses.
- Validate and translate external data.
- Expose application-compatible operations.

The adapter must not make transfer recommendations or decide whether a chip should be activated.

## 8.3 Prediction model adapter

The model adapter is responsible for the technical interaction with the trained XGBoost model.

It should:

- Load the configured model.
- Validate the model artifact.
- Verify expected feature ordering.
- Prepare model-compatible inputs.
- Perform inference.
- Return prediction results.
- Expose model version information.
- Handle model-loading and inference errors.

Model-specific implementation details must not leak into the domain.

The model artifact must be configurable rather than tied to a hardcoded machine-specific path.

## 8.4 Persistence adapter

The persistence adapter implements the repository interfaces used by application workflows.

It should:

- Map domain data to database records.
- Retrieve and persist aggregates.
- Respect transaction boundaries.
- Handle database constraints.
- Support historical records.
- Preserve immutable records where required.

SQLAlchemy models and database schemas are infrastructure concerns.

They must not become substitutes for domain entities.

---

# 9. Persistence and transactions

## 9.1 PostgreSQL

PostgreSQL is the primary persistent data store.

It stores:

- Users and FPL account associations.
- Preferences and preference versions.
- Players and season-specific player information.
- Fixtures and gameweeks.
- Historical player statistics.
- FPL team state.
- Team snapshots.
- Prediction runs and player predictions.
- Team-management plans and versions.
- Approval history.
- Execution attempts and actions.

## 9.2 Aggregate persistence

Persistence operations must respect aggregate boundaries.

Where practical, loading or saving an aggregate should occur through its repository.

Do not introduce a separate repository for every value object.

A value object owned by an aggregate should generally be persisted as part of that aggregate's persistence model.

Independent entities may have their own repositories where their lifecycle and access patterns justify them.

## 9.3 Transaction boundaries

Transactions should protect operations that must be persisted consistently.

Examples:

- Saving a completed PredictionRun and its predictions.
- Persisting a plan and its initial lifecycle state.
- Recording approval against the correct plan version.
- Recording an execution action's state transition.
- Updating the local team representation after successful reconciliation.

External FPL operations must not be assumed to participate in PostgreSQL transactions.

A database rollback cannot undo a transfer already accepted by the FPL platform.

External operations therefore require explicit reconciliation and recovery.

## 9.4 Historical immutability

Completed PredictionRuns, historical TeamSnapshots and audit records must not be silently overwritten.

Changes that require a new historical record should create a new record or version according to the relevant domain rules.

---

# 10. Background processing and scheduling

## 10.1 Responsibility

Some operations must run independently of an active user request.

Examples:

- Scheduled data retrieval.
- Prediction refreshes.
- Plan refreshes.
- Deadline checks.
- Automatic execution.
- Reconciliation.
- Notifications.

These operations should be initiated through background jobs or scheduled tasks.

## 10.2 Job execution

A background job must invoke an application use case.

It must not implement a second version of the business workflow.

For example, the execution scheduler should invoke the same execution workflow used by an explicitly approved plan.

It should not independently implement transfer validation or execution recovery.

## 10.3 Job reliability

Background jobs must account for:

- Duplicate delivery.
- Process restarts.
- Temporary external failures.
- Concurrent execution.
- Expired authentication.
- Missed schedules.
- Retry safety.
- Execution deadlines.

Jobs that trigger external team changes require stronger safeguards than ordinary data retrieval jobs.

## 10.4 Idempotency

Operations that may be retried must be designed so that repeating them does not create unintended duplicate effects.

For external FPL actions, idempotency must not be assumed.

Before repeating an uncertain action, the system must retrieve and reconcile official team state.

## 10.5 Concurrency

The system must prevent conflicting planning or execution operations for the same FPLTeam.

For example, two execution jobs must not concurrently submit conflicting transfers for one team.

Concurrency controls may use database locking, optimistic version checks, Redis locks or another suitable mechanism.

The choice must be justified by the actual consistency requirements.

A distributed lock must not be treated as a substitute for database-level consistency and execution-time validation.

---

# 11. Redis and caching

Redis may be used for:

- Temporary caching of player and fixture data.
- Frequently accessed read data.
- Job coordination.
- Short-lived locks.
- Rate limiting.
- Temporary workflow state where appropriate.

PostgreSQL remains the authoritative store for persistent application state.

Redis must not become the only place where important team state, approval history or execution outcomes are stored.

Cached data must have explicit freshness and invalidation behaviour.

Stale cached information must not override newer authoritative FPL information.

---

# 12. Optimisation architecture

## 12.1 Separation of prediction and optimisation

Prediction and optimisation are separate capabilities.

The prediction component answers:

**How many points is each eligible player expected to score next gameweek?**

The optimisation component answers:

**Given the available predictions, future-value estimates, rules, preferences and constraints, what team-management strategy should be selected?**

The optimiser must not modify or retrain the XGBoost model as part of normal squad optimisation.

## 12.2 Optimisation inputs

The optimisation workflow receives:

- Current squad.
- Budget and transfer balance.
- Applicable SeasonRules.
- PredictionRun.
- Player availability.
- Upcoming fixtures.
- User preferences.
- Planning horizon.
- Relevant chip state.

## 12.3 Optimisation outputs

The optimisation workflow produces a strategy containing relevant information such as:

- Proposed squad.
- Proposed transfers.
- Proposed starting XI.
- Formation.
- Bench order.
- Captain and vice-captain.
- Chip recommendation.
- Expected points evaluation.
- Transfer costs and points hits.
- Relevant assumptions and uncertainty.

The optimiser produces recommendations, not executed team changes.

## 12.4 Candidate evaluation

Candidate strategies must be evaluated as complete feasible strategies.

The system must not choose transfers by simply comparing individual incoming and outgoing players.

The optimiser must respect the expected-points objective and applicable business rules.

---

# 13. Planning and execution architecture

## 13.1 Planning boundary

Planning is responsible for deciding what should happen.

It owns the proposed plan and its lifecycle.

Planning must not communicate directly with the official FPL platform to apply team changes.

## 13.2 Execution boundary

Execution is responsible for carrying out eligible approved actions.

It consumes a valid plan and its associated approval or automatic-execution eligibility.

It must:

1. Retrieve the plan.
2. Validate its current status.
3. Retrieve actual FPL team state.
4. Validate execution preconditions.
5. Create an ExecutionAttempt.
6. Execute individual actions.
7. Record action-level results.
8. Reconcile the actual state.
9. Update application records.

## 13.3 Execution recovery

Execution recovery must be treated as a first-class workflow.

It must not be reduced to generic exception handling.

The system must distinguish:

- Confirmed success.
- Confirmed failure.
- Partial success.
- Uncertain outcome.
- Reconciled outcome.

An uncertain external operation must trigger reconciliation before any further potentially conflicting operation.

## 13.4 Approval

Approval is a domain-relevant business decision.

The system must associate approval with the exact plan version.

The API, user interface or scheduler must not independently decide that a plan is approved.

---

# 14. API architecture

FastAPI provides the HTTP interface.

The API layer should be organised around application capabilities.

Possible endpoint groups include:

- Account endpoints.
- Team endpoints.
- Prediction endpoints.
- Optimisation endpoints.
- Plan endpoints.
- Approval endpoints.
- Execution endpoints.
- Historical-data endpoints.

The exact URL structure should be defined in `CONTRACTS.md`.

API request and response schemas should be separate from domain entities.

The API must not expose internal SQLAlchemy models directly.

The API must enforce the approved single-operator authentication and authorisation boundary before invoking operations that access or modify owner data.

---

# 15. Error handling

Errors must be handled at the boundary where their meaning is understood.

## 15.1 Domain errors

Represent violations of business rules.

Examples include:

- Invalid squad.
- Insufficient budget.
- Invalid transfer combination.
- Invalid approval.
- Unavailable chip.

## 15.2 Application errors

Represent failures in executing a use case.

Examples include:

- Required data unavailable.
- Plan cannot be generated.
- Plan version has changed.
- Execution preconditions are not satisfied.

## 15.3 Infrastructure errors

Represent technical failures.

Examples include:

- Database connection failure.
- FPL API timeout.
- Invalid external response.
- Model loading failure.
- Redis unavailable.

Infrastructure errors should be translated into meaningful application-level outcomes where appropriate.

## 15.4 Execution uncertainty

An external execution timeout must not be handled as an ordinary retryable HTTP error.

It must enter the execution reconciliation workflow.

## 15.5 Logging

Logs should contain enough information to trace important workflows.

Useful identifiers include:

- User ID.
- FPLTeam ID.
- Plan ID and version.
- PredictionRun ID.
- ExecutionAttempt ID.
- ExecutionAction ID.
- Correlation or request ID.

Never log credentials, tokens or other sensitive authentication information.

---

# 16. Security and isolation

The architecture must enforce:

- Authentication for protected operations.
- Authorisation for the single owner's resources.
- Protection of the owner's data from unauthorised access.
- Secure storage of authentication credentials.
- Safe handling of external API tokens.
- Input validation at application boundaries.
- Protection against unauthorised execution.
- Auditability of approval and execution actions.

An unauthorised caller must not be able to approve or execute the owner's plan.

Background jobs must preserve the single owner and account context of the team they operate on.

---

# 17. Configuration

Configuration must be externalised.

Examples include:

- Database connection settings.
- Redis connection settings.
- FPL API configuration.
- Model artifact path.
- Prediction refresh interval.
- Planning schedule.
- Execution schedule.
- Logging level.
- External API timeouts.
- Environment-specific settings.

Configuration must be validated when the application starts or when the relevant component is initialised.

Secrets must not be committed to source control.

Development, testing and production configurations must be distinguishable.

---

# 18. Testing architecture

Testing must follow the test-first development workflow defined in `TESTING.md` and pass all independent checks defined in `QUALITY_CONTROL.md`.

## 18.1 Domain tests

Test:

- Entity behaviour.
- Value-object behaviour.
- Aggregate invariants.
- Domain services.
- Business-rule enforcement.
- Plan lifecycle.
- Transfer validation.
- Optimisation calculations.

Domain tests should not require PostgreSQL, Redis, FastAPI or external API access.

## 18.2 Application tests

Test:

- Use-case orchestration.
- Correct interaction between dependencies.
- Transaction boundaries.
- Failure handling.
- Plan approval.
- Invalidation.
- Execution coordination.
- Reconciliation workflows.

External dependencies may be replaced with controlled test implementations.

## 18.3 Infrastructure tests

Test:

- Repository persistence.
- Database mappings.
- Transaction behaviour.
- FPL API adapters.
- Model loading and inference integration.
- Redis behaviour.
- External response translation.

## 18.4 Integration tests

Test complete workflows across relevant boundaries.

Important examples:

- Connect account and synchronise team.
- Generate predictions and optimise squad.
- Generate and approve a plan.
- Execute and reconcile a plan.
- Handle a timeout after a partially successful transfer sequence.
- Preserve approval history after plan invalidation.

## 18.5 External execution safety

Tests must establish that:

- An invalid plan cannot execute.
- An unapproved chip cannot activate.
- A stale plan cannot execute.
- An uncertain transfer is not blindly retried.
- Completed actions are not duplicated.
- An unauthorised caller cannot modify the owner's team.

---

# 19. Proposed project structure

The following is a proposed starting structure, not a requirement to create every directory immediately.

```text
fpl-management/
│
├── AGENTS.md
├── IMPLEMENTATION.md
├── pyproject.toml
├── .env.example
├── README.md
│
├── docs/
│   ├── DOMAIN.md
│   ├── BUSINESS_RULES.md
│   ├── USE_CASES.md
│   ├── ARCHITECTURE.md
│   ├── CONTRACTS.md
│   ├── TESTING.md
│   ├── QUALITY_CONTROL.md
│   └── DECISIONS/
│
├── app/
│   ├── main.py
│   │
│   ├── domain/
│   │   ├── accounts/
│   │   ├── players/
│   │   ├── seasons/
│   │   ├── teams/
│   │   ├── predictions/
│   │   ├── optimisation/
│   │   ├── planning/
│   │   └── execution/
│   │
│   ├── application/
│   │   ├── accounts/
│   │   ├── synchronisation/
│   │   ├── predictions/
│   │   ├── optimisation/
│   │   ├── planning/
│   │   ├── execution/
│   │   └── historical/
│   │
│   ├── infrastructure/
│   │   ├── database/
│   │   │   ├── models/
│   │   │   ├── repositories/
│   │   │   └── migrations/
│   │   │
│   │   ├── fpl/
│   │   ├── prediction/
│   │   ├── cache/
│   │   ├── jobs/
│   │   └── notifications/
│   │
│   ├── api/
│   │   ├── routes/
│   │   ├── schemas/
│   │   └── dependencies/
│   │
│   └── config/
│
├── tests/
│   ├── unit/
│   ├── application/
│   ├── integration/
│   └── infrastructure/
│
└── scripts/
```

### Project structure rules

1. The structure may evolve as the domain becomes clearer.
2. Do not create empty modules merely to match this diagram.
3. Do not create one file per business noun.
4. Keep related behaviour together.
5. Avoid circular dependencies.
6. Do not place business logic in API routes.
7. Do not place domain logic in SQLAlchemy models.
8. Keep infrastructure implementations separate from domain abstractions.
9. Add a new module only when it represents a meaningful responsibility or boundary.

---

# 20. Architectural decisions and constraints

The following decisions are established:

| Decision | Choice |
|---|---|
| Architectural style | Modular monolith |
| Application framework | FastAPI |
| Primary database | PostgreSQL |
| ORM | SQLAlchemy |
| Cache and coordination | Redis where justified |
| Prediction model | Existing XGBoost model |
| Prediction horizon | Next gameweek |
| Future player valuation | Weighted heuristic combined with next-GW prediction |
| Optimisation objective | Maximise expected FPL points |
| Planning and execution | Separate responsibilities |
| Actual team source of truth | Official FPL platform |
| Background workflows | Scheduled/background jobs |
| Development methodology | Test-driven development |
| Initial deployment topology | Single application, not microservices |

These decisions should not be changed casually.

A proposed architectural change must explain:

- The problem with the current decision.
- Why the change is necessary.
- Its benefits and trade-offs.
- Its effect on existing modules and tests.
- Whether it requires a documented Architecture Decision Record.

---

# 21. Unresolved architectural decisions

The following decisions require further technical design before implementation:

| Area | Question |
|---|---|
| Background jobs | Which job scheduler and queue technology should be used? |
| Transactions | Exact transaction and unit-of-work boundaries |
| Repository design | Which aggregates require repository interfaces? |
| Concurrency | Exact locking and optimistic concurrency strategy |
| Execution ordering | Exact ordering and dependency rules for FPL actions |
| Authentication | Exact FPL authentication and secure token-storage approach |
| Model lifecycle | How model versions are deployed and rolled back |
| Scheduling | How jobs are coordinated across application processes |
| Observability | Logging, metrics, tracing and alerting configuration |
| Deployment | Production hosting and worker topology |

The coding agent must not make irreversible architectural assumptions about these areas.

It should raise decisions when they become necessary for the next implementation step.

---

# 22. Instructions to the coding agent

Before implementing a feature:

1. Read the relevant sections of `DOMAIN.md`.
2. Read the relevant rules in `BUSINESS_RULES.md`.
3. Read the relevant workflow in `USE_CASES.md`.
4. Identify the architectural modules involved.
5. Identify the direction of dependencies.
6. Identify the aggregate responsible for relevant invariants.
7. Identify the required interfaces and external dependencies.
8. Identify unresolved decisions.
9. Write tests before implementation.

Do not:

- Put business workflows in FastAPI endpoints.
- Put domain rules in infrastructure adapters.
- Make domain entities depend on SQLAlchemy or external APIs.
- Let the optimiser execute transfers.
- Let the prediction component decide transfers.
- Let execution bypass plan validation or approval.
- Treat external API timeouts as confirmed failures.
- Introduce microservices without an explicit architectural decision.
- Create unnecessary classes, abstractions or layers.
- Implement unresolved requirements by guessing.

**The goal is a modular, testable and reliable system in which every important business decision has a clear owner and every external action can be validated, tracked and reconciled.**
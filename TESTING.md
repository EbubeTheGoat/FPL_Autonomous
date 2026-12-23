# TESTING.md

## 1. Purpose

This document defines the testing strategy and mandatory development workflow for the autonomous FPL team-management system.

The system makes decisions about the owner's FPL team and may execute those decisions against the official FPL platform. Incorrect behaviour can result in lost points, unwanted transfers, incorrect chip activation, or corruption of historical records.

Testing must therefore verify:

- Domain rules and invariants.
- Correctness of optimisation and planning decisions.
- Separation between proposed and actual team state.
- Approval and plan-version validity.
- Safe execution and recovery from partial or uncertain outcomes.
- Single-operator data protection.
- Correct integration with external systems.

Testing is a development requirement, not a final quality-assurance activity.

## 2. Mandatory test-first development

**Tests must be written before implementation code.**

The coding agent must follow this sequence for every new feature, behaviour change, and bug fix.

### Required workflow

1. **Understand the requirement**
   - Read the relevant requirements, business rules, use cases, architecture, and contracts.
   - Identify the expected behaviour and affected domain concepts.
   - Identify ambiguities or contradictions.
   - Ask for clarification rather than inventing requirements.

2. **Define expected behaviour**
   - Identify normal scenarios, invalid inputs, boundary conditions, and failure scenarios.
   - Determine which layer owns the behaviour.
   - Identify relevant invariants and business rules.

3. **Write tests first**
   - Write tests that describe the expected observable behaviour.
   - Cover the normal case and relevant edge cases.
   - Do not implement production code yet.

4. **Run the tests**
   - Confirm that new tests fail because the required behaviour is not implemented.
   - Confirm that failures are meaningful and caused by the expected missing behaviour.
   - A syntax error, broken test fixture, or unrelated failure does not count as a successful red phase.

5. **Implement the minimum required code**
   - Implement only what is necessary to satisfy the tests.
   - Follow the architecture and existing contracts.
   - Avoid unrelated refactoring or speculative functionality.

6. **Run the tests again**
   - Confirm that the new tests pass.
   - Run relevant existing tests to detect regressions.

7. **Refactor**
   - Improve the implementation without changing expected behaviour.
   - Keep the tests passing throughout.

8. **Test additional scenarios**
   - Add tests for relevant edge cases, invalid states, failures, concurrency, and recovery.
   - Run the relevant test suite again.

### Non-negotiable rules

- Never write implementation code first and add tests afterwards.
- Never delete or weaken a test simply because the implementation fails it.
- Never change an expected result to make incorrect implementation pass.
- Never skip a failing test without identifying and documenting the reason.
- Never use mocks to make an unsafe execution workflow appear successful.
- Do not introduce abstractions solely to make testing easier when a simpler design is appropriate.
- Do not test private implementation details when observable behaviour can be tested instead.

If an existing test is incorrect, explain why and obtain agreement before changing it.

## 3. Testing layers

Testing should follow the system's architectural boundaries.

### 3.1 Domain unit tests

Test domain logic independently of databases, APIs, model files, schedulers, and other infrastructure.

Test:

- Entity behaviour.
- Value object validation and equality.
- Aggregate invariants.
- Business rules.
- Domain services.
- State transitions.
- Domain exceptions.

Examples:

- A squad cannot contain more players than the active season rules permit.
- A squad cannot exceed the club-player limit.
- A transfer cannot violate budget constraints.
- A free-transfer balance cannot become invalid.
- A lineup must satisfy formation requirements.
- A plan cannot be approved after invalidation.
- A completed prediction run cannot be modified.

Domain tests should be fast and deterministic.

### 3.2 Application/use-case tests

Test complete application operations and workflows.

Examples:

- Synchronising an FPL team updates the local representation.
- Generating predictions creates a PredictionRun.
- Optimising a squad uses the intended prediction run and season rules.
- Generating a plan does not mutate actual team state.
- Approving a plan records approval against the correct plan version.
- Modifying a plan requires the appropriate revalidation and approval.
- Executing a plan checks that its assumptions remain valid.
- Reconciling execution updates local state using confirmed official data.

Use fake repositories and fake external-service adapters where appropriate.

Verify both the result and important side effects.

### 3.3 Infrastructure integration tests

Test the actual infrastructure implementations.

Examples:

- PostgreSQL repository persistence and retrieval.
- Database transaction behaviour.
- Redis caching and expiry.
- Database constraints and migrations.
- FPL API adapter request and response handling.
- XGBoost model loading and inference.
- Background-job persistence and recovery.

Use isolated test infrastructure where practical.

Do not rely exclusively on mocked repositories to establish that database persistence works.

### 3.4 API tests

Test FastAPI endpoints at the HTTP boundary.

Verify:

- Request validation.
- Response schemas.
- Authentication and authorisation.
- Correct HTTP status codes.
- Error responses.
- User data isolation.
- API-to-application-layer delegation.

API endpoints must not contain business workflows that should be tested in application services.

### 3.5 End-to-end tests

Test selected critical workflows across multiple layers.

Prioritise:

1. Connect an FPL account and synchronise its team.
2. Retrieve player and fixture data.
3. Generate a prediction run.
4. Optimise the user's squad.
5. Generate a management plan.
6. Present the plan for approval.
7. Execute an approved plan.
8. Reconcile the resulting official team state.
9. Preserve the relevant historical records.

End-to-end tests should be fewer than unit and application tests. They should focus on important user-visible workflows.

## 4. Domain-specific testing requirements

### 4.1 Owner, account, and team ownership

Test that:

- The single application owner has exactly one FPL account.
- An FPL account identifies one FPL team.
- Reconnecting preserves the existing account identity.
- The owner cannot replace the linked FPL account with another account.
- The owner's data is protected from unauthorised access.
- Team synchronisation updates the correct FPL team.

Test unauthorised access explicitly. Cross-user access is not applicable because the deployment serves exactly one owner.

### 4.2 Squad and lineup rules

Test all relevant constraints against the active SeasonRules version.

Include:

- Squad size.
- Position composition.
- Maximum players per club.
- Budget.
- Valid starting XI.
- Valid formations.
- Bench ordering.
- Captain and vice-captain selection.
- Valid player membership.
- Rules that change between seasons.

Do not hardcode season-specific rules into tests when those rules should come from SeasonRules.

Include boundary tests for values exactly at and just beyond each limit.

### 4.3 Prediction tests

Test that:

- Predictions target the correct next gameweek.
- Only information available at the prediction cutoff is used.
- The model receives features in the exact expected training order.
- Missing or invalid features are handled explicitly.
- Model version and prediction provenance are recorded.
- Predictions are associated with the correct PlayerSeason and Gameweek.
- Completed PredictionRuns are immutable.
- Predicted points and actual points remain separate.
- A prediction run contains the expected eligible player predictions.

Test that historical lagged features do not accidentally introduce future information.

Do not require exact floating-point equality where the model or numerical operations may introduce small differences. Use an appropriate numerical tolerance.

### 4.4 Optimisation tests

Optimisation requires extensive testing because a technically valid result may still be a poor or incorrect decision.

Test:

**Squad validity**
- The optimiser produces a valid 15-player squad.
- Budget and club constraints are respected.
- Position requirements are satisfied.
- Incoming players are included in whole-squad evaluation.
- The optimiser does not evaluate incoming players independently of the squad they would join.

**Expected-points objective**
- The optimiser maximises expected FPL points over the planning horizon.
- Transfer costs and points hits are accounted for.
- The planning horizon is respected.
- Team value affects feasible choices but is not treated as the optimisation objective.
- Overall rank is not treated as the optimisation objective.

**Transfer decisions**
- The optimiser evaluates feasible transfer combinations.
- It accounts for free transfers and permitted hits.
- It never exceeds the user's configured hit allowance.
- It does not apply an arbitrary minimum-gain threshold.
- It can determine that retaining the current squad is better than transferring.
- It considers the combined impact of multiple transfers.

**Future value**
- XGBoost predictions are used for the next gameweek.
- Future gameweek estimates use the defined heuristic.
- Heuristic estimates are not presented as XGBoost predictions.
- Availability and fixture information affect valuation as specified.

**Chips**
- Wildcard and Free Hit are evaluated independently.
- Triple Captain considers the proposed captain.
- Bench Boost considers all 15 players.
- Chip comparisons account for their opportunity cost and applicable rules.
- The optimiser never activates a chip without the required explicit approval.

**Preferences**
- Hard preferences are respected.
- Soft preferences influence optimisation without overriding the points objective and official rules.
- Changed preferences trigger the appropriate plan reassessment.

Use small, deliberately constructed squads and prediction datasets to test known outcomes. Where possible, compare the optimiser against a simple exhaustive-search reference implementation for small test cases.

### 4.5 Planning and approval tests

Test that:

- A plan belongs to exactly one FPL team.
- Generating a plan does not change the actual squad.
- A plan records its relevant input versions and snapshots.
- Approval applies to a specific plan version.
- Rejection is recorded in approval history.
- Material modification requires the appropriate revalidation and new approval.
- Actual squad changes invalidate affected pending plans.
- Other relevant changes trigger reassessment.
- Irrelevant changes do not unnecessarily invalidate plans.
- A refreshed plan is not automatically substituted without considering the cost and risk of changing it.
- An approved plan is reassessed before execution.
- An approval is preserved only when its approved actions and assumptions remain valid.

Test the difference between:
- A plan being valid.
- A plan being approved.
- A plan being ready for execution.

These are separate conditions.

### 4.6 Execution tests

Execution is a high-risk area. Tests must verify that the system never blindly repeats an action whose outcome is uncertain.

Test:

**Pre-execution**
- Only eligible plans can execute.
- Required approval exists.
- Chip activation has explicit approval.
- The actual team is synchronised before execution.
- Stale plans are stopped or invalidated.
- Execution actions are validated against current official state.

**Successful execution**
- Successful actions are recorded.
- Actual team state is reconciled after execution.
- The execution attempt has the correct final state.
- Historical records preserve what happened.

**Partial execution**
- Some actions may succeed while later actions fail or remain pending.
- The system records each action independently.
- Remaining actions are revalidated against the updated actual state.
- Execution continues only when the remaining actions are still valid and appropriate.

**Timeouts and uncertain outcomes**
- A timeout does not automatically mean an action failed.
- The system stops further execution.
- It retrieves official team state and reconciles.
- Confirmed successful actions are recorded as successful.
- Confirmed failures are recorded as failed.
- Unresolved actions remain uncertain.
- An unresolved action is never blindly retried.
- If reconciliation cannot establish the outcome, execution stops and human intervention is requested.

**Idempotency and duplicate prevention**
- Repeated job delivery must not cause duplicate execution.
- Repeated requests must not create duplicate actions.
- Existing execution attempts are checked before starting another.
- Action identity and deduplication are tested.
- Recovery must not accidentally repeat a successful transfer.

These tests must use controlled fake FPL execution adapters. Never perform real transfers against a user's team as part of automated tests.

### 4.7 Historical records and audit tests

Test that:

- TeamSnapshot records are immutable.
- Historical player-gameweek statistics are preserved.
- Historical team states are not silently overwritten.
- Plan and approval histories are retained.
- Execution attempts and action outcomes are retained.
- Prediction runs retain model version and cutoff information.
- Reconciliation does not erase the record of earlier events.

## 5. Single-account integrity and concurrency testing

The system serves one application owner and one FPL account. Tests must verify protection of the owner's data and safe concurrent operations.

Test:

- An unauthorised caller cannot retrieve the owner's FPL team.
- An unauthorised caller cannot approve or execute the owner's plan.
- Repository queries enforce the single owner/account boundary.
- Concurrent plan generation does not create conflicting active plans.
- Concurrent execution requests do not execute the same action twice.
- Concurrent synchronisation does not corrupt team state.
- Changes to a plan during approval or execution are handled safely.
- Database transactions preserve aggregate consistency.

Use the single owner/account fixture for integrity tests and explicit unauthorised-caller fixtures for access-control tests.

Do not assume that hiding data in an API response is sufficient. Test the underlying access boundary.

## 6. External integrations and test doubles

External systems must be replaceable in tests.

Use the defined interfaces for:

- FPL data retrieval.
- FPL team execution.
- Prediction model inference.
- Notifications.
- Repositories.
- Background-job scheduling where appropriate.

Prefer simple fakes when a dependency has meaningful behaviour that needs to be controlled.

Use mocks for narrow interaction checks, not as a substitute for testing actual behaviour.

For external API adapters, test:

- Successful responses.
- Invalid responses.
- Missing fields.
- Unexpected data types.
- Authentication failures.
- Rate limiting.
- Network failures.
- Timeouts.
- Malformed JSON.
- Stale or incomplete data.

Do not assume an external API always behaves as documented.

Never call live FPL endpoints for ordinary unit or automated execution tests. Use controlled responses and explicitly isolated integration tests.

## 7. Model and optimisation test data

Create reusable test fixtures for:

- Seasons and SeasonRules.
- Gameweeks and fixtures.
- Players and PlayerSeason records.
- PlayerGameweekStats.
- PredictionRuns and PlayerPredictions.
- FPL teams and squads.
- User preferences.
- TeamManagementPlans.
- ExecutionAttempts and ExecutionActions.

Test data should be deliberately constructed to make expected results clear.

For example, an optimisation test should make it obvious why one transfer combination is better than another. Avoid large, arbitrary datasets where the expected result is difficult to verify.

Use deterministic data for ordinary tests. If randomness is introduced, control the seed.

Do not use production user data or credentials in test fixtures.

## 8. Test organisation

Organise tests according to the project architecture and the behaviour being tested.

A proposed structure:

```text
tests/
├── unit/
│   ├── domain/
│   │   ├── accounts/
│   │   ├── players/
│   │   ├── teams/
│   │   ├── predictions/
│   │   ├── optimisation/
│   │   ├── planning/
│   │   └── execution/
│   └── application/
│
├── integration/
│   ├── repositories/
│   ├── database/
│   ├── redis/
│   ├── fpl_adapters/
│   └── prediction_model/
│
├── api/
│
├── end_to_end/
│
├── contract/
│
├── fixtures/
│
└── conftest.py
```

Adjust the structure when the actual project layout is established. Do not create empty directories or test files just to match this example.

Test names should describe behaviour, preferably using the pattern:

`test_<expected_behaviour>_when_<condition>`

Examples:

- `test_plan_does_not_modify_actual_squad_when_generated`
- `test_approval_is_invalidated_when_approved_transfer_becomes_invalid`
- `test_execution_stops_when_transfer_outcome_is_uncertain`
- `test_user_cannot_access_another_users_team`

## 9. Test quality and maintainability

Tests must be:

- Deterministic.
- Isolated where practical.
- Readable.
- Focused on one behaviour or closely related behaviours.
- Independent of execution order.
- Explicit about expected outcomes.
- Maintainable as domain rules evolve.

Use factories or builders for complex domain objects when they reduce duplication.

Avoid:

- Huge fixtures that hide the behaviour being tested.
- Excessive mocking.
- Tests that depend on live internet access.
- Tests that depend on real user accounts.
- Arbitrary sleeps to wait for background jobs.
- Assertions against private methods or internal implementation details without a strong reason.
- Broad exception assertions that accept unrelated failures.

Prefer controllable clocks, fake adapters, and deterministic job execution over timing-dependent tests.

## 10. Database and migration testing

Test database behaviour separately from pure domain logic.

Verify:

- Repository save and retrieval behaviour.
- Aggregate persistence boundaries.
- Transaction rollback.
- Uniqueness constraints.
- Foreign-key constraints.
- Ownership constraints.
- Historical immutability rules.
- Migration upgrade and downgrade behaviour where supported.

Use a dedicated test database or isolated test database schema.

Tests must not run against production data.

## 11. Background jobs and scheduling

Test scheduled workflows independently from real scheduling infrastructure.

Verify:

- The correct owner and team are processed.
- Duplicate job delivery is safe.
- Failed jobs can be retried only when safe.
- Job state is recorded.
- Deadline-related execution respects the configured rules.
- Auto-execution does not bypass explicit chip approval.
- A stale plan cannot be executed just because a scheduled job was triggered.
- Failures in the owner's workflow do not corrupt unrelated persisted data.

Use a controllable clock for deadline and scheduling tests.

## 12. Running tests and quality checks

The project should use one documented test command and consistent test configuration.

If pytest is selected, the proposed command is:

```bash
uv run pytest
```

The actual commands must be confirmed against the project's `pyproject.toml` and development dependencies. Do not assume that a command works until it has been verified.

Before completing a task, the coding agent must:

1. Run the tests it added or changed.
2. Run the relevant existing tests.
3. Run the full test suite when practical.
4. Run configured linting, formatting, and type checks.
5. Report any failures honestly.
6. Identify tests that were not run and explain why.

A task is not complete merely because the new test passes. Existing behaviour must remain intact.

## 13. Continuous integration expectations

The CI pipeline should eventually run:

- Unit tests.
- Application tests.
- Integration tests using isolated services.
- API tests.
- Contract tests.
- Linting and formatting checks.
- Static type checks, if adopted.
- Migration checks.

Tests must not require production secrets or credentials.

External service calls should be mocked or replaced with controlled test adapters in CI.

A failed required check must prevent the change from being treated as ready for integration.

## 14. Coverage expectations

Code coverage is a diagnostic tool, not the definition of correctness.

Prioritise coverage of:

- Domain invariants.
- Financial and squad constraints.
- Approval and plan lifecycle transitions.
- Optimisation decisions.
- Execution recovery.
- Single-operator access control.
- Data synchronisation.
- Historical integrity.

Do not write meaningless tests simply to increase a coverage percentage.

Critical business rules should have explicit tests even when the overall coverage percentage is high.

## 15. Coding agent instructions

Before implementing a task:

1. Read the relevant requirements and architecture documents.
2. Identify the affected business rules and contracts.
3. Explain the expected behaviour briefly.
4. Identify ambiguities and ask for clarification.
5. Write tests before implementation.
6. Run the tests and confirm the expected failures.
7. Implement the minimum required code.
8. Run tests and refactor safely.
9. Add relevant edge-case and failure tests.
10. Report what changed and which checks passed or failed.

Do not:

- Invent business rules.
- Implement functionality that has not been agreed.
- Change unrelated modules without justification.
- Weaken tests to accommodate incorrect implementation.
- Bypass domain rules in application or infrastructure code.
- Treat a successful API response as proof that an execution action succeeded; reconcile with official team state.
- Claim a task is complete when required tests have not been run.

When requirements, tests, and existing implementation disagree, do not silently choose one. Explain the conflict and request a decision.

## 16. Definition of done

A feature or change is complete only when:

- Its expected behaviour is understood and agreed.
- Tests were written before implementation.
- Tests failed for the expected reason before implementation.
- The implementation satisfies the tests.
- Relevant existing tests still pass.
- Important edge cases and failure paths are covered.
- Architectural boundaries and contracts are respected.
- No existing test was weakened or removed to hide a failure.
- Any unresolved limitations are documented.

**The guiding principle: the tests define the expected behaviour; the implementation must earn the right to pass them.**
# AGENTS.md

## 1. Project overview

You are working on a single-user autonomous FPL Classic team-management system.

The system uses an existing XGBoost player-points prediction model to help manage the application owner's FPL team.

Its responsibilities include:

- Synchronising the owner's actual FPL team.
- Retrieving player, fixture, and gameweek data.
- Predicting player points for the next gameweek.
- Optimising squads, transfers, lineups, and chip opportunities.
- Generating team-management plans.
- Presenting plans for user approval.
- Executing approved actions against the official FPL platform.
- Reconciling execution outcomes with official team state.
- Maintaining historical records and audit trails.

The system is intended to manage real FPL teams. Correctness, safety, data integrity, and traceability take priority over implementation speed.

## 2. Required reading

Before working on a task, read the relevant project documents.

| Document | Purpose |
|---|---|
| `DOMAIN.md` | Domain concepts, relationships, aggregate roots, and invariants |
| `BUSINESS_RULES.md` | Agreed business rules and unresolved decisions |
| `USE_CASES.md` | Expected system workflows |
| `ARCHITECTURE.md` | Architectural boundaries and module responsibilities |
| `CONTRACTS.md` | Interfaces, inputs, outputs, and integration contracts |
| `TESTING.md` | Mandatory testing strategy and test-first workflow |
| `QUALITY_CONTROL.md` | Automated quality gates, retry limits, protected files, and escalation rules |
| `IMPLEMENTATION.md` | Current implementation status, outstanding work, and blockers |
| `DECISIONS/` | Recorded architectural and domain decisions |

Start with this file and then read the documents relevant to the task. Read all documents when making changes that affect multiple modules or system-wide behaviour.

Do not assume that a document's existence means every decision has been finalised.

## 3. Priority of instructions

When working on the project, follow this order:

1. Explicitly agreed user decisions and recorded architectural decisions.
2. Agreed business rules in `BUSINESS_RULES.md`.
3. Domain invariants in `DOMAIN.md`.
4. Use cases, contracts, and quality-control policies (`QUALITY_CONTROL.md`).
5. Architectural guidance.
6. Existing implementation, where it does not conflict with the above.

If two documents conflict, do not silently choose one. Identify the conflict and ask for clarification.

Do not invent missing business rules, assumptions, API behaviour, or product requirements.

Distinguish between:

- Agreed requirements.
- Proposed design choices.
- Unresolved decisions.
- Implementation details.

Do not turn a proposal into an agreed requirement without confirmation.

## 4. Mandatory development workflow

**Tests first. Implementation second.**

Every feature, bug fix, and behaviour change must follow the workflow in `TESTING.md` and pass all gates defined in `QUALITY_CONTROL.md`.

Required sequence:

1. Understand the task and read the relevant documents.
2. Identify affected modules, business rules, contracts, and invariants.
3. Clarify ambiguity before implementation.
4. Define expected observable behaviour.
5. Write tests before production code.
6. Run the tests and confirm they fail for the expected reason.
7. Implement the minimum code needed to satisfy the tests.
8. Run the new and relevant existing tests.
9. Refactor while keeping tests green.
10. Add edge-case, failure, and regression tests.
11. Update `IMPLEMENTATION.md` after completing the task.
12. Record any significant approved decisions in `DECISIONS/`.
13. Report the changes and test results.

Never:

- Implement first and add tests afterwards.
- Delete or weaken tests to make implementation pass.
- Modify protected files listed in `QUALITY_CONTROL.md` without explicit human authorization.
- Change expected behaviour without an agreed requirement.
- Ignore failing tests.
- Claim tests passed if they were not run.
- Skip the red phase without explaining why it was impossible.

If an existing test is wrong, explain the problem and request agreement before changing it.

## 5. Implementation tracking

The project must maintain an `IMPLEMENTATION.md` file as its persistent implementation progress record.

### Initial creation

Before beginning implementation:

1. Inspect the existing repository and project structure.
2. Read the project documentation.
3. Identify what has already been implemented and what remains outstanding.
4. Identify incomplete work, blockers, and unresolved decisions.
5. Create `IMPLEMENTATION.md` based on the actual state of the repository.

Do not simply copy the proposed project phases into the file and mark them as current progress. Verify the implementation first.

### Ongoing maintenance

Before starting a new task:

- Read `IMPLEMENTATION.md`.
- Understand the current implementation phase.
- Check completed work and outstanding tasks.
- Identify relevant blockers and dependencies.
- Continue from the verified project state rather than assuming previous work succeeded.

After completing a task, update `IMPLEMENTATION.md` to reflect:

- Current implementation phase.
- Completed tasks.
- Tasks currently in progress.
- Outstanding tasks.
- Known blockers and unresolved issues.
- Relevant implementation limitations.
- The next recommended implementation task.

### Accuracy requirements

- Only mark work complete when there is evidence in the repository.
- Use tests, implementation inspection, and relevant verification results as evidence.
- Do not mark a feature complete merely because code was generated.
- Do not claim tests passed unless they were actually run.
- Do not remove incomplete work from the record simply because it is difficult.
- Preserve relevant context when updating the file.
- Keep the file concise, accurate, and useful for resuming work.

`IMPLEMENTATION.md` records implementation progress. It does not replace the requirements, business rules, architecture, or decision records.

The agent is responsible for creating and maintaining this file (which is explicitly permitted under `QUALITY_CONTROL.md`). The user remains responsible for approving significant scope and requirement changes.

## 6. Decision management

Maintain a `DECISIONS/` directory containing Architecture Decision Records (ADRs) and significant domain or technical decisions.

The purpose is to preserve important decisions, their reasoning, alternatives considered, and consequences so that future implementation sessions do not unknowingly reverse them.

### Before making a decision

When a decision is needed:

1. Check whether an existing decision record already addresses it.
2. Check the relevant requirements and architecture documents.
3. Determine whether it is a minor implementation detail or a significant decision.
4. Identify the consequences of the available alternatives.

### Decisions the agent can make

The agent may make ordinary implementation decisions when they:

- Are consistent with agreed requirements.
- Respect the existing architecture.
- Do not change domain behaviour or business rules.
- Do not introduce significant architectural consequences.
- Can be changed without compromising system integrity.

Examples:

- Internal function and variable names.
- Private helper methods.
- Straightforward implementation choices.
- Small refactoring decisions.
- Selecting a simple implementation consistent with established contracts.

The agent does not need to create an ADR for every minor coding decision.

### Decisions requiring user approval

The agent must explain the available options and obtain user approval before making decisions that materially change:

- Business rules.
- Domain behaviour or invariants.
- Aggregate boundaries.
- Optimisation objectives or methodology.
- User approval requirements.
- Execution safety and recovery behaviour.
- External integration responsibilities.
- Architectural boundaries or major patterns.
- Security or data ownership requirements.
- Agreed project scope.

The agent may investigate alternatives and draft a recommendation, but must not treat a proposed decision as accepted without approval.

### Recording decisions

For each significant approved decision:

1. Create a clearly named record inside `DECISIONS/` (explicitly permitted under `QUALITY_CONTROL.md` once approved).
2. Include the decision's context and problem.
3. Record the alternatives considered.
4. Record the agreed decision.
5. Explain its consequences and trade-offs.
6. Mark its status appropriately.
7. Update affected project documents when necessary (subject to human authorization for protected specification files).

Use sequential identifiers and descriptive filenames, for example:

- `DECISIONS/001-modular-monolith.md`
- `DECISIONS/002-prediction-horizon.md`
- `DECISIONS/003-execution-reconciliation.md`

A decision record should follow this general structure:

```markdown
# ADR 001: Decision title

## Status
Proposed | Accepted | Superseded | Rejected

## Context
What problem or uncertainty requires a decision?

## Decision
What has been decided?

## Alternatives considered
What other approaches were considered?

## Consequences
What are the benefits, trade-offs, and implications?

## Related documents
Which project documents or requirements are affected?
```

### Decision integrity

- Never silently reverse an accepted decision.
- Never mark a significant proposed decision as accepted without user approval.
- If a decision becomes unsuitable, explain why and propose a replacement.
- Preserve superseded decisions rather than silently deleting their history.
- Update relevant requirements and architecture documents after an approved change.
- Avoid creating decision records for trivial implementation details.

The user approves significant decisions. The agent helps discover, analyse, document, and implement them.

## 7. Architectural principles

The project uses a **modular monolith** with clean/hexagonal architectural principles.

Maintain the following boundaries:

### Domain layer

Contains domain entities, value objects, aggregate roots, domain services, business rules, and domain exceptions.

- Keep domain logic independent of databases, HTTP, Redis, external APIs, and frameworks.
- Enforce invariants at the appropriate domain boundaries.
- Use domain language in names.
- Do not create a class for every noun.
- Do not place infrastructure concerns in domain objects.

### Application layer

Contains use cases and workflow orchestration.

- Coordinate domain operations and external dependencies.
- Use repository and service abstractions where appropriate.
- Own application-level transaction boundaries.
- Do not put business workflows in FastAPI route handlers.
- Do not create a god object that manages every aspect of the system.

### Infrastructure layer

Contains implementations for external dependencies, including:

- PostgreSQL and repository implementations.
- Redis.
- FPL API adapters.
- XGBoost model loading and inference.
- Background jobs and scheduling.
- Notification providers.

Infrastructure implements interfaces required by inner layers. It must not dictate domain behaviour.

### Entrypoints

FastAPI endpoints, scheduled jobs, and CLI commands should invoke application use cases rather than coordinate business logic themselves.

### Dependency direction

Dependencies must point inward:

`Entrypoints → Application → Domain`

Infrastructure implements the interfaces needed by the application and domain. Inner layers must not depend directly on infrastructure implementations.

## 8. Domain and data integrity rules

Respect the established domain model.

Important distinctions:

- `User` (the single application owner), `FPLAccount`, and `FPLTeam` have separate identities.
- The single application owner owns exactly one FPL account.
- `FPLTeam` represents actual synchronised team state.
- `TeamManagementPlan` represents proposed changes and must not mutate actual team state during planning.
- `PredictionRun` represents a completed prediction batch and is shared across teams.
- `TeamSnapshot` preserves historical team state.
- `ExecutionAttempt` records actual execution activity separately from a plan.
- `ExecutionAction` records the outcome of an individual operation.
- `SeasonRules` is versioned and immutable.

Preserve aggregate boundaries and invariants.

Do not silently overwrite historical records.

Do not assume that every domain entity requires its own repository or database table. Persistence design must follow aggregate boundaries and actual requirements.

## 9. Critical planning and optimisation rules

The optimisation objective is to maximise expected FPL points over a dynamic planning horizon.

Respect these established decisions:

- XGBoost predicts points for the next gameweek only.
- Future gameweek value uses the agreed heuristic, not fabricated XGBoost predictions.
- Optimisation evaluates the whole squad and feasible transfer combinations.
- Transfer costs and permitted points hits are included.
- Overall rank is not the optimisation objective.
- Team value affects feasible choices, not the objective itself.
- There is no arbitrary minimum expected-points gain threshold.
- Official FPL rules always take precedence over user preferences.
- Hard preferences are constraints; soft preferences influence the optimisation.
- Chip alternatives must be evaluated according to their specific rules.

Do not introduce a second prediction model or change the optimisation objective without approval.

## 10. Critical approval and execution rules

Treat execution as a high-risk operation.

### Planning

- Generating a plan must not change the actual FPL team.
- A plan must preserve the inputs and versions used to generate it.
- Approval is tied to a specific plan version.
- Material changes require the appropriate reassessment and new approval.
- Changes to actual team state must trigger the appropriate invalidation or reassessment.

### Execution

Before executing:

- Confirm that the plan is eligible.
- Confirm that the required approval exists.
- Synchronise actual FPL team state.
- Validate the plan against current official state.
- Stop if the plan is stale or its assumptions are no longer valid.

Additional rules:

- Chip activation always requires explicit approval.
- Automatic execution must respect the user's configuration and deadline rules.
- Never assume that a timed-out request failed.
- Never blindly retry an uncertain transfer or other execution action.
- Stop and reconcile official state after uncertain outcomes.
- If partial execution is confirmed, update actual state and reassess remaining actions.
- If the outcome remains uncertain, stop and request human intervention.
- Reconcile actual team state after execution.

Do not bypass these safeguards for convenience or speed.

## 11. External integrations

Treat external systems as unreliable.

For FPL APIs and other external providers:

- Validate external data at adapter boundaries.
- Handle missing, malformed, stale, and unexpected data.
- Handle authentication failures, rate limits, network errors, and timeouts.
- Do not allow external response formats to leak into domain models.
- Do not assume a successful HTTP response proves that a requested team action occurred.
- Reconcile execution against official team state.

Keep credentials and secrets in environment-based configuration or an appropriate secrets manager. Never hardcode credentials or commit secrets.

## 12. Implementation standards

- Use clear, descriptive names based on domain language.
- Prefer simple, explicit implementations over unnecessary abstractions.
- Follow existing project conventions.
- Use type hints for public interfaces and important domain/application operations.
- Validate inputs at appropriate boundaries.
- Handle expected failures explicitly.
- Avoid broad exception handling that hides errors.
- Keep functions and modules focused.
- Avoid circular dependencies.
- Do not add dependencies without a clear reason.
- Do not introduce microservices or distributed infrastructure without an agreed architectural decision.
- Keep configuration separate from business logic.
- Document non-obvious decisions and important trade-offs.

Do not refactor unrelated code while implementing a narrowly scoped task unless necessary. Explain any unavoidable wider changes.

## 13. Working with existing code

Before modifying existing code:

1. Inspect the relevant files and their dependencies.
2. Understand how the current implementation works.
3. Check whether tests already describe its behaviour.
4. Identify conflicts with agreed requirements and architecture.
5. Write or update tests before changing behaviour.

Do not assume existing code is correct simply because it exists.

Do not rewrite working modules without a clear requirement.

If existing implementation contradicts an agreed rule, identify the conflict and propose a correction.

## 14. Task execution and communication

For each task, provide a concise explanation of:

- What you understand the task to require.
- Which modules and documents are affected.
- Any ambiguity or conflicting requirements.
- The tests you intend to write.

After implementation, report:

- What changed.
- Which tests were added or modified.
- Whether the tests failed as expected before implementation.
- Which tests and quality checks were run.
- Which checks passed or failed.
- Any unresolved issues or assumptions.
- What was updated in `IMPLEMENTATION.md`.
- Whether any significant decisions were proposed, approved, or recorded.

Do not report success without evidence.

When a task is too large, break it into small, independently testable increments. Do not implement several unrelated features in one step.

## 15. Scope control

Only implement the requested task and its necessary dependencies.

Do not independently add:

- New user-facing features.
- New business rules.
- New optimisation objectives.
- New external integrations.
- New architectural patterns.
- Additional agents or autonomous workflows.
- Unrequested abstractions.

Propose improvements separately when they are useful, explaining the trade-offs.

When a decision is required, ask rather than guess.

## 16. Definition of done

A task is complete only when:

- The requirement is understood and agreed.
- Relevant project documents have been followed.
- Tests were written before implementation.
- The implementation satisfies the expected behaviour.
- Relevant regression tests pass.
- All required quality gates in `QUALITY_CONTROL.md` pass without protected-file violations.
- Architectural boundaries are respected.
- Domain invariants remain valid.
- No test was weakened or removed to hide a failure.
- Test and quality-check results are reported honestly.
- `IMPLEMENTATION.md` reflects the verified project state.
- Significant approved decisions have been recorded appropriately.
- Remaining limitations are documented.

**Primary instruction: understand the domain, establish expected behaviour through tests, and only then write implementation code.**
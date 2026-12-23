# BUSINESS_RULES.md

# Business Rules — Autonomous FPL Management System

## 1. Purpose

This document defines the business rules governing the autonomous FPL Classic team-management system.

It specifies the expected behaviour of:

- Owner and FPL account management.
- Team synchronisation.
- Player and historical data.
- Player-point predictions.
- Squad optimisation.
- Transfer planning.
- Chip evaluation.
- Team selection.
- Plan generation and approval.
- Plan invalidation.
- Automatic execution.
- Execution validation and recovery.
- Historical record preservation.

These rules are authoritative for application behaviour.

The implementation must not invent, weaken or silently reinterpret them.

If a rule is ambiguous, incomplete or conflicts with another rule, the coding agent must raise the issue before implementing the affected behaviour.

---

# 2. Application owner and FPL account rules

### BR-001: One FPL account for the application owner

The single application owner must have exactly one connected FPL account.

### BR-002: FPL account identity

An FPL account must retain its identity when authentication expires.

Reauthentication must reconnect the existing account rather than create a new account association.

### BR-003: Account replacement

The application owner must not silently replace their connected FPL account with another FPL account.

### BR-004: Authentication failure

If authentication expires or fails, the system must request reconnection.

It must not attempt team-management operations without valid authentication.

### BR-005: Single-operator access control

The deployment must prevent unauthorised access to the single owner's FPL account, team state, preferences, plans and execution records. Cross-user isolation is not required because the deployment serves exactly one owner.

---

# 3. Team synchronisation rules

### BR-006: Official FPL state is authoritative

The official FPL platform is the source of truth for actual team state.

The application's stored team state is a synchronised representation, not an independent authority.

### BR-007: Synchronisation

The application must retrieve and reconcile relevant FPL information, including:

- Current squad.
- Player selections.
- Starting XI.
- Formation.
- Bench order.
- Captain and vice-captain.
- Budget and player values.
- Free-transfer balance.
- Transfer history.
- Chip status and usage.
- Relevant gameweek information.

The exact information available must be determined by the external FPL API.

### BR-008: Historical preservation

Synchronising current team state must not silently overwrite historical TeamSnapshots.

### BR-009: Synchronisation failure

If synchronisation fails, the system must distinguish between:

- Successfully retrieved current information.
- Previously stored information.
- Missing information.
- Stale information.

It must not represent stale information as confirmed current state.

### BR-010: External team changes

If the user changes their team directly through the official FPL platform, the application must detect and reconcile the change before executing an existing plan.

---

# 4. Season and FPL rules

### BR-011: Season-specific rules

All FPL rule validation must use the SeasonRules associated with the relevant season.

Rules must not be hardcoded in ways that assume they remain unchanged across seasons.

### BR-012: Squad composition

The squad must satisfy the official requirements for:

- Total squad size.
- Player positions.
- Maximum players from one club.
- Squad budget.
- Other applicable squad restrictions.

The standard squad size is 15 players, subject to the applicable official rules.

### BR-013: Starting XI

The starting XI must satisfy official formation and position requirements.

### BR-014: Bench

The bench must contain the remaining squad players in a valid order.

### BR-015: Budget

The total cost of the proposed squad must not exceed the applicable budget.

The system must account for relevant purchase prices and selling prices according to official FPL rules.

### BR-016: Club limits

The proposed squad must not exceed the maximum number of players permitted from one club.

### BR-017: Rules validation

A proposed team must be validated against the applicable SeasonRules before submission for approval.

Manual modifications must undergo the same validation.

---

# 5. Player data and availability

### BR-018: Player-season information

Player information that changes between seasons must be stored in the relevant PlayerSeason record.

Historical season information must remain available.

### BR-019: Gameweek statistics

PlayerGameweekStats must represent individual player-gameweek records.

Historical statistics must not be replaced with cumulative statistics.

### BR-020: Player availability

The system must consider relevant availability information, including:

- Injuries.
- Suspensions.
- Fitness concerns.
- Rotation risk.
- Other official availability indicators.

### BR-021: Missing availability information

Missing or stale availability information must not be interpreted as confirmation that a player is available.

The system must flag uncertainty.

Critical uncertainty must prevent unsafe automatic execution where it materially affects the validity of the plan.

### BR-022: Fixture information

The optimiser must consider relevant upcoming fixtures and fixture difficulty.

Postponed, rescheduled or otherwise changed fixtures must be handled using the latest available information.

---

# 6. Prediction rules

### BR-023: Prediction horizon

The XGBoost model predicts player points for the next gameweek only.

Historical three-gameweek and five-gameweek feature windows are not future prediction horizons.

### BR-024: Prediction coverage

A PredictionRun must generate predictions for all eligible players required by the optimiser, not just players currently owned by a user.

### BR-025: PredictionRun identity

Every PredictionRun must identify:

- Target gameweek.
- Model version.
- Data cutoff.
- Prediction timestamp.
- Relevant input data provenance.

### BR-026: Prediction consistency

All predictions in one completed PredictionRun must belong to the same coherent model and data snapshot.

### BR-027: Prediction immutability

Completed PredictionRuns must not be silently modified.

A new prediction cycle must create a new PredictionRun.

### BR-028: Prediction information cutoff

The prediction model must only use information available at the specified prediction cutoff.

Information that became available after that cutoff must not leak into the prediction.

### BR-029: Prediction versus actual points

Predicted points and actual FPL points must remain separate.

Actual points must not overwrite historical predictions.

### BR-030: Prediction refresh

The system must refresh predictions periodically and when significant relevant data changes.

A final prediction refresh must occur before the plan is finalised for execution.

The exact refresh interval is an operational configuration.

### BR-031: Prediction failure

If a prediction run is incomplete, invalid or unavailable, the optimiser must not treat missing predictions as valid zero-point predictions.

A previous prediction run may be reused only if it satisfies explicitly defined freshness and validity requirements.

The use of a previous run must be recorded in the plan's provenance.

---

# 7. Optimisation rules

## 7.1 Optimisation objective

### BR-032: Primary objective

The primary optimisation objective is to maximise expected FPL points over a defined planning horizon.

Overall FPL rank is not a direct optimisation objective.

### BR-033: Whole-squad optimisation

The optimiser must evaluate the complete 15-player squad, including proposed incoming players.

It must not optimise transfers independently without considering their effect on the complete squad.

### BR-034: Dynamic planning horizon

The optimiser must use a defined planning horizon.

The horizon may change according to:

- Current gameweek.
- Upcoming fixtures.
- Relevant player availability.
- Expected future changes.
- Chip availability and opportunity cost.

The planning horizon used must be recorded in the plan's provenance.

## 7.2 Player valuation

### BR-035: Hybrid player valuation

Player valuation must combine two approaches:

1. XGBoost predictions for the next gameweek.
2. A weighted heuristic for future gameweeks.

The future-value heuristic may consider:

- Historical performance.
- Upcoming fixtures.
- Fixture difficulty.
- Player availability.
- Other relevant historical indicators.

The existing XGBoost model must not be represented as predicting multiple future gameweeks.

A second ML model must not be introduced without an explicit architectural decision.

### BR-036: Future-value uncertainty

Future-value estimates are heuristic estimates, not confirmed predictions.

The system must distinguish them from XGBoost predictions in its internal representation and explanations.

## 7.3 Squad evaluation

### BR-037: Total expected points

Candidate squads must be compared using expected points over the planning horizon.

The evaluation must account for:

- Expected starting XI points.
- Captaincy effects.
- Relevant bench contributions when applicable.
- Transfer costs.
- Points hits.
- Other applicable FPL costs.

The evaluation must use a consistent accounting method across candidate strategies.

### BR-038: Transfer recommendation

A transfer should be recommended when its expected net benefit over the planning horizon is positive.

There is no arbitrary minimum points-gain threshold.

### BR-039: Complete strategy comparison

The optimiser must evaluate complete feasible transfer combinations rather than evaluating incoming and outgoing players independently.

The optimiser must:

1. Generate feasible transfer combinations.
2. Construct candidate squads.
3. Validate each candidate against applicable FPL rules.
4. Evaluate candidate squads over the planning horizon.
5. Account for transfer costs and points hits.
6. Compare candidate strategies.
7. Select the best valid strategy.

### BR-040: Transfer costs

Transfer evaluation must account for:

- Opportunity cost of retaining outgoing players.
- Expected value of incoming players.
- Applicable transfer costs.
- Points hits.
- Changes in squad value and future flexibility.

### BR-041: Transfer hits

The system must respect the application owner's preferences concerning points hits.

These preferences include:

- Whether points hits are allowed.
- Maximum permitted points-hit allowance.

A transfer plan must never exceed the configured allowance.

### BR-042: Points-hit calculation

Applicable points hits must be included in expected net benefit calculations.

A strategy must not be recommended simply because it produces more gross expected points if its applicable costs make its net expected value worse.

### BR-043: Free transfers

Free-transfer calculations must follow the applicable SeasonRules.

Free-transfer rules must not be independently configurable by the user.

### BR-044: Squad value

Squad value must be considered when evaluating feasible strategies.

However, squad value is not an independent optimisation objective. Its relevance is its effect on affordability and future strategic flexibility.

### BR-045: Tie handling

If candidate strategies have equal expected value, the system must use a deterministic tie-breaking policy.

The policy must be documented and tested before implementation (see Section 17).

## 7.4 Team selection

### BR-046: Formation optimisation

The optimiser must select a valid formation that maximises expected starting XI points while satisfying official formation requirements.

### BR-047: Captain selection

The captain must be selected from the proposed starting XI.

The default selection is the player with the highest predicted points.

### BR-048: Vice-captain selection

The vice-captain must be selected from the proposed starting XI.

The default selection is the player with the second-highest predicted points.

### BR-049: Captaincy after transfer rejection

If the user rejects proposed transfers, the system must recompute the captain, vice-captain, starting XI and bench order using the current squad.

It must not retain selections that depend on players who were not transferred into the team.

---

# 8. Chip evaluation rules

### BR-050: Chip evaluation

The optimiser must evaluate available chips when determining the best management strategy.

### BR-051: Independent chip evaluation

Wildcard and Free Hit must be evaluated independently against the normal-transfer strategy.

The system must not automatically activate either chip merely because several transfers are required.

### BR-052: Wildcard

Wildcard evaluation must consider whether permanent squad changes produce greater expected value than normal transfers, including their associated costs.

### BR-053: Free Hit

Free Hit evaluation must consider the expected value of a temporary one-gameweek squad.

The system must account for the official restoration of the original squad after the Free Hit period, according to applicable SeasonRules.

### BR-054: Triple Captain

Triple Captain evaluation must consider:

- Proposed captain.
- Predicted points.
- Upcoming fixtures.
- Player availability.
- Fixture difficulty.

### BR-055: Bench Boost

Bench Boost evaluation must consider the expected contribution and availability of all 15 players.

### BR-056: Chip approval

Every chip activation requires explicit user approval.

Automatic execution must never activate a chip without that approval.

### BR-057: Chip availability

A chip must not be recommended or executed if it is unavailable, already used or otherwise invalid under applicable SeasonRules.

### BR-058: Chip opportunity cost

Chip evaluation must consider the value of preserving the chip for a potentially better future opportunity.

A chip must not be recommended solely because it produces a positive immediate expected benefit.

---

# 9. Management preferences

### BR-059: User preferences

The optimiser must consider the application owner's management preferences, including:

- Conservative or aggressive transfer strategy.
- Preference for immediate or future value.
- Fixture preference.
- Rotation-risk tolerance.
- Availability-risk tolerance.
- Automatic execution settings.
- Points-hit allowance.

### BR-060: Hard constraints

Hard preferences must be obeyed by the optimiser.

A hard preference must not be violated merely to increase expected points.

### BR-061: Soft preferences

Soft preferences influence optimisation but may be overridden when another option produces better expected FPL points.

Relevant trade-offs should be explainable.

### BR-062: Official rules take precedence

No user preference may override official FPL rules.

### BR-063: Preference changes

A material change to the application owner's preferences must trigger reassessment of affected pending or unexecuted plans.

### BR-064: Preference provenance

Every plan must preserve the preference version or snapshot used when it was generated.

---

# 10. Plan generation and lifecycle

### BR-065: Plan generation inputs

A TeamManagementPlan must be generated from:

- Current synchronised FPLTeam state.
- A valid PredictionRun.
- Applicable SeasonRules.
- Current player and fixture information.
- User preferences.
- Defined planning horizon.

### BR-066: Actual team immutability during planning

Generating or modifying a plan must not directly change the actual FPLTeam.

### BR-067: Plan validation

Every generated plan must be validated before submission for approval.

Validation must include:

- Squad size.
- Position requirements.
- Club limits.
- Budget.
- Transfer rules.
- Formation.
- Starting XI.
- Bench order.
- Captain and vice-captain.
- Chip availability.
- Points-hit allowance.

### BR-068: Plan provenance

Every plan must preserve the inputs or immutable references used to generate it.

At minimum:

- PredictionRun and model version.
- Preference version.
- SeasonRules version.
- Actual team planning baseline.
- Planning timestamp.
- Data cutoff.
- Planning horizon.

### BR-069: Plan refresh

The system must support:

1. Initial plan generation before the gameweek deadline.
2. Periodic plan refreshes.
3. On-demand plan generation.
4. Final refresh before execution.

A refreshed plan must be distinguishable from earlier plans.

### BR-070: Manual plan modification

Users may manually modify proposed plans.

Modified plans must be validated before approval or execution.

The system must preserve the fact that a plan was manually modified.

### BR-071: Plan approval

The complete plan must be presented to the user for approval.

Approval applies to the specific plan version presented.

A materially modified plan requires new approval.

### BR-072: Plan rejection

A rejected plan must not be executed.

The system may generate a revised plan using user feedback or updated information.

### BR-073: Approval history

Approval, rejection, modification and invalidation decisions must be recorded.

The current plan status must not erase previous decisions.

---

# 11. Plan reassessment and invalidation

## 11.1 General policy

### BR-074: Hybrid invalidation policy

The system must use a hybrid approach to plan invalidation.

Not every data change automatically invalidates a plan.

Changes must be classified into:

1. Changes that make the plan invalid or unsafe.
2. Changes that require reassessment.
3. Changes that have no meaningful effect on the plan.

### BR-075: Mandatory invalidation

A plan must be invalidated when its underlying assumptions or approved actions are no longer valid.

Examples include:

- Actual squad changes that affect the proposed actions.
- Material changes to budget or free-transfer balance that make proposed transfers invalid.
- A player becoming unavailable when the plan depends on that player's selection.
- A chip becoming unavailable.
- A relevant change to SeasonRules.
- A material preference change that conflicts with the plan.
- A change to the actual team that makes the planning baseline stale.

### BR-076: Reassessment triggers

The following changes should trigger reassessment but do not automatically invalidate every plan:

- New PredictionRun.
- Updated player availability information.
- Fixture changes.
- Changes in expected future value.
- Changes in non-critical player data.
- Preference changes that may not affect the proposed actions.

Reassessment determines whether the existing plan remains appropriate.

### BR-077: No meaningful change

Irrelevant updates that do not affect plan validity, expected value or execution safety must not cause unnecessary plan regeneration.

## 11.2 Plan replacement

### BR-078: No arbitrary improvement threshold

The system must not use an arbitrary minimum expected-points improvement threshold to determine whether a refreshed plan should replace an existing plan.

Instead, compare the improvement against:

- Expected points gain.
- Transfer costs.
- Execution complexity.
- Remaining time before the deadline.
- Additional uncertainty.
- Operational disruption.

### BR-079: Plan replacement decision

A refreshed plan should replace an existing valid plan when the expected benefit justifies the cost, risk, complexity, and remaining time constraints of changing it, evaluated according to the agreed reassessment criteria (see Section 17).

A small expected-points improvement does not automatically justify replacing a valid plan if outweighed by operational disruption, execution risk, or deadline proximity.

The decision must be explainable.

## 11.3 Approval preservation

### BR-080: Approval belongs to a plan version

Approval applies to a specific plan version and its approved actions.

### BR-081: Material changes after approval

If a material change affects the approved actions or their underlying assumptions:

1. Preserve the original plan and approval history.
2. Invalidate the original plan.
3. Generate a replacement plan.
4. Request approval for the replacement.

### BR-082: Minor changes after approval

Approval may be preserved if reassessment establishes that:

- The approved actions remain unchanged.
- The relevant assumptions remain valid.
- The actual team baseline remains valid.
- Execution preconditions remain satisfied.

Approval must never be preserved merely because the plan was previously approved.

### BR-083: Execution-time validation

Regardless of previous approval, the system must validate the plan against current official FPL state immediately before execution.

---

# 12. Automatic execution and approval rules

### BR-084: Explicit approval

A user may explicitly approve or reject a proposed plan.

Only an approved, valid plan may be executed before the automatic-execution deadline.

### BR-085: Automatic execution setting

Automatic execution is configurable for the single application owner.

### BR-086: Ten-minute deadline rule

If automatic execution is enabled and the user has not responded, the system may execute eligible normal team changes 10 minutes before the gameweek deadline.

This applies only if the plan remains valid and all execution preconditions are satisfied.

### BR-087: Automatic execution disabled

If automatic execution is disabled, the system must wait for explicit approval.

### BR-088: Chip approval exception

Chip activation always requires explicit approval, regardless of the automatic-execution setting.

An unapproved chip must not be activated automatically.

### BR-089: Execution eligibility

Before execution, the system must verify:

- Plan validity.
- Approval or eligibility under automatic execution.
- No invalidation.
- Actual team matches the planning baseline.
- Valid FPL authentication.
- Deadline has not passed.
- Actions remain valid under applicable SeasonRules.
- Relevant data is sufficiently reliable.

### BR-090: Stale plan prevention

If actual FPLTeam state differs materially from the planning baseline, execution must stop.

The system must synchronise the team, reassess the plan and generate a replacement when necessary.

It must never execute a stale plan merely because it was previously approved.

---

# 13. Execution rules

### BR-091: Planning and execution separation

Planning and execution must remain separate responsibilities.

A plan describes intended changes.

Execution records actions performed against the official FPL platform.

### BR-092: Pre-execution synchronisation

The system must synchronise the actual FPLTeam immediately before execution.

Proposed actions must be validated against the latest retrieved state.

### BR-093: Action-level tracking

Every ExecutionAttempt must track individual ExecutionActions.

Each action must have an identifiable status and outcome.

Statuses must distinguish at least:

- Pending.
- In progress.
- Succeeded.
- Failed.
- Uncertain.
- Cancelled.
- Reconciled.

### BR-094: Partial execution

If some actions succeed and others fail or become uncertain, the system must preserve each individual outcome.

It must not mark the entire plan successfully executed merely because some actions succeeded.

### BR-095: Timeout handling

If an execution request times out or returns an uncertain result:

1. Stop all further execution actions.
2. Retrieve the official FPLTeam state.
3. Compare actual state with intended actions.
4. Identify confirmed successes and failures.
5. Identify unresolved actions.
6. Record the reconciliation result.

A timeout must not be interpreted as proof of failure.

### BR-096: Partial-success recovery

If reconciliation confirms some actions succeeded and others remain pending:

1. Update the application's actual team representation.
2. Recalculate relevant budget and free-transfer balance.
3. Revalidate remaining actions.
4. Reassess whether the remaining plan is still appropriate.
5. Continue only if the remaining actions are valid and safe.

If the remaining strategy is no longer appropriate, stop and generate a replacement plan.

### BR-097: Unresolved execution

If reconciliation cannot establish whether an action succeeded:

- Stop execution.
- Mark the affected action as uncertain.
- Keep the ExecutionAttempt unresolved.
- Request human intervention.
- Do not automatically retry the uncertain action.

### BR-098: No blind retries

The system must never blindly retry an uncertain transfer.

It must establish whether the transfer already succeeded before attempting it again.

### BR-099: Multiple execution attempts

A TeamManagementPlan may have multiple ExecutionAttempt records.

Each attempt must be separately identifiable and auditable.

Completed actions from previous attempts must not be duplicated.

### BR-100: Post-execution synchronisation

After execution, the system must retrieve the actual FPLTeam state and reconcile it with the expected result.

An API response alone must not be treated as conclusive proof that the team was updated correctly.

### BR-101: Execution audit

Execution records must preserve:

- Attempt identity.
- Plan identity and version.
- Execution timestamp.
- Individual actions.
- Action outcomes.
- Relevant external responses.
- Reconciliation results.
- Failure information.

Sensitive authentication information must never be stored in ordinary execution logs.

---

# 14. Data quality and uncertainty

### BR-102: Missing data

Missing data must be represented explicitly.

The system must not silently substitute arbitrary values for missing critical information.

### BR-103: Stale data

Stale data must be identifiable by its timestamp or relevant freshness metadata.

### BR-104: Uncertainty

The optimiser must distinguish confirmed information from uncertain information.

Unknown player availability must not be treated as confirmed availability.

### BR-105: Critical uncertainty

Critical uncertainty that could invalidate a proposed action must prevent unsafe automatic execution.

The system may still generate a plan for user review if the uncertainty is clearly disclosed and the plan remains valid.

### BR-106: Data provenance

Relevant predictions, plans and execution decisions must be traceable to the information used to produce them.

---

# 15. Historical and audit rules

### BR-107: Historical team records

The system must preserve historical team state, particularly at gameweek deadlines.

### BR-108: Historical player records

Player statistics must preserve their original season and gameweek context.

### BR-109: Historical predictions

Historical predictions must retain the PredictionRun and ModelVersion that generated them.

### BR-110: Historical plans

The system must preserve historical plans and their approval decisions.

### BR-111: Historical execution

Execution attempts and action outcomes must remain auditable.

### BR-112: No silent historical mutation

Historical records must not be silently overwritten or deleted as part of routine synchronisation, planning or execution.

---

# 16. Rule precedence

When two rules appear to conflict, apply the following precedence:

1. Official FPL rules represented by the applicable SeasonRules.
2. Safety and execution-integrity constraints.
3. Explicit user hard constraints.
4. User preferences and optimisation objective.
5. Default optimiser behaviour.

A lower-priority preference must never override a higher-priority rule.

---

# 17. Rules requiring further specification

The following details remain unresolved and must not be guessed by the coding agent. When implementing a feature that depends on any of these areas, the agent must stop and ask for clarification or propose an ADR before proceeding.

| Area | Outstanding decision |
|---|---|
| SeasonRules | Exact official rules for each supported season |
| Prediction refresh | Exact periodic refresh interval |
| Data freshness | Freshness thresholds for player, fixture and availability data |
| Future valuation | Exact weights and formula for the future-value heuristic |
| Planning horizon | Exact method for selecting its duration |
| Tie-breaking | Deterministic policy for equal candidate values |
| Risk preferences | Exact meaning and weighting of conservative/aggressive preferences |
| Material changes | Exact criteria, cost/risk trade-off weights, and impact thresholds for reassessment and plan replacement (BR-079) |
| Automatic execution | Exact scheduler behaviour and deadline safeguards |
| Chip strategy | Exact calculation of future chip opportunity cost |
| Prediction fallback | Conditions under which an earlier PredictionRun can be reused |
| Partial execution | Detailed recovery rules for individual external FPL operations |

These details require further domain discovery, research or technical design.

---

# 18. Implementation requirements

## Test-first development

All business rules must be implemented using test-driven development.

The required workflow is:

1. Understand the business rule.
2. Identify expected behaviour and edge cases.
3. Write tests describing that behaviour.
4. Run tests and confirm they fail for the expected reason.
5. Implement the minimum code required to satisfy the tests.
6. Run tests and confirm they pass.
7. Refactor without breaking existing tests.
8. Add tests for uncovered edge cases.

Never delete, weaken or modify a valid test simply to make an implementation pass.

## Rule ownership

Business rules should live in the domain or appropriate domain policy/service.

Application workflows should coordinate these rules without duplicating them.

Infrastructure adapters should translate external data into domain-compatible information rather than independently implementing business rules.

## Final instruction to coding agents

Do not implement the entire system from this document in one step.

Work incrementally.

For each rule or use case:

- Identify relevant domain concepts.
- Identify the aggregate responsible for protecting its invariants.
- Identify expected behaviour.
- Write tests first.
- Implement only what the tests require.
- Preserve existing architecture and domain decisions.
- Raise unresolved questions instead of inventing answers.

**The objective is a reliable autonomous FPL management system, not merely an application that generates plausible transfer recommendations.**
---
id: 012
title: FPLTeam aggregate domain model (squad, lineup, budget, captain, chips)
status: escalated
owner: agent
priority: 2
depends_on: []
---

## Goal
Define the domain model for actual FPL team state as an aggregate root (FPLTeam) with value objects/entities needed to represent squad, starting XI, bench order, formation, captain/vice-captain, bank/budget, free transfers, hits taken context as needed, and chip availability/usage state.

## Acceptance criteria
- [ ] Domain tests cover valid squad/lineup/captain/vice-captain/bench/formation/chip-state construction and all invariant violations from DOMAIN.md/BUSINESS_RULES.md relevant to team state (no duplicate player, valid formation/positions, XI size, captain in XI, vice different, bench rules, budget representation as decided).
- [ ] The aggregate enforces invariants at mutation boundaries; no infrastructure/FastAPI/SQLAlchemy imports.
- [ ] Purchase/selling price semantics are explicit (or marked undecided) and consistent with BR-015/ADR 001 price units.
- [ ] FPLTeam is distinct from TeamManagementPlan and is not mutated by planning.

## Context
DOMAIN.md (FPLTeam aggregate, Squad, Lineup, Budget, FreeTransferBalance, ChipStatus), BUSINESS_RULES.md (team composition/transfer/chip rules), ARCHITECTURE.md 5.3/7.3, USE_CASES.md UC-003/004/007/015/019. Evidence gap: no team-state code in src/fpl/domain/. Related: ADR 001 price units.

## Out of scope
- No FPL API sync, no persistence schema, no optimisation/planning.

## Questions (round 1, answered)

The aggregate cannot be modelled correctly without settling the owner-specific price/budget
semantics, the free-transfer and chip-state shape, and the bench ordering rule. `docs/ROADMAP.md`
line 108 already records "Purchase/selling-price representation consistent with BR-015/ADR 001; exact
budget/free-transfer fields exposed by FPL" as undecided for this issue, acceptance criterion 1 says
"budget representation as decided" but no such decision exists, and the issue context names
`ChipStatus` in `DOMAIN.md` although `DOMAIN.md` defines only "current chip state" and no
`ChipStatus` type. No production code or tests have been written.

### Q1. How should owner-specific purchase and selling prices be represented?

BR-015 requires accounting for purchase and selling prices; ADR 001 fixes `Decimal` GBP millions
with one decimal and says these prices belong to squad/team state.

- A. Store `purchase_price` and `selling_price` per squad entry as `Decimal` GBP millions (one decimal); the synchronisation/read adapter supplies both and the domain validates them without computing official selling-price rules.
- B. Store `purchase_price` only; a later application policy computes selling price.
- C. Store neither in this increment; squad entries reference `PlayerSeason` only and BR-015 pricing is marked undecided.

Recommendation: A — it makes BR-015 representable now while keeping official selling-price calculation at the adapter boundary.

### Q2. What should `Budget` contain and how is affordability defined?

- A. `Budget` holds only `bank` as `Decimal` GBP millions (exact tenths); affordability uses bank plus the selling prices of outgoing squad players, and squad value is derived from squad entries.
- B. `Budget` holds synchronised `bank` and `squad_value` as `Decimal` GBP millions with a consistency check against the squad.
- C. `Budget` mirrors the API's integer tenths for `bank` and squad `value`.

Recommendation: A — it keeps one source of truth and the ADR 001 unit while staying consistent with the squad.

### Q3. How should `FreeTransferBalance` be represented?

- A. A single non-negative `available` count validated against the applicable `max_saved`; between-gameweek recalculation stays in synchronisation/application code.
- B. Store `available` plus the consecutive-gameweek/banked metadata needed to recalculate it.
- C. Defer free-transfer balance to issue 014.

Recommendation: A — the aggregate only needs the current balance, and the calculation policy is outside this issue's scope.

### Q4. What chip state should the aggregate model?

The issue expects "chip availability/usage state", but no `ChipStatus` type exists and chip windows are not part of `SeasonRules`.

- A. A `ChipType` enum (wildcard, free hit, triple captain, bench boost) with per-chip `available` / `used` / `active` status, counts validated against `ChipRules`, and windows/usage supplied by later synchronisation.
- B. Store only the chips used or active so far and derive availability from `ChipRules` counts.
- C. Exclude chip state from this increment and create a follow-up issue.

Recommendation: A — it matches the issue's availability/usage wording without inventing windows; B cannot represent "active this gameweek" and C leaves the goal unmet.

### Q5. What makes a bench order valid?

`DOMAIN.md` requires "a valid order" and `LineupRules` provides bench size and GK/outfield composition, but neither defines ordering.

- A. Enforce the exact `LineupRules` composition with the goalkeeper first and an explicit unique outfield order; all bench players are squad members not in the XI.
- B. Enforce composition and uniqueness only, with no goalkeeper-first rule.
- C. Defer bench ordering to issue 024 and store an unordered bench set here.

Recommendation: A — it represents official substitution semantics; B cannot distinguish the substitute goalkeeper slot, and C fails acceptance criterion 1's bench rules.

### Q6. Should points-hit history belong to `FPLTeam`?

The goal says "hits taken context as needed", but neither `DOMAIN.md` nor `BUSINESS_RULES.md` defines a hits field for current team state.

- A. No; points hits are plan/optimisation and execution facts, and the free-transfer balance already reflects their effect. Mark hits out of scope for this aggregate.
- B. Store `points_hits_taken_this_gameweek` on `FPLTeam`.
- C. Add a full transfer-history entity in this increment.

Recommendation: A — it avoids inventing an undefined field and keeps `FPLTeam` to synchronised current state.

### Q7. Is `FPLTeam` season-scoped or does one team record carry the current season?

- A. One persistent `FPLTeam` per account carries the current `season_id`; its squad, lineup, budget and chip state are for that season and are replaced at season rollover.
- B. One `FPLTeam` record per account and season, each with its own identity.
- C. No season on `FPLTeam`; callers pass the applicable `SeasonRuleSet` to every validation.

Recommendation: A — it reconciles the persistent identity and "one FPLTeam per FPLAccount" rule with season-specific squad rules; B conflicts with `DOMAIN.md` 5.1 and C makes season/rule mismatches easy.

## Answers (round 1, from the human, 2026-12-06 21:38:03)
Q1: A,Q2:A,Q3:A,Q4:A,Q5:A,Q6:A,Q7:A,Q8:A

## Agent log

### Plan (2026-12-06, attempt 1 of 3)

Scope: domain model only, in a new `fpl.domain.team` module. Q1-Q7 are answered A and are treated as
binding. The answer string also contains `Q8: A`, but this issue has no Q8 section or text; there is
nothing to apply, so it is recorded here rather than re-asked.

Planned model:

- `SquadEntry` (references a `PlayerSeason`, owner-specific `purchase_price` and `selling_price` as
  `Decimal` GBP millions at one decimal) and `Squad` (no duplicate player/player-season; validates
  size, position composition and club limit against `SquadRules`).
- `Formation` and `Lineup` (starting XI, bench order with the goalkeeper first, captain and
  vice-captain; validates size, formation bounds, bench composition, squad membership and captaincy
  against `LineupRules`).
- `Budget` (bank only; affordability/realisable value derived from squad selling prices) and
  `FreeTransferBalance` (non-negative count validated against the maximum saved transfers).
- `ChipType`, `ChipStatus` and `ChipState` (per-chip available/used/active counts validated against
  `ChipRules`; windows stay with later synchronisation).
- `FPLTeam` aggregate root carrying its own identity, current `season_id`, squad, lineup, budget,
  free-transfer balance and chip state. It is frozen; construction and intention-revealing copy
  methods validate the whole state against an exact `SeasonRules` snapshot of the same season.

Tests first, then implementation, then the wider suite and quality checks. Q1-Q7 will be recorded in
`docs/DECISIONS/003-fpl-team-state-model.md`.

### Red phase (2026-12-06)

Command: `python -m pytest tests/unit/domain/team -q`

Result: failed as expected before any production code existed.

```
ImportError while loading conftest 'tests\unit\domain\team\conftest.py'
E   ModuleNotFoundError: No module named 'fpl.domain.team'
```

### Implementation (2026-12-06)

Added `fpl.domain.team` with the planned types. See the final report for the green test and quality
check results.

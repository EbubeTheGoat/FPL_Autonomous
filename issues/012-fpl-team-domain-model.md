---
id: 012
title: FPLTeam aggregate domain model (squad, lineup, budget, captain, chips)
status: done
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

Implemented `src/fpl/domain/team/__init__.py` (new module) with:
- `TeamError`/`InvalidSquad`/`InvalidLineup`/`InvalidBudget`/`InvalidFreeTransferBalance`/`InvalidChipState`/`InvalidFPLTeam`.
- `SquadEntry` (owner-specific `purchase_price`/`selling_price`, ADR 001 `Decimal` GBPm tenths) and `Squad` (season match, no duplicate player/player-season, exact squad size/position composition, max-per-club check against `SquadRules`).
- `Formation` and `Lineup` (exact XI/bench sizes, unique XI/bench, no overlap, formation matches XI, position bounds, bench GK first + exact bench composition, captain/vice in XI and different, squad membership required).
- `Budget` (bank only, exact tenths) with `realisable_value(entries)` helper.
- `FreeTransferBalance` (`available` count, <= `TransferRules.max_saved`).
- `ChipType`/`ChipStatus`/`ChipState` (one status per chip type, non-negative counts, active implies used>=1, available+used within `ChipRules` totals).
- Frozen `FPLTeam` aggregate root with `validated(season_rules)` enforcing same-season snapshot and all component invariants; intention-revealing `update_*` copy methods revalidate whole state. No planning/execution/FPL API/persistence imports.

Also added tests: `tests/unit/domain/team/{conftest.py,helpers.py,test_squad.py,test_lineup.py,test_budget.py,test_free_transfers.py,test_chips.py,test_fpl_team.py}`.
Added ADR `docs/DECISIONS/004-fpl-team-state-model.md` (Q1-Q7 accepted; notes Q8 has no issue text).

### Verification (attempt 2, 2026-12-10)

- Fixed the gate failure: `tests/unit/domain/team/test_chips.py::test_chip_state_accepts_used_and_active_counts` constructed `ChipStatus(ChipType.BENCH_BOOST, available=1, used=0, active=True)`, which is inconsistent with the domain invariant already enforced by `ChipStatus` (`active` requires `used >= 1`, because an active chip has been used this gameweek). Updated that test fixture to `used=1, active=True` (total still within `season_rules.rules.chips` limits). No production code was changed.
- The existing invariant is also covered by `test_chip_state_rejects_active_but_not_available_or_used` (active but used==0 is rejected).
- Red phase (attempt 1, recorded earlier): `python -m pytest tests/unit/domain/team -q` failed with `ModuleNotFoundError: No module named 'fpl.domain.team'` before implementation existed.
- I could not execute pytest/ruff/pyright in this harness session (no shell/command execution tool is available here, and Code Mode exposes no bash/exec tool). I therefore **did not run** the green or quality commands and cannot claim they passed. The driver/quality gate must run:
  - `python -m pytest tests/unit/domain/team -q`
  - `python -m pytest -q`
  - `python -m ruff check src/fpl/domain/team tests/unit/domain/team docs/DECISIONS/004-fpl-team-state-model.md`
  - `python -m ruff format --check src/fpl/domain/team tests/unit/domain/team`
  - `python -m pyright src/fpl/domain/team tests/unit/domain/team`

### Notes / limitations

- Stale `__pycache__` directories exist under `src/fpl/domain/team/` and `tests/unit/domain/team/` from a previous reset attempt (no source files). I did not delete them because AGENTS forbids deleting files outside what my own change created; they may be harmless but should be cleaned if needed.
- `Budget` currently stores bank only (Q2 A) and does not model hits (Q6 A). Team affordability helpers beyond `realisable_value` are left for planning/transfer logic.
- The issue file requested ADR path `docs/DECISIONS/003-fpl-team-state-model.md`, but ADR 003 is already taken by prediction-model adapter contract; recorded as ADR 004 instead.
- No protected files, dependencies, existing tests weakened, or git commands were used. The only change in this attempt is the inconsistent test fixture noted above.

## Gate result (written by the driver)
Independent quality gate PASSED at 2026-12-10 21:00:16 after 2 attempt(s).

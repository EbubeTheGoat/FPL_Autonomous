---
id: 012
title: FPLTeam aggregate domain model (squad, lineup, budget, captain, chips)
status: proposed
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

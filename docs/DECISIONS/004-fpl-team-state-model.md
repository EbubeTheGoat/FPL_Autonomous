# ADR 004: FPL team state domain model

## Status

Accepted

Approved by the human answers to issue `012-fpl-team-domain-model` on 2026-12-06
(round 1, questions Q1-Q7). The answer string also included `Q8: A`, but the issue
defines no Q8; no additional decision was inferred.

## Context

Issue 012 required an `FPLTeam` aggregate root representing actual synchronised FPL
team state (squad, lineup, budget, free transfers, chip state). `DOMAIN.md` and
`BUSINESS_RULES.md` defined the invariants but left several representation choices
unsettled: owner-specific purchase/selling prices, budget contents, free-transfer
balance shape, chip-state shape, bench ordering, whether hits belong on the team, and
whether the team is season-scoped.

## Decision

### Q1 - Owner-specific prices (A)

`SquadEntry` stores `purchase_price` and `selling_price` as `Decimal` GBP millions with
one-decimal precision (ADR 001 unit). Both are supplied by the synchronisation/read
adapter. The domain validates the values but does not compute official selling-price
rules.

### Q2 - Budget (A)

`Budget` stores only `bank` as `Decimal` GBP millions (exact tenths). Affordability and
realisable value are derived from bank plus selling prices of outgoing/owned squad
entries; squad value is not duplicated.

### Q3 - Free transfers (A)

`FreeTransferBalance` stores a single non-negative `available` count validated against
`TransferRules.max_saved`. Between-gameweek recalculation remains in
synchronisation/application code.

### Q4 - Chip state (A)

`ChipType` enumerates wildcard, free hit, triple captain and bench boost. `ChipStatus`
stores per-chip `available`, `used` and `active` counts. `ChipState` contains exactly one
status per chip type and validates counts against `ChipRules` totals. Chip windows and
when a chip becomes active are supplied by later synchronisation; this increment does not
invent window rules.

### Q5 - Bench order (A)

`Lineup` requires the exact `LineupRules` bench composition: one goalkeeper in the first
bench slot and an explicit unique outfield order for the remaining bench slots. All bench
players must be squad members not in the starting XI.

### Q6 - Points hits (A)

Points-hit history is not stored on `FPLTeam`. Hits are planning/optimisation and
execution facts; the free-transfer balance already reflects the synchronised state.

### Q7 - Season scope (A)

One persistent `FPLTeam` per account carries the current `season_id`. Squad, lineup,
budget and chip state are for that season and are validated against a `SeasonRules`
snapshot with the same `season_id`.

## Alternatives considered

- Q1 B/C: compute or defer selling price. Rejected because BR-015 needs both prices and
  deferral would leave the aggregate unable to represent real team state.
- Q2 B/C: duplicate squad value or mirror API integer tenths. Rejected because they add a
  second source of truth or leak transport representation into the domain.
- Q3 B/C: store recalculation metadata or defer. Rejected because recalculation policy is
  outside this increment and the current balance is sufficient for state validation.
- Q4 B/C: derive availability only or defer chip state. Rejected because derivation cannot
  represent active-this-gameweek and deferral leaves the issue goal unmet.
- Q5 B/C: uniqueness only or unordered bench. Rejected because both fail to represent the
  substitute goalkeeper slot / official substitution semantics.
- Q6 B/C: store hits or full transfer history. Rejected because the field is undefined for
  synchronised current state and would invent aggregate scope.
- Q7 B/C: one record per season or no season on team. Rejected because B conflicts with the
  domain's persistent team identity and C makes season/rule mismatches easy.

## Consequences

- The domain can represent actual team state needed by later sync, planning and execution.
- FPLTeam validates only against supplied `SeasonRules`; no live windows or API values are
  hardcoded.
- The aggregate is frozen and exposes intention-revealing copy/update methods that
  revalidate the whole state, preventing partial mutation.
- Selling-price calculation, transfer recalculation, chip windows, FPL API sync and
  persistence remain separate concerns.
- The issue text mentioned `docs/DECISIONS/003-fpl-team-state-model.md`; ADR 003 was
  already used for the prediction-model adapter contract, so this record uses ADR 004.

## Related documents

- `issues/012-fpl-team-domain-model.md` (answers Q1-Q7)
- `DOMAIN.md` (FPLTeam aggregate and invariants)
- `BUSINESS_RULES.md` (BR-012 to BR-017, BR-043, BR-044, BR-047/048, BR-057)
- `docs/DECISIONS/001-player-price-units-and-stat-set.md` (price units)
- `src/fpl/domain/team/__init__.py`
- `tests/unit/domain/team/`

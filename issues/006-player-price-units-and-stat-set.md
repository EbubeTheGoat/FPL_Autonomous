---
id: 006
title: Define PlayerSeason price units and the full player statistic set
status: open
owner: agent
priority: 1
depends_on: []
---

## Goal
Remove two documented ambiguities in the football-data domain: the unit and representation of
`PlayerSeason.price` (currently a `Decimal` with no documented unit) and the incomplete
`PlayerGameweekStats` statistic set (currently minutes, goals, assists, xG, xA only).

## Acceptance criteria
- [ ] The unit and storage representation of price is stated in a decision record and enforced by tests
      (conversion to and from the official API representation, rounding, invalid values).
- [ ] The set of official per-gameweek statistics to model, and their provenance, is agreed before code is written.
- [ ] Existing published tests keep passing unchanged.

## Context
- `IMPLEMENTATION.md`: "Limitations" (price unit; statistic set) and "Pending architectural decisions".
- `DOMAIN.md` section on football data; `BUSINESS_RULES.md` scoring rules.
- Price and statistic units affect budget calculations and persistence, so this is a domain decision.

## Out of scope
- Persistence of these entities.
- Changing scoring rules.

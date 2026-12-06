---
id: 018
title: Player availability and news representation
status: proposed
owner: agent
priority: 2
depends_on: [17]
---

## Goal
Model player availability/status/news signals needed for prediction/optimisation, sourced from official FPL data.

## Acceptance criteria
- [ ] Representation for availability/status/chance-of-playing/news timestamp is agreed (fields + semantics) before implementation.
- [ ] Domain validation rejects impossible/ambiguous values; unknown is explicit.
- [ ] Mapping from FPL payload is tested with fixtures.

## Context
DOMAIN.md PlayerSeason availability, USE_CASES.md UC-005/007, BUSINESS_RULES.md player availability rules. Current PlayerSeason lacks availability fields.

## Out of scope
- No injury prediction. No unofficial news scraping.

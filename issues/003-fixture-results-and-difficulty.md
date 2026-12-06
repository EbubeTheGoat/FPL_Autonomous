---
id: 003
title: Fixture results and fixture-difficulty representation
status: escalated
owner: agent
priority: 3
depends_on: []
---

## Goal
Represent fixture results and fixture difficulty in the football-data domain so that upcoming-opponent
strength can feed planning later.

## Acceptance criteria
- [ ] The representation of results and of difficulty (source, scale, who computes it) is agreed first.
- [ ] Domain tests cover valid and invalid results and difficulty values.

## Context
- `IMPLEMENTATION.md`: "Fixture result and difficulty representation" is UNRESOLVED and not specified
  in the reviewed documents.
- `Fixture` currently has gameweek, two clubs and an optional kickoff only.
- `DOMAIN.md`, `BUSINESS_RULES.md`.

## Out of scope
- Optimisation use of difficulty.

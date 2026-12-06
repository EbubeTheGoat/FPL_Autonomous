---
id: 005
title: Scheduled polling and gameweek-transition triggers
status: escalated
owner: agent
priority: 3
depends_on: []
---

## Goal
Run the approved 24-hour default polling and detect gameweek transitions so data stays within the
approved freshness thresholds.

## Acceptance criteria
- [ ] Scheduler and job-queue technology decided and recorded before implementation.
- [ ] Transition detection rules agreed (what counts as a transition, how deadlines are read from the API).
- [ ] Tests use fake clocks; no real network or sleeps.

## Context
- `IMPLEMENTATION.md`: "Scheduled polling and gameweek-transition triggers" - thresholds and the 24h default
  are approved; scheduler technology and transition detection are UNRESOLVED.
- `src/fpl/application/freshness.py`; `AGENTS.md` section 7 (no new infrastructure without a decision).

## Out of scope
- Optimisation and execution use cases.

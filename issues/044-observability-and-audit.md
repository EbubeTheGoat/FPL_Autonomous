---
id: 044
title: Observability, structured logging, and audit trails
status: proposed
owner: agent
priority: 2
depends_on: [35]
---

## Goal
Add structured logging/metrics/tracing hooks for critical workflows with redaction and correlation IDs.

## Acceptance criteria
- [ ] Observability stack/tooling decided (undecided).
- [ ] Logs include required IDs (user/team/plan/prediction/execution/correlation) and never secrets.
- [ ] Audit records for approvals/execution remain queryable.

## Context
ARCHITECTURE.md 15.5/21, AGENTS.md 11.

## Out of scope
- No vendor lock-in without decision.

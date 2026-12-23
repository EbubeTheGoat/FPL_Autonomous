---
id: 038
title: Automatic execution and pre-deadline validation (UC-016/024)
status: open
owner: agent
priority: 2
depends_on: [5, 34, 35]
---

## Goal
Implement scheduler-triggered pre-deadline validation and eligible automatic execution of normal actions only.

## Acceptance criteria
- [ ] Tests cover auto-exec disabled, explicit rejection/approval, stale plan, chip excluded without explicit approval, critical uncertainty stop.
- [ ] Deadline/timing uses official gameweek deadline data; fake clock in tests.
- [ ] No chip activation without explicit approval.

## Context
USE_CASES.md UC-016/024, BUSINESS_RULES.md automatic execution rules, AGENTS.md 10. Depends on scheduler issue 005. Single-user conversion approved (ADR 006): automatic execution applies to the single configured account.

## Out of scope
- No real FPL writes.

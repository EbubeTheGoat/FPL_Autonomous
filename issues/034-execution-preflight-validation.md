---
id: 034
title: Pre-execution validation and eligibility service (UC-024 core)
status: proposed
owner: agent
priority: 2
depends_on: [14, 27, 29, 33]
---

## Goal
Validate plan eligibility immediately before execution: auth, approval/auto-exec eligibility, freshness, team-state match, rules, chip approval, deadlines.

## Acceptance criteria
- [ ] Tests cover every refusal case in UC-015/016/024 including stale plan, changed team, missing auth, unapproved chip, expired deadline.
- [ ] No external side effects except reads/sync; no writes to FPL.
- [ ] Uses freshness guard for required categories.

## Context
USE_CASES.md UC-015/016/024, AGENTS.md 10, ARCHITECTURE.md 13.2.

## Out of scope
- No actual submission.

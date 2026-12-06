---
id: 030
title: Manual plan modification and revalidation (UC-012)
status: proposed
owner: agent
priority: 2
depends_on: [27]
---

## Goal
Allow creation of a modified plan version with full revalidation and approval reset.

## Acceptance criteria
- [ ] Tests cover valid modification, invalid squad/formation/cost/chip, points-hit limit exceeded, approved-plan modification resets approval.
- [ ] Previous versions preserved.
- [ ] Official rules override user changes.

## Context
USE_CASES.md UC-012, BUSINESS_RULES.md. Points-hit/auto-exec preference model is partly undecided (see issue 005/BR).

## Out of scope
- No partial patching of executed plans.

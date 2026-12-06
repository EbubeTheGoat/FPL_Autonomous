---
id: 029
title: Plan approval and rejection workflows (UC-010/011)
status: proposed
owner: agent
priority: 2
depends_on: [27]
---

## Goal
Implement application services for explicit approve/reject with audit records and version checks.

## Acceptance criteria
- [ ] Tests cover happy path, stale version, invalidated plan, wrong user/authz, rejection with feedback.
- [ ] Approval binds to exact plan version and actor/timestamp.
- [ ] No execution side effects.

## Context
USE_CASES.md UC-010/011, BUSINESS_RULES.md approval rules, ARCHITECTURE.md 13.4, AGENTS.md 10.

## Out of scope
- No automatic approval. No UI.

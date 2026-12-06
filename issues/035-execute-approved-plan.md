---
id: 035
title: Execute approved plan workflow (UC-015)
status: proposed
owner: agent
priority: 2
depends_on: [32, 33, 34]
---

## Goal
Orchestrate safe execution of an approved plan: preflight, action execution, recording, reconciliation, final status.

## Acceptance criteria
- [ ] Tests cover success, auth expiry, invalidation, action failure, uncertainty, partial success; no blind retry; no duplicate completed action.
- [ ] Chip actions require explicit chip approval.
- [ ] Execution stops on uncertainty and triggers reconciliation.

## Context
USE_CASES.md UC-015/017, AGENTS.md 10, ARCHITECTURE.md 13.

## Out of scope
- No auto-exec scheduling. No real FPL writes in tests.

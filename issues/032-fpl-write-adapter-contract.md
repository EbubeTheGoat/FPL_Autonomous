---
id: 032
title: FPL write adapter contract for transfers/lineup/chips (undecided)
status: proposed
owner: agent
priority: 2
depends_on: [4]
---

## Goal
Define and implement a safe FPL write adapter for team changes behind a port, with strict request/response validation and no blind retries.

## Acceptance criteria
- [ ] Official endpoint contracts for transfers, lineup submission, chip activation are confirmed from FPL API behavior/docs and recorded; undecided/unstable behavior marked explicitly.
- [ ] Adapter returns confirmed/failed/uncertain outcomes; timeouts are uncertain, not success/failure.
- [ ] Tests use fake transport only; no live writes. Security tests cover auth/ownership/header handling.
- [ ] Idempotency/retry policy is explicit and approved before implementation.

## Context
USE_CASES.md UC-015-019, ARCHITECTURE.md 8.2/10.4/13, AGENTS.md 10/11. HIGH RISK.

## Out of scope
- No real FPL account mutation in tests. No execution orchestration.

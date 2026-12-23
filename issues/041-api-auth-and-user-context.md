---
id: 041
title: API single-operator access context foundation
status: open
owner: agent
priority: 2
depends_on: [4]
---

## Goal
Add FastAPI (or agreed framework) foundation with a single-operator access context and authorisation boundary.

## Acceptance criteria
- [ ] Web framework choice confirmed (ARCH mentions FastAPI but dependency not added) - undecided approval needed before adding dependency.
- [ ] Access model decided (trusted single-operator deployment vs explicit operator login) before implementation.
- [ ] Security tests cover unauthenticated access, unauthorised access, CSRF/session as applicable. Cross-user access is not applicable (ADR 006).

## Context
ARCHITECTURE.md 14/16, AGENTS.md 11/15, QUALITY_CONTROL.md protected pyproject/uv.lock. Single-user conversion approved (ADR 006): the API serves one application owner; there is no per-user context or tenant isolation.

## Out of scope
- No business endpoints beyond health/auth skeleton.

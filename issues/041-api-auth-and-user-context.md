---
id: 041
title: API authentication and user-context foundation
status: proposed
owner: agent
priority: 2
depends_on: [4]
---

## Goal
Add FastAPI (or agreed framework) foundation with authenticated user context and authorisation boundaries.

## Acceptance criteria
- [ ] Web framework choice confirmed (ARCH mentions FastAPI but dependency not added) - undecided approval needed before adding dependency.
- [ ] Authn/authz model decided (session/token/OIDC etc.) before implementation.
- [ ] Security tests cover unauthenticated access, cross-user access, CSRF/session as applicable.

## Context
ARCHITECTURE.md 14/16, AGENTS.md 11/15, QUALITY_CONTROL.md protected pyproject/uv.lock.

## Out of scope
- No business endpoints beyond health/auth skeleton.

---
id: 045
title: Deployment/runtime entrypoint and worker topology
status: open
owner: agent
priority: 2
depends_on: [5, 41]
---

## Goal
Provide runnable application/worker entrypoints and deployment configuration.

## Acceptance criteria
- [ ] Deployment target/topology decided (undecided).
- [ ] Health checks, config validation, DB migrations, worker startup documented.
- [ ] No secrets in repo.

## Context
ARCHITECTURE.md 17/21, IMPLEMENTATION.md limitations. Single-user conversion approved (ADR 006): deployment is single-tenant with one owner/account.

## Out of scope
- No production credentials.

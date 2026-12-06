---
id: 008
title: HUMAN - GitHub environment, branch protection, Dependabot
status: open
owner: human
priority: 2
depends_on: []
---

## Goal
Configure the `protected-change-approval` GitHub Environment with required reviewers, branch protection
(PRs, human review, required `quality` check, no bypass for the agent) and verify Dependabot's first run.

## Context
`IMPLEMENTATION.md` "Limitations and required setup". Branch protection is what finally stops a loop
branch from being merged without review. The loop never pushes.

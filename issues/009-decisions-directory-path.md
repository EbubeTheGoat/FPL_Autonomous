---
id: 009
title: HUMAN - reconcile DECISIONS directory path between AGENTS.md and QUALITY_CONTROL.md
status: open
owner: human
priority: 2
depends_on: []
---

## Goal
`AGENTS.md` says decision records live in `DECISIONS/`; `QUALITY_CONTROL.md` and
`quality_control/protection.py` exempt only `docs/DECISIONS/*.md`. Both files are protected, so the
agent cannot fix this. Pick one path and update both documents. Until then the loop brief tells the
agent to use `docs/DECISIONS/`.

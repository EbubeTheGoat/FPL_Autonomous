---
id: 011
title: Roadmap gap analysis - what is missing between the specs and the working app
status: done
owner: agent
priority: 1
depends_on: []
---

## Goal
Produce an honest map from the current code to the finished product, and turn the gaps into
proposed issues that the human can approve. This is analysis only: write no production code and no tests.

## Acceptance criteria
- [x] docs/ROADMAP.md exists and lists every use case in USE_CASES.md and every capability named in
      ARCHITECTURE.md and AGENTS.md (data ingestion, prediction, squad optimisation, transfer planning,
      chip timing, captain and vice-captain selection, execution of decisions, API, frontend, scheduling,
      monitoring and deployment) with a status for each: implemented, partial, or missing.
- [x] Each status is backed by evidence: the exact module, test file or document section you checked.
      Claims you could not verify are labelled unverified. Do not guess.
- [x] For every partial or missing item, a proposed issue file issues/<next free number>-<slug>.md
      with status: proposed, owner: agent, a clear goal, testable acceptance criteria, a depends_on
      list, and any decision that must be made first written as "undecided" (not decided by you).
- [x] Proposed issues are small and independently testable. Split large items such as "build the optimiser".
- [x] docs/ROADMAP.md ends with a recommended build order and the reasoning for it.
- [x] IMPLEMENTATION.md gets a short section pointing to docs/ROADMAP.md.
- [x] No file under src/ or 	ests/ is changed.

## Context
- Read ARCHITECTURE.md, USE_CASES.md, DOMAIN.md, BUSINESS_RULES.md, CONTRACTS.md,
  AGENTS.md and IMPLEMENTATION.md, then inspected src/ and 	ests/ to see what actually exists.
- Existing issues (001-010, including loop proposals; checked issues/) already cover: price units and stat set, model adapter, prediction persistence,
  fixture difficulty, account services, scheduling, and three human tasks. Do not duplicate them; reference them.
- The intended product: each gameweek, build the best squad, make transfers when needed, time chips, and
  pick captain and vice-captain, taking upcoming fixtures into account.
- Also list what is needed beyond code for the product to be trustworthy, for example backtesting
  predictions and the optimiser against past seasons, and safety rules before any real FPL action.

## Out of scope
- Implementing anything.
- Deciding architecture or business rules. Record undecided items so the human can decide.

## Agent log
- Read: AGENTS.md, IMPLEMENTATION.md, ARCHITECTURE.md, USE_CASES.md, DOMAIN.md, BUSINESS_RULES.md, CONTRACTS.md, TESTING.md, QUALITY_CONTROL.md, docs/DECISIONS/001-player-price-units-and-stat-set.md, all issues/*.md, and all non-pycache files under src/fpl and 	ests/.
- Triage: READY (analysis-only issue; no production code/tests requested; no protected-file edits; no dependency changes; no unresolved decision needed to produce the map). No ## Answers section present.
- Red phase: not applicable (no tests/implementation requested or allowed by issue). Documented here per AGENTS 4.
- Changes: created docs/ROADMAP.md (UC-by-UC and capability-by-capability map with evidence and statuses, trustworthiness/safety gaps, build order). Created proposed issue files issues/012-... through issues/046-... (35 small, testable increments; each marks undecided decisions). Updated IMPLEMENTATION.md with a short Roadmap pointer. No files under src/ or 	ests/ changed.
- Commands run (real results):
  - Get-ChildItem -Path src -Recurse -File ... / 	ests ... / issues ... / docs ... (inventory; see session evidence).
  - Select-String -Path USE_CASES.md -Pattern '^## UC-' -> 24 use cases listed (UC-001..UC-024).
  - git status --short before finalizing -> M issues/011-roadmap-gap-analysis.md and ?? docs/ROADMAP.md only, plus new proposed issue files after creation.
- Quality gates not run: no code/tests changed; this task produced analysis/docs/issue files only. Existing suite/gates were not rerun because they were not affected and I did not want to claim fresh results.
- Limitations / assumptions: statuses are based on repository inspection and IMPLEMENTATION.md evidence; live FPL write behaviour and production deployment remain unverified (noted in roadmap). Proposed issues contain undecided decisions where specs do not settle them; human approval is required before implementation.

## Gate result (written by the driver)
Independent quality gate PASSED at 2026-12-06 14:08:48 after 1 attempt(s).

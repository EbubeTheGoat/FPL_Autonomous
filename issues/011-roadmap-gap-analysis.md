---
id: 011
title: Roadmap gap analysis - what is missing between the specs and the working app
status: open
owner: agent
priority: 1
depends_on: []
---

## Goal
Produce an honest map from the current code to the finished product, and turn the gaps into
proposed issues that the human can approve. This is analysis only: write no production code and no tests.

## Acceptance criteria
- [ ] `docs/ROADMAP.md` exists and lists every use case in `USE_CASES.md` and every capability named in
      `ARCHITECTURE.md` and `AGENTS.md` (data ingestion, prediction, squad optimisation, transfer planning,
      chip timing, captain and vice-captain selection, execution of decisions, API, frontend, scheduling,
      monitoring and deployment) with a status for each: `implemented`, `partial`, or `missing`.
- [ ] Each status is backed by evidence: the exact module, test file or document section you checked.
      Claims you could not verify are labelled `unverified`. Do not guess.
- [ ] For every `partial` or `missing` item, a proposed issue file `issues/<next free number>-<slug>.md`
      with `status: proposed`, `owner: agent`, a clear goal, testable acceptance criteria, a `depends_on`
      list, and any decision that must be made first written as "undecided" (not decided by you).
- [ ] Proposed issues are small and independently testable. Split large items such as "build the optimiser".
- [ ] `docs/ROADMAP.md` ends with a recommended build order and the reasoning for it.
- [ ] `IMPLEMENTATION.md` gets a short section pointing to `docs/ROADMAP.md`.
- [ ] No file under `src/` or `tests/` is changed.

## Context
- Read `ARCHITECTURE.md`, `USE_CASES.md`, `DOMAIN.md`, `BUSINESS_RULES.md`, `CONTRACTS.md`,
  `AGENTS.md` and `IMPLEMENTATION.md`, then inspect `src/` and `tests/` to see what actually exists.
- Existing issues (001-010, including any the loop itself proposed; check the issues folder) already cover: price units and stat set, model adapter, prediction persistence,
  fixture difficulty, account services, scheduling, and three human tasks. Do not duplicate them; reference them.
- The intended product: each gameweek, build the best squad, make transfers when needed, time chips, and
  pick captain and vice-captain, taking upcoming fixtures into account.
- Also list what is needed beyond code for the product to be trustworthy, for example backtesting
  predictions and the optimiser against past seasons, and safety rules before any real FPL action.

## Out of scope
- Implementing anything.
- Deciding architecture or business rules. Record undecided items so the human can decide.

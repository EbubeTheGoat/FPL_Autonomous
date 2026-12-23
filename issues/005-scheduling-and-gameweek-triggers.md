---
id: 005
title: Scheduled polling and gameweek-transition triggers
status: blocked
owner: agent
priority: 3
depends_on: []
---

## Goal
Run the approved 24-hour default polling and detect gameweek transitions so data stays within the
approved freshness thresholds.

## Acceptance criteria
- [ ] Scheduler and job-queue technology decided and recorded before implementation.
- [ ] Transition detection rules agreed (what counts as a transition, how deadlines are read from the API).
- [ ] Tests use fake clocks; no real network or sleeps.

## Context
- `IMPLEMENTATION.md`: "Scheduled polling and gameweek-transition triggers" - thresholds and the 24h default
  are approved; scheduler technology and transition detection are UNRESOLVED.
- `src/fpl/application/freshness.py`; `AGENTS.md` section 7 (no new infrastructure without a decision).
- `src/fpl/infrastructure/providers/bootstrap_data.py` already maps `events[].id`/`deadline_time` to `Gameweek`.
- Bootstrap-static payload also exposes per-event `is_current`, `is_next`, `finished`, `is_previous` (not currently mapped).
- Single-user conversion approved (ADR 006): scheduling targets the single configured account, not an enumeration of users.

## Out of scope
- Optimisation and execution use cases.

## Agent log
- 2026-12-10 (attempt 1): Triaged as BLOCKED before code/tests. The issue explicitly requires scheduler/job-queue technology and transition-detection rules to be decided before implementation, and `IMPLEMENTATION.md` lists both as unresolved. AGENTS section 6/7 also requires approval for new infrastructure/dependencies and forbids adding dependencies without decision; `pyproject.toml`/`uv.lock` are protected. No production code or tests were written.

## Questions

Q1. Which scheduler/job-queue technology should issue 005 use? (AC requires this decision before implementation; AGENTS section 7 forbids new infrastructure/dependencies without a decision, and `pyproject.toml`/`uv.lock` are protected.)
- A. No new dependency: in-process polling runner using an injected clock/sleep abstraction, started by the application entrypoint. Consequence: no dependency/lockfile change; fully fake-clock testable; no durable jobs across process restart; fits modular monolith.
- B. APScheduler (in-process library) behind an application port. Consequence: adds a dependency and requires human-approved `pyproject.toml`/`uv.lock` changes; provides interval/misfire features; still in-process, no broker.
- C. External job queue (Redis/RQ/Celery/dramatiq or similar). Consequence: adds dependency plus broker/runtime infrastructure; durable workers but conflicts with modular-monolith/no-new-distributed-infra constraints and is oversized for a 24h poll.
- Recommended: A. It satisfies the approved 24h polling need with no new dependency/infra, stays hexagonal (clock/scheduler behind ports), and is straightforward to test with fake clocks.

Q2. What counts as a "gameweek transition", and how are deadlines read? (AC requires agreed rules. `bootstrap-static` provides `events[].deadline_time` and also `is_current`/`is_next`/`finished`/`is_previous`; deadlines can be rescheduled per domain model.)
- A. Transition = the official current gameweek identity changes between polls (compare current event id/number observed from bootstrap-static). Deadlines are read from `events[].deadline_time`. Consequence: authoritative to FPL state and tolerant of deadline reschedules; transition is detected when a poll observes the change (up to the polling interval unless an extra poll occurs).
- B. Transition = local clock reaches the known deadline of the current gameweek (deadline from mapped/stored gameweek `deadline_time`). Consequence: fires at the deadline moment, but a rescheduled deadline can cause missed/false triggers unless reschedule data is refreshed in time.
- C. Hybrid: run the approved 24h poll AND schedule a deadline-bound check for the next known deadline; confirm a transition only when bootstrap-static shows the current gameweek changed (API marker), deduped by season + new current gameweek id. Consequence: responsive around deadlines and robust to reschedules; slightly more logic but still deterministic and fake-clock testable.
- Recommended: C. It honors the 24h default poll, detects transitions reliably near real deadlines, and uses official API state as the confirmation source to avoid reschedule false positives.

Q3. What should the trigger do in this issue (scope boundary)? ("Run..." is in scope; optimisation/execution are out of scope; bootstrap ingestion/refresh wiring has separate identity/storage concerns.)
- A. Implement application-level poll-due/transition-detection logic plus an in-process runner that invokes injected refresh/trigger handlers (ports/callables); do not wire real optimisation/execution and keep concrete refresh wiring minimal/fakeable. Consequence: delivers testable scheduling/transition behavior within scope; a small follow-up issue can wire concrete refresh jobs.
- B. Wire the runner directly to existing concrete refresh workflows end-to-end (e.g., season-rules refresh/bootstrap ingestion) as part of this issue. Consequence: more end-to-end, but expands scope into integration/storage wiring and may hit unresolved identity/persistence decisions.
- C. Implement only pure decision functions (no runtime loop/entrypoint). Consequence: smallest and safest, but may not satisfy the issue's "Run the approved 24-hour default polling..." wording.
- Recommended: A. It satisfies the issue goal behaviorally while keeping scope controlled and avoiding unapproved integration assumptions.

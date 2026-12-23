# ADR 010: Prototype is the product; advice-only execution

## Status
Accepted (user decision, 2026-12-22)

## Context
The production Clean-Architecture application (ARCHITECTURE.md) is partially
built: domain models, season-rules and prediction persistence, HTTP/FPL
adapters exist, but there is no FastAPI entrypoint, planning/execution
domain, scheduler, or frontend, and ~30 issues remain open with several
unresolved decisions. Separately, the read-only prototype
(`src/fpl/prototype/`, ADR 007) already predicts, optimises and plans
end-to-end, is covered by tests, and is what has actually been run.

## Decision
The prototype is the deliverable product. The production code is retained
(not deleted) as the foundation/roadmap for a future production build; the
prototype reuses its XGBoost adapter and reviewed season-rules supplement.

Execution remains advice-only/dry-run (ADR 007/009): the CLI only reads
public endpoints and optional local state captures, emits a JSON plan, and
Telegram notification is optional. The tested execution safety contract in
`src/fpl/prototype/execution/` stays unwired; building a live driver is a
separate future decision requiring explicit approval.

Only clearly-unused artefacts are removed (bytecode caches, the regenerable
API response cache is git-ignored). Tested code is not deleted.

## Alternatives considered
- Complete all production issues (FastAPI, persistence for all aggregates,
  scheduler, frontend): rejected for now — large, and blocked on unresolved
  decisions in IMPLEMENTATION.md.
- Delete the production layer entirely: rejected — it holds verified,
  tested domain/persistence work and the reviewed season-rules data the
  prototype depends on.
- Live execution via a durable browser driver: deferred — needs a separate
  approval/security decision (cf. the 2026-12-14 unapproved-transfer incident).

## Consequences
- `pandas`, `numpy`, `xgboost` and `pulp` are now declared dependencies
  (previously supplied only by an undeclared provisioned interpreter).
- `python -m fpl.prototype` is the supported entrypoint; README.md documents
  train/backtest/plan/notify.
- `IMPLEMENTATION.md` remains the status record and must distinguish
  prototype-complete from production-partial.

## Related documents
ADR 006 (single-user), ADR 007 (prototype scope), ADR 008/009 (execution
safety), ARCHITECTURE.md, IMPLEMENTATION.md.

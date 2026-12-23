# ADR 009: Dry-run confirmation barrier

## Status

Accepted

Approved by the owner on 2026-12-14 after the repeat rehearsal confirmed an
unapproved Cunha to Wirtz transfer. This record adds the missing safety barrier;
it does not authorise any further FPL write.

## Context

ADR 008 requires one human approval token before `confirm_transfer` or
`submit_lineup`, and D5 says the agent may only act through the bounded
toolbelt. The toolbelt already rejected confirmation without a token, but the
repeat owner-watched rehearsal used the app browser directly rather than a
toolbelt instance. It reached the **Confirm Transfers** dialog and sent
`POST /api/transfers/`, changing the live squad without an approval token.
Official FPL rules state that confirmed transfers cannot be reversed, so the
incident cannot be rolled back by an undo operation.

Evidence is recorded in
`data/prototype/execution/unapproved-transfer-incident-2026-12-14.json`.

The failure was therefore not a missing approval check inside the toolbelt. It
was the absence of a rehearsal object that makes the irreversible calls
unreachable, and the lack of an explicit dry-run flag that refuses execution
even if a token is presented.

## Decision

- `ExecutionToolbelt` accepts `dry_run: bool = False`. When true,
  `execute_transfer` and `submit_lineup` raise `ToolbeltError` before any
  approval is consumed and before any driver method is called. Staging,
  screenshots and preflight remain available so a rehearsal can still inspect
  the confirmation panels.
- A `DryRunDriver` wraps any `ExecutionDriver`. It delegates every read and
  staging method but unconditionally refuses `confirm_transfer` and
  `submit_lineup`, even when called directly outside the toolbelt.
- Every read-only rehearsal must use both `dry_run=True` and `DryRunDriver`.
  Browser-level interaction in a rehearsal is limited to staging and panels;
  clicking a final confirmation control is forbidden.
- This decision does not create a live write path. A real driver and a fresh
  human approval token remain necessary before any future write.

## Alternatives considered

- **Rely only on the agent remembering not to click Confirm.** Rejected: the
  incident proves judgement is not a sufficient safety boundary.
- **Add only the toolbelt `dry_run` flag.** Rejected: it would still allow a
  direct call to a driver's `confirm_transfer` outside the toolbelt.
- **Remove browser automation entirely.** Rejected for now: read-only staging
  and screenshots remain useful, provided confirmation is unreachable.
- **Attempt to reverse the confirmed transfer.** Rejected: FPL does not permit
  it, and a corrective transfer would be another unapproved write.

## Consequences

- Rehearsals can reach the confirmation panel and stop safely.
- A dry-run toolbelt cannot consume an approval token or call a write method.
- Direct driver misuse in a rehearsal fails immediately at the driver boundary.
- The guard is a Python-level boundary. It does not prevent a person or agent
  from manually clicking the live website through unrelated browser tools;
  that remains governed by the operating rule above and by owner supervision.
- No approval token has been issued, and no further live FPL write is
  authorised by this ADR.

## Related documents

- `AGENTS.md` sections 10 and 14
- `docs/DECISIONS/008-agent-operated-execution.md` (D3, D5, D6, D8)
- `src/fpl/prototype/execution/toolbelt.py`
- `tests/unit/prototype/test_execution_toolbelt.py`
- `data/prototype/execution/unapproved-transfer-incident-2026-12-14.json`

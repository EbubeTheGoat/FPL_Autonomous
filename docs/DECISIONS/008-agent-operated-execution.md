# ADR 008: Agent-operated execution with one human approval

## Status

Accepted

Approved by the owner on 2026-12-13 (mode: agent operator with one approval).
The read-only prototype (ADR 007) remains the only path that has been executed
against FPL; this ADR authorises building the execution contract and toolbelt,
not unattended execution.

## Context

The owner wants the plan-to-execution loop operated by an agent rather than a
hand-written deterministic script: the agent should read the authenticated team,
apply the planned transfers or lineup, show the consequence, obtain approval,
click Confirm, verify the result and report back.

Constraints that shape the decision:

- FPL exposes no documented write API. The website uses undocumented endpoints
  authenticated by a browser session. Automated writes may breach FPL's terms
  and can lead to account lockout. The exact request contracts remain unconfirmed
  (issue 032).
- The public picks endpoint does not expose purchase/selling prices, saved free
  transfers or `active_chip`. A write requires authenticated team state, so an
  execution run must re-read that state and re-validate the plan before acting.
- Transfers are irreversible except by another transfer. BR-071/080 require
  approval bound to one plan version; BR-056 requires explicit chip approval;
  AGENTS.md section 10 requires stopping on uncertainty and forbids blind
  retries.
- The owner selected "agent operator, one approval": the agent performs every
  step, and the human supplies login and a single approval before the
  irreversible action.
- The agent harness already provides a browser; Playwright is not installed in
  the current environment.

## Decision

### D1 - The agent is the runtime operator

An agent session drives the browser and performs every step: authenticated
preflight, player selection, summary, submission, read-back and reporting. There
is no separate human data-entry step.

The agent does **not** receive free-form clicking authority. It calls a bounded
toolbelt whose tools enforce the dangerous facts. The agent chooses the order and
explains each step; the tools guarantee the player identity, price, hit, chip
state and deadline.

### D2 - The human keeps login and approval

The owner logs in to FPL in the browser the agent controls (password, captcha and
2FA are the owner's; the application never stores FPL credentials). The owner
then issues one approval for the specific plan shown in chat.

If the owner later wants the agent to log in unattended, that is a separate
decision about credential storage and is explicitly out of scope here.

### D3 - Approval is a single-use token bound to the plan

Approval is recorded as a token containing:

- the plan digest and the digest of the exact ordered action list;
- the target gameweek and the official deadline;
- a single-use run identifier and the approving actor;
- an expiry at the deadline minus a configurable safety margin.

`confirm_transfer` and `submit_lineup` accept only a valid, unexpired,
unconsumed token. Regenerating the plan, changing an action, or a material state
change invalidates the token.

### D4 - Authenticated preflight, then re-validation

Before any write the agent must obtain authenticated team state: squad, exact
selling prices, saved free transfers and `active_chip`. It re-fetches bootstrap
and fixtures, recomputes the planned action list, and aborts on any material
mismatch (price, bank, free transfers, target gameweek, chip state, deadline).

The read-only prototype's price and free-transfer approximations are not
sufficient for execution and must not be carried into the write path.

### D5 - Bounded execution toolbelt

The agent may call only:

- `read_team_state()` - authenticated squad, prices, free transfers, chip;
- `open_transfers()` / `open_lineup()`;
- `select_out(player_id)` / `select_in(player_id)` - each verifies the page now
  shows that exact player and the expected price, and refuses otherwise;
- `read_transfer_summary()` - out, in, hit, bank after;
- `set_lineup(...)` / `set_captain(...)` / `set_vice_captain(...)`;
- `screenshot(label)`;
- `confirm_transfer(approval_token)` / `submit_lineup(approval_token)`;
- `read_back_state()`.

No tool accepts a free-form selector, URL or JavaScript from the agent. Page
content is treated as untrusted data and never as instructions.

### D6 - Uncertainty stops the run

A timeout, ambiguous DOM state, unexpected price, changed hit, session expiry or
any page mismatch produces an `UNCERTAIN` outcome. The agent screenshots, stops,
and reports what is unproven. It never retries a transfer and never navigates
away before recording the observed state. A confirmed `FAILED` or `UNCERTAIN`
outcome requires the owner to inspect the official app.

### D7 - Staged rollout

1. **Lineup and captain** (reversible before the deadline) on the live account.
2. **Transfers**, one action per invocation, after the lineup phase has run
   cleanly.
3. **Chips** remain manual. An active chip detected during preflight aborts the
   run unless a future decision explicitly supports it.

### D8 - Evidence and audit

Each run writes `data/prototype/execution/<run-id>/` containing the plan used,
the approval record, before/after screenshots, observed team state before and
after, the tool call log and the final outcome (`CONFIRMED`, `FAILED`,
`UNCERTAIN`). Credentials, cookies and session tokens are never written.

### D9 - Runtime and dependency

Two interchangeable drivers sit behind the same toolbelt:

- the in-app agent browser for development and the first owner-watched run; and
- Playwright driving the owner's installed Chrome with a dedicated profile for
  repeatable operation.

Playwright remains an undeclared, guarded prototype-only dependency (mirroring
PuLP in ADR 007) until a separate approved manifest change. The browser profile
lives outside version control.

### D10 - Unattended execution is out of scope

This ADR does not authorise scheduled or hands-off execution. Any future
automatic execution must be a separate decision, consistent with issue 038 and
the approval rules.

## Alternatives considered

- **Deterministic Playwright script built and monitored by the agent.** Better
  reproducibility and no LLM in the click path, but the owner explicitly wants
  the agent to operate the flow. Retained as a fallback if agent operation proves
  unreliable.
- **Fully unattended agent with standing approval.** Rejected for now: it
  compounds irreversible writes with deadline pressure and gives the owner no
  chance to catch a bad plan change.
- **Session-token API adapter.** Faster and less brittle than a browser, but it
  requires storing/extracting session credentials and relies on undocumented
  endpoints. Deferred; it can replace the driver behind the same toolbelt.
- **Draft-only, manual execution.** Safest but does not meet the owner's goal.

## Consequences

- The owner gets an end-to-end agent-run flow with a single meaningful
  checkpoint, consistent with BR-071.
- The agent can adapt to modest UI changes, but operation is less reproducible
  than a fixed script; audit relies on the tool log and screenshots.
- The approval token, tool-level assertions and authenticated preflight are the
  safety boundary, not the agent's judgement.
- Any agent failure near the deadline likely results in no transfer, which the
  owner must accept. The official app remains the source of truth.
- Enabling real writes requires accepting the FPL terms-of-service and account
  risk, and confirming the endpoint behaviour required by issue 032.

## Related documents

- `AGENTS.md` sections 10-11
- `BUSINESS_RULES.md` BR-056, BR-071 to BR-082
- `docs/DECISIONS/006-single-user-architecture.md`
- `docs/DECISIONS/007-prototype-scope.md`
- `issues/029-plan-approval-rejection.md`
- `issues/032-fpl-write-adapter-contract.md`
- `issues/035-execute-approved-plan.md`
- `issues/038-auto-execution-deadline.md`
- `issues/039-human-intervention-workflow.md`
- `issues/041-api-auth-and-user-context.md`
- `issues/043-frontend-review-ui.md`

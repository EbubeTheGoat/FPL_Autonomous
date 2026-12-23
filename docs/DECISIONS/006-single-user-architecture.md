# ADR 006: Single-user architecture

## Status

Accepted

Approved by the human on 2026-12-12 (assessment and plan review; decisions
D1-D10). This ADR supersedes the multi-user statements in the project
specifications listed under "Related documents" and in the decision itself.

## Context

`AGENTS.md`, `DOMAIN.md`, `BUSINESS_RULES.md`, `ARCHITECTURE.md`,
`USE_CASES.md`, `CONTRACTS.md` and `TESTING.md` described a multi-user system in
which each application user owns one FPL account and data must be isolated
between users. The human approved converting the project to a single-user
architecture without rebuilding it.

The repository state at the time of the decision was:

- The only production code that encoded multi-user behaviour was
  `fpl.domain.accounts` (`User`, `FPLAccount.user_id`, `AccountOwnershipError`).
- Only two test modules exercised that behaviour.
- There was no API layer, no user/account persistence and no multi-tenant
  database schema, so no data migration or schema removal was required.
- FPL authentication, reconnection and account-identity preservation are FPL
  platform concerns, not multi-tenancy concerns, and remain required.
- `fpl.application.ports.identity` resolves provider entity identities (club,
  player, gameweek). It is unrelated to application-user identity and is
  retained unchanged.

## Decision

### D1 - Identity model (A: singleton owner)

The deployment serves exactly one application owner. `User` is retained as the
single configured owner/operator identity. It preserves ownership and audit
references for the one `FPLAccount`, management preferences, plans and execution
records. The domain does not itself enforce deployment-level singularity; the
application/configuration layer is responsible for resolving exactly one owner.

Alternatives rejected:

- **B - Remove `User` entirely.** `FPLAccount` would become the aggregate root
  and preferences/audit would reference the account. This is a larger change
  now and discards the explicit owner concept for no immediate benefit.
- **C - Keep the multi-user model and deploy one user.** This does not satisfy
  the single-user objective and leaves misleading isolation requirements.

### D2 - Account replacement

The connected FPL account remains irreplaceable (BR-003). The single owner must
not silently replace the account. Reconnection continues to target the same FPL
account identity. Allowable operator reconfiguration is not introduced.

### D3 - Application access boundary

The choice between a trusted single-operator deployment and an explicit
operator login is deferred to issue 041. This ADR records that the boundary is
single-operator, not per-user, and that the decision must be made before the API
layer is implemented.

### D4 - User isolation

BR-005 is replaced by a single-operator access-control rule: the deployment must
prevent unauthorised access to the single owner's FPL account, team state,
preferences, plans and execution records. Cross-user isolation is no longer a
requirement because no second user exists.

### D5 - Preferences

Preferences become the single owner's management preferences. Hard/soft
semantics and official-rule precedence are retained (BR-059-BR-062). Preference
versioning and plan provenance are retained (BR-063-BR-064).

### D6 - Persistence and audit

When account/owner persistence is implemented (issue 004), it stores exactly one
owner and one FPL account. The existing owner reference on the account (currently
`FPLAccount.user_id`) remains for audit; no tenant-scoped columns or queries are
introduced and no rename is required.

### D7 - Terminology

"User" is retained where it means the human actor/operator (for example
"user approval"). The tenancy sense is removed: specifications say "the
application owner" where they previously meant "each application user" or
"another user".

### D8 - Protected specifications

The human authorised the agent to update the protected specification files as
part of this decision. The protected-file gate still applies and must be run
with the externally approved flag for these changes.

### D9 - One FPL account per deployment

The deployment manages one FPL account and one FPL team. Support for multiple
FPL accounts or teams in one deployment is not required.

### D10 - Decision record location

This record lives in `docs/DECISIONS/`, consistent with the loop convention.
Issue 009 (the `DECISIONS/` versus `docs/DECISIONS/` inconsistency in protected
documents) remains open.

## Alternatives considered

- Retaining the multi-user domain and merely documenting a single-user
  deployment. Rejected: leaves contradictory rules, tests and contracts.
- Removing `FPLAccount` together with `User`. Rejected: `FPLAccount` is required
  for FPL authentication and reconnection.
- Removing provider identity resolution. Rejected: it is unrelated to user
  identity and is required by ingestion.

## Consequences

- The account domain keeps one-account, no-replacement and identity-preservation
  invariants, now framed as single-owner invariants.
- Cross-user ownership/isolation tests are replaced by single-owner invariant and
  access-control tests; no retained behaviour is weakened.
- FPL authentication and reconnection remain unchanged.
- Scheduling and automation operate on the single configured account rather than
  enumerating users.
- Future API work uses a single-operator access boundary; the specific mechanism
  is deferred to issue 041.
- No database migration is required at the time of this decision because no
  user/account tables exist.

## Related documents

- `AGENTS.md` sections 1 and 8.
- `DOMAIN.md` section 3.1.
- `BUSINESS_RULES.md` BR-001-BR-005 and BR-059-BR-064.
- `ARCHITECTURE.md` sections 5.1, 10, 14 and 16.
- `USE_CASES.md` UC-001, UC-002, UC-016 and UC-023.
- `CONTRACTS.md` sections 3.1, 5.3, 7.1 and 10.
- `TESTING.md` sections 4.1 and 5.
- `IMPLEMENTATION.md` and `docs/ROADMAP.md`.

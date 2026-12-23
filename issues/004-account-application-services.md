---
id: 004
title: Account application services (link, reconnect) and authentication flow
status: blocked
owner: agent
priority: 3
depends_on: []
---

## Goal
Application services for UC-001 and UC-002 (linking and reconnecting an FPL account), built on the
existing accounts domain model.

## Acceptance criteria
- [ ] The authentication flow and account repository method signatures are agreed first.
- [ ] Tests cover linking, idempotent re-link, the single-owner match invariant and reconnection.
- [ ] Access-control tests added under `tests/security/` for the single-operator boundary.

## Context
- `IMPLEMENTATION.md`: "Authentication flow and account-specific repository method signatures" UNRESOLVED.
- `USE_CASES.md` UC-001, UC-002; `CONTRACTS.md` open items; `AGENTS.md` section 11 (secrets handling).
- Single-user conversion approved (ADR 006, 2026-12-12): the deployment has one configured owner and one FPL account. Repository contracts must not be tenant-scoped; the former cross-user ownership conflict becomes a single-owner match invariant. Cross-user security tests are replaced by single-operator access-control tests.

## Out of scope
- API routes.
- Executing any real FPL action.

## Agent log

- 2026-12-10: Triaged ISSUE-004. Read AGENTS/IMPLEMENTATION/USE_CASES/CONTRACTS/DOMAIN and existing `fpl.domain.accounts` + existing app port/UoW patterns. BLOCKED: acceptance criterion requires authentication flow and account repository method signatures to be agreed first; IMPLEMENTATION/CONTRACTS mark these unresolved; UC-001/UC-002 also touch initial sync (UC-003) dependency. No production code or tests written. Questions added for human decision.
- 2026-12-12: Single-user conversion approved (ADR 006). The owner is a configured singleton; account repositories/UoW must not be tenant-scoped. Q2's `UserRepository` is now an owner repository, and Q3's cross-user conflict becomes a single-owner match invariant. Remains blocked on the authentication flow and repository signatures.

## Questions

Q1. **Authentication boundary (UC-001 steps 2-5).** The real FPL auth flow is unresolved and no live FPL calls/credentials may be used. How should the application service obtain a verified FPL identity?
- **A (Recommended).** Define an application port (e.g. `FPLAccountAuthenticator`) with a single method like `authenticate(credentials) -> AuthenticatedFPLAccount` returning only verified identity data (`fpl_account_id`, `fpl_team_id`); credentials are an opaque input type owned by the port boundary and never stored/logged by the service. The link service takes `(user_id, credentials, authenticator, unit_of_work)` and orchestrates: authenticate -> load/persist via domain+repos -> return result. Real FPL mechanism is a later infrastructure adapter. *Consequence:* testable with a fake adapter, preserves hex boundaries, does not guess FPL endpoints; requires agreeing the port name/signature and the `AuthenticatedFPLAccount` DTO shape.
- **B.** No authenticator port now; the service takes an already-verified `fpl_account_id` and `fpl_team_id` (caller handled auth). *Consequence:* simplest, but UC-001 authentication/invalid-credential flow is not representable in the application service and security tests for "authentication" become thin.
- **C.** Model full credential lifecycle (store/refresh/revoke tokens) in domain/application now. *Consequence:* guesses unresolved FPL auth/token behaviour and risks leaking secrets into the wrong layer.

Q2. **Repository / Unit-of-Work contract (CONTRACTS open item).** What persistence port signatures should the account services use, following the existing repo+UoW pattern (`SeasonRulesUnitOfWork`/`PredictionRunUnitOfWork`)?
- **A (Recommended).** `AccountRepository` with `get_by_id(account_id: UUID) -> FPLAccount` (raises `FPLAccountNotFound`), `get_by_user_id(user_id: UUID) -> FPLAccount | None`, `add(account: FPLAccount) -> None`, `save(account: FPLAccount) -> None` (or equivalent explicit update). `UserRepository` with `get(user_id: UUID) -> User` (raises `UserNotFound`) and `save(user: User) -> None` for persisting the link. `AccountUnitOfWork` exposes `users` and `accounts` and owns commit/rollback. *Consequence:* supports UC-001 ownership conflict (lookup by FPL account id), idempotent relink (lookup by user), and reconnect (load by user/account); mirrors existing explicit UoW style. Minor naming/signature details can follow existing conventions.
- **B.** Single repository handling both User and FPLAccount. *Consequence:* fewer types but mixes two aggregates and diverges from existing one-repo-per-responsibility pattern.
- **C.** Different signatures (please specify). *Consequence:* I will follow the exact contract you provide.

Q3. **Idempotent re-link / reconnect semantics at application level (UC-001 alt B, UC-002).** When `link_fpl_account` authenticates an FPL identity that is already linked to the same user, should the service treat this as an idempotent re-link that also restores authentication state (calls domain reconnect / marks CONNECTED) and persist it? And for reconnect, should the service require the user to already have a linked account, authenticate, then call domain `reconnect(fpl_identity)`?
- **A (Recommended).** Yes. `link_fpl_account`: same user + same FPL identity => idempotent success, ensure account is CONNECTED (reconnect semantics), no duplicate record; same FPL identity owned by different user => reject with an ownership/conflict error that does not reveal the other user; different FPL identity for a user who already has one => reject (domain `AccountAlreadyLinked`). `reconnect_fpl_account`: requires existing linked account for user, authenticates, rejects if authenticated identity differs (domain `AccountIdentityMismatch`), otherwise restores CONNECTED and persists. *Consequence:* matches UC-001/UC-002 and domain invariants; makes auth/ownership tests concrete.
- **B.** Re-link only returns existing association without touching auth status; reconnect is a separate strict-only path. *Consequence:* expired accounts cannot be recovered through the UC-001 "already connected" branch; may diverge from UC-001 alt B.
- **C.** Different behaviour (please specify). *Consequence:* I will follow the specified rules.

Q4. **"Initial team synchronisation" (UC-001 step 9) and service result.** UC-003 sync is not implemented. What should the link service do after a successful new link?
- **A (Recommended).** Do not synchronise. Return a result object indicating outcome (e.g. `linked` / `already_linked` / `reconnected`) and the account/team ids needed by a later UC-003 workflow; include a flag like `requires_initial_sync` when a new link was created. *Consequence:* keeps scope within issue 004, avoids inventing sync contracts; caller can trigger UC-003 later.
- **B.** Add a `TeamSyncPort` dependency and call it on new link. *Consequence:* introduces a new cross-module contract not yet agreed/implemented.
- **C.** Fail/block linking until UC-003 exists. *Consequence:* blocks account linking unnecessarily.


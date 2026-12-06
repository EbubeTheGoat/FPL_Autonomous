---
id: 017
title: Bootstrap-static ingestion for players/clubs/events/fixtures
status: escalated
owner: agent
priority: 2
depends_on: []
---

## Goal
Add adapters/application workflow to ingest official bootstrap-static (and fixtures/events endpoints as needed) into football-data domain records with provenance and freshness snapshots.

## Acceptance criteria
- [ ] Endpoint/field mapping is documented for each ingested entity; ambiguous mappings marked undecided.
- [ ] Validation rejects malformed/missing required fields; no fabricated values.
- [ ] Produces DataSnapshot provenance and is freshness-guard compatible.
- [ ] Tests use captured fixtures/fake transport; opt-in live smoke check follows existing pattern.

## Context
USE_CASES.md UC-005, ARCHITECTURE.md 5.2/8.2, CONTRACTS.md external integration. Existing: pl_api.py bootstrap rule extraction, element_summary.py. Fixture difficulty/result representation is separate (issue 003).

## Out of scope
- No optimisation. No DB schema beyond what is needed and approved.

## Questions (round 1, answered)

Q1. **Scope of endpoints/entities (title includes "fixtures", but fixture difficulty/result representation is unresolved in `IMPLEMENTATION.md` / issue 003, and `Fixture` has no difficulty/result fields).** What should this issue ingest?
- A. Bootstrap-static only: map teams -> `Club`, element_types+elements -> `Player`/`PlayerSeason`, events -> `Gameweek`. Do not call `/fixtures/`; create a follow-up issue for fixtures after issue 003 resolves difficulty/result representation. (Smallest safe increment; avoids guessing fixture semantics.)
- B. Bootstrap-static entities as in A, plus fetch `/api/fixtures/` and map only fields already representable by `Fixture` (`id`, `event` -> gameweek, `team_h`/`team_a` -> clubs, `kickoff_time`). Document `team_h_difficulty`/`team_a_difficulty`/scores as unmapped/undecided; do not add domain fields. (Satisfies the title; leaves difficulty undecided as acceptance allows.)
- C. Same as B, but also carry raw difficulty/score values in a separate non-domain DTO for later use. (Preserves data now, but introduces an ad-hoc structure not backed by an approved contract.)

**Recommended:** B. It delivers the requested fixture mapping without inventing domain semantics, and the acceptance criteria already permit marking ambiguous mappings undecided.

Q2. **Season identity.** Bootstrap-static does not provide the internal season UUID/label used by `Season`/`Gameweek`/`PlayerSeason`. How should the workflow obtain season identity?
- A. Caller passes an existing `Season` (or `season_id` + label) into the ingestion workflow; ingested `Gameweek`/`PlayerSeason` records reference that season. (Explicit; no fabricated season identity.)
- B. Workflow derives a season label from payload dates and generates a new `Season` UUID internally. (Convenient, but risks duplicate/mismatched season identities without persistence/resolution rules.)
- C. Return records without season-bound domain objects where season is unknown. (Avoids guessing but makes output incomplete and awkward.)

**Recommended:** A. Season identity is external context; the caller/application service should supply it.

Q3. **Identity resolution / output shape (issue 019 football-data persistence is open; there is no repository to look up existing UUIDs by FPL id).** How should ingestion produce domain objects that require internal UUID identities?
- A. Add an `IdentityResolver` port (lookup-or-create internal UUID by provider + entity type + external id). Ingestion uses it to produce real domain objects (`Club`, `Player`, `PlayerSeason`, `Gameweek`, `Fixture`) with stable IDs across runs; tests use an in-memory resolver. (Hexagonal, testable, persistence can implement later.)
- B. Pure extraction returns intermediate validated DTOs keyed by FPL external IDs (no internal UUIDs); converting to domain entities is deferred to issue 019. (No identity guessing, but this issue would not actually produce domain records.)
- C. Generate deterministic UUIDv5 values from provider/entity/external id inside ingestion. (Stable without DB, but hardcodes an identity scheme that may conflict with future persistence decisions.)

**Recommended:** A. It satisfies "ingest into football-data domain records" now while keeping identity storage behind a port.

Q4. **DataSnapshot/provenance granularity when multiple endpoints are involved.** What should "Produces DataSnapshot provenance" mean here?
- A. One `DataSnapshot` per retrieved endpoint payload (e.g. one for bootstrap-static, one for fixtures if fetched), and the ingestion result references the snapshot(s) used. (Matches existing single-payload clients and keeps provenance precise.)
- B. One combined `DataSnapshot` for the whole ingestion run, even if multiple endpoints were fetched. (Simpler shape, but loses which payload came from where/when.)
- C. One `DataSnapshot` per entity type. (Too granular; snapshots would not correspond to real retrievals.)

**Recommended:** A. It aligns with existing retrieval metadata and freshness checks that evaluate a snapshot's cutoff/quality.

Q5. **Player availability/news fields (bootstrap `elements` include `status`, `chance_of_playing_*`, `news`, `news_added`, etc., but `PlayerSeason` has no availability fields and issue 018 is open).** How should these be handled?
- A. Do not map availability/news into domain objects in this issue; document the fields as unmapped/deferred to issue 018. (No domain-model expansion without an agreed representation.)
- B. Extend `PlayerSeason` with availability/news fields now. (Would resolve issue 018 implicitly without its required representation agreement.)
- C. Map availability/news into a separate ad-hoc structure returned alongside domain objects. (Preserves data but adds unapproved contract surface.)

**Recommended:** A. It avoids inventing availability semantics while keeping the mapping documented.

## Agent log
- 2026-12-06: Triaged issue. No production code/tests written. The issue requires decisions that affect domain boundaries/identity and touches unresolved fixture-difficulty representation (issue 003) and missing football-data persistence (issue 019). Set status to blocked pending answers.

## Answers (round 1, from the human, 2026-12-06 21:39:46)
Q1: A,Q2:A,Q3:A,Q4:A,Q5:A,Q6:A,Q7:A,Q8:A

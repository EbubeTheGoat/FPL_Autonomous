# ADR 005: Bootstrap-static football-data ingestion

## Status

Accepted

Approved by the human answers to issue `017-football-data-bootstrap-ingestion`
on 2026-12-06 (round 1, questions Q1-Q5). The answer string also included
`Q6: A`, `Q7: A` and `Q8: A`, but the issue defines no Q6-Q8; no additional
decision was inferred.

## Context

Issue 017 required ingesting official `bootstrap-static` data into the
football-data domain records with provenance and freshness-compatible
snapshots. `IMPLEMENTATION.md` recorded unresolved questions that the issue
could not answer by itself: which endpoints to ingest, how a season identity is
obtained, how internal UUID identities are produced while football-data
persistence (issue 019) is still open, how provenance is scoped when retrieval
involves several payloads, and how player availability/news is represented while
issue 018 is open. Fixture difficulty/result representation (issue 003) was also
unresolved.

## Decision

### Q1 - Scope of endpoints and entities (A)

Ingest `bootstrap-static` only. Map `teams` to `Club`, `element_types` and
`elements` to `Player` and `PlayerSeason`, and `events` to `Gameweek`. Do not
call `/fixtures/` in this issue. Fixture ingestion is deferred to a follow-up
issue after issue 003 resolves difficulty/result representation.

### Q2 - Season identity (A)

The caller supplies an existing `Season`. Ingested `Gameweek` and
`PlayerSeason` records reference that season. No season identity is derived from
the payload or generated internally.

### Q3 - Identity resolution (A)

Add an `IdentityResolver` port that returns a stable internal UUID for a
provider, entity type and external identifier, creating the identity when it is
unknown. Ingestion uses the port to produce real domain records with identities
that are stable across runs. Tests use an in-memory resolver; persistence will
implement the port later. Season-scoped records (`PlayerSeason`, `Gameweek`)
also pass the supplied season, because provider identifiers such as event
numbers repeat across seasons.

### Q4 - Provenance granularity (A)

One `DataSnapshot` describes one retrieved endpoint payload. This issue retrieves
one `bootstrap-static` payload, so the ingestion result carries exactly one
snapshot. Callers supply the dataset version label because the content-hash
algorithm is still undecided. When no data cutoff is supplied it defaults to the
retrieval time, because the payload carries no dataset-level timestamp.

### Q5 - Availability/news fields (A)

Do not map `status`, `chance_of_playing_*`, `news` or `news_added` into domain
objects. Document them as unmapped and deferred to issue 018.

## Alternatives considered

- Q1: also fetching `/fixtures/` and mapping only representable fields (B), or
  carrying raw difficulty/score values in an ad-hoc DTO (C). Both were rejected
  in favour of the smallest safe increment that avoids guessing fixture
  semantics.
- Q2: deriving a season label from payload dates and generating a season UUID
  (B), or returning no season-bound records (C). Both risk incorrect or
  incomplete season identity.
- Q3: returning validated DTOs keyed by provider identifiers without domain
  identities (B), or generating deterministic UUIDv5 values inside ingestion
  (C). B does not produce domain records; C hardcodes an identity scheme that
  may conflict with future persistence.
- Q4: one combined snapshot per ingestion run (B), or one snapshot per entity
  type (C). B loses retrieval provenance; C does not correspond to real
  retrievals.
- Q5: extending `PlayerSeason` with availability fields now (B), or returning
  them in an ad-hoc structure (C). Both would decide issue 018's representation
  without its required agreement.

## Consequences

- The ingestion adapter is deliberately limited to one endpoint, so fixture
  mapping, difficulty and results remain unimplemented until their own decision.
- Identity storage remains behind a port. Until issue 019 implements a
  persistence-backed resolver, identities are stable only within the lifetime of
  the supplied resolver instance.
- Provenance stays precise: one snapshot per retrieval, compatible with the
  existing freshness guard.
- Player availability and news are not available to planning until issue 018 is
  resolved.
- The caller owns season identity and the dataset version label; the adapter
  never fabricates either.

## Related documents

- `issues/017-football-data-bootstrap-ingestion.md`
- `docs/BOOTSTRAP_STATIC_MAPPING.md`
- `DOMAIN.md` (football-data identities, club, player, gameweek, player season)
- `CONTRACTS.md` external integration
- `ARCHITECTURE.md` 5.2/8.2
- ADR 001 (player price units)

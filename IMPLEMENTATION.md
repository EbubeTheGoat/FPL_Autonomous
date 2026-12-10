# Implementation Status

## Current phase

Application implementation. Completed units: accounts domain model, prediction domain aggregate, football-data identity and relationship foundation, prediction provenance, versioned season rules, season-rules persistence contracts, hybrid rules retrieval/publication, the HTTP transport for the official bootstrap endpoint, the production FPL API runtime, the reviewed production 2026/27 season-rules supplement bundle, the live supplement publication path, explicit data freshness policies, the prediction application service, the defined player price units and official per-gameweek statistic set, prediction-run persistence (append-only repository/UoW + SQLAlchemy migration, issue 002), official element-summary ingestion, Neon database configuration, the XGBoost prediction-model port and adapter (issue 001), the FPLTeam actual-team-state domain aggregate (issue 012, code/tests added; verification commands not executed in this session), and bootstrap-static football-data ingestion (issue 017, code/tests added; verification commands not executed in this session).

## Issue 012 - FPLTeam aggregate domain model (2026-12-10, attempt 2, ready for gate)

- Added `src/fpl/domain/team/__init__.py` with frozen domain types: `SquadEntry` (owner `purchase_price`/`selling_price`, ADR 001 tenths), `Squad`, `Formation`, `Lineup`, `Budget` (bank only), `FreeTransferBalance`, `ChipType`/`ChipStatus`/`ChipState`, and `FPLTeam` aggregate root.
- Invariants enforced at construction/copy boundaries against an exact same-season `SeasonRules` snapshot: squad size/position/club limits, no duplicate player or player-season, XI/bench sizes and composition (bench GK first), formation/XI consistency, captain/vice in XI and different, free-transfer max, chip-type completeness and count limits.
- Added unit tests under `tests/unit/domain/team/` covering valid construction and invariant violations for squad, lineup, budget, free transfers, chips and the aggregate update methods.
- Added `docs/DECISIONS/004-fpl-team-state-model.md` recording accepted Q1-Q7 (Q8 had no issue text; not inferred). ADR 004 used because ADR 003 already exists.
- Attempt 2 fix (gate feedback): corrected `tests/unit/domain/team/test_chips.py::test_chip_state_accepts_used_and_active_counts` to use `used=1, active=True` for an active bench boost (was `used=0`, which violated the `ChipStatus` invariant "active chip must have been used"). No production code changed.
- Verification limitation: this session could not execute shell commands (no command-exec tool available). Red phase was recorded before implementation (`ModuleNotFoundError: No module named 'fpl.domain.team'`). Green pytest/ruff/pyright were **not run** here and must be run by the driver/gate.
- Limitations: no sync/persistence/planning/optimisation/execution; selling-price calculation, transfer recalculation and chip windows remain outside the domain; stale `__pycache__` dirs from a prior reset remain under `src/fpl/domain/team/` and `tests/unit/domain/team/` (not deleted).

## Issue 017 - Bootstrap-static football-data ingestion (2026-12-10, ready for gate)

- Added `src/fpl/application/ports/identity.py`: `IdentityEntityType` (club, player, player-season, gameweek) and an `IdentityResolver` port that returns a stable internal UUID by provider, entity type and external identifier, with an optional season scope for identifiers that repeat per season.
- Added `src/fpl/infrastructure/providers/bootstrap_data.py`: a payload-only `extract_bootstrap_football_data` mapper and an `ingest_bootstrap_football_data` workflow that retrieves exactly one `bootstrap-static` payload through `BootstrapStaticClient`, builds one `DataSnapshot` (`provider="official-fpl-api"`), and maps `teams` to `Club`, `element_types`/`elements` to `Player`/`PlayerSeason`, and `events` to `Gameweek`.
- Validation completes before any identity is resolved, so malformed payloads create no partial identities. Exact `payload.<section>[<index>].<field>` paths are reported; duplicates, unknown club/element-type references, blank names, non-positive identifiers/prices and naive deadlines are rejected. No value is defaulted or fabricated.
- Season identity is caller-supplied and player-season/gameweek identities are season-scoped. `dataset_version` is caller-supplied (the content-hash algorithm is undecided); `data_cutoff` defaults to the retrieval time; quality defaults to `CONFIRMED`. The snapshot is compatible with `require_fresh_data`.
- Availability/news fields and fixtures are deliberately unmapped, per ADR 005. Added `docs/DECISIONS/005-bootstrap-static-ingestion.md`, `docs/BOOTSTRAP_STATIC_MAPPING.md`, and follow-up proposal `issues/047-fixture-ingestion.md`.
- Tests added before implementation: an in-memory resolver, the mapping/validation tests, the workflow tests and an opt-in live check. Verification limitation: this session could not execute shell commands (no command-exec tool available; shell automation fails with `EPERM` and the code runtime cannot access the filesystem). The red phase and the green pytest/ruff/pyright runs were **not executed** here and must be run by the driver/gate.
- Limitations: no persistence-backed identity resolver (issue 019), no fixture ingestion (issue 047, blocked on issue 003), and no mapping of player availability/news (issue 018).

## Implemented units

### Unit 1 - Accounts domain model (UC-001, UC-002 domain rules)

- `User` has persistent identity and at most one linked `FPLAccount`.
- Linking the same account is idempotent; linking a different account is rejected.
- An account owned by another user cannot be linked.
- `FPLAccount` retains its identity and FPL team identity.
- Account identity, owner identity and FPL team identity are immutable after construction; state transitions occur only through domain methods.
- Authentication state can require reauthentication, and authenticated operations are rejected until restored.
- Reconnection restores the original account identity; a different identity is rejected without changing the association or FPL team identity.

Tests were written before implementation and cover normal, idempotent, invalid-link, ownership, authentication-state, identity-mismatch and immutability behaviour. Application services, authentication adapters and repositories remain unimplemented because the exact authentication flow, repository interfaces and unit-of-work contract are listed as unresolved in `CONTRACTS.md`.

### Unit 2 - Prediction domain aggregate (DOMAIN 3.5, BR-023 to BR-031)

- `ModelVersion` identifies the prediction model and rejects an empty identifier.
- `PlayerPrediction` references a player season and target gameweek and requires finite predicted points. Negative points remain valid because FPL scoring can produce them.
- `PredictionRun` preserves identity, target gameweek, model version, data cutoff and prediction timestamp.
- A run is immutable after construction, stores predictions as a tuple and rejects empty runs, predictions for another gameweek and duplicate player-season predictions.
- The aggregate has no dependency on FPLTeam, users, optimisation, execution, external APIs or persistence.

Tests were written before implementation and cover provenance preservation, multiple predictions, empty runs, wrong gameweeks, duplicate players, non-finite points, negative points, model-version validation, immutability and defensive tuple storage.

### Unit 3 - Football-data identity and relationship foundation (DOMAIN 3.2, 3.3, BR-011, BR-108)

- `ExternalIdentifiers` maps external provider identifiers to internal identities; provider and identifier values must not be blank, the mapping is read-only, and a required provider is reported explicitly when absent.
- `Club`, `Season`, `Player`, `PlayerSeason`, `PlayerGameweekStats`, `Gameweek` and `Fixture` each have their own UUID identity.
- `Club` and `Player` require an FPL external identifier.
- `Gameweek` belongs to one season, has a positive number and a required timezone-aware deadline normalised to UTC. Rescheduling preserves every prior deadline in an ordered history.
- `PlayerSeason` belongs to one player and one season and holds the season-specific club, position and price. Club, position and price changes return an updated record with the same identity and an ordered history of previous values.
- `PlayerGameweekStats` belongs to one player season and one gameweek. Double gameweeks are represented by one aggregated record; its natural key is `(player_season_id, gameweek_id)`. Counts and expected values must be finite and non-negative.
- `Fixture` references its gameweek and both participating clubs, rejects a club playing itself, and normalises a known kickoff to UTC.
- `DataQuality` defines explicit `CONFIRMED`, `STALE` and `MISSING` states; unknown values are rejected.
- The football-data package depends only on the shared domain error type and the external-identifier value object. It does not depend on team management, predictions, optimisation, execution, persistence or external APIs.

Tests were written before implementation. The new test modules initially failed to import because the identity, data-quality and football-data modules did not exist. Tests cover identity and external mapping, season-scoped gameweeks, deadline normalisation and change history, player-season uniqueness context, season-specific changes, aggregated gameweek statistics, fixture participation, data-quality states, and invalid inputs.

### Unit 4 - Prediction provenance and player identity exposure (CONTRACTS 3.4, 6.3, 8.1, BR-028, BR-106)

- `DataSnapshot` is an immutable provenance record with a snapshot identity, data provider, retrieval timestamp, data cutoff timestamp, dataset version or content hash, and data-quality status.
- Snapshot timestamps must be timezone-aware and are normalised to UTC. Provider and dataset-version values must not be blank. Unknown quality states are rejected.
- `PredictionRun` can reference the snapshot used to produce its predictions. When a snapshot is supplied, its cutoff must match the run's data cutoff.
- `PlayerPrediction.resolve_player_id(player_season)` derives player identity through the referenced `PlayerSeason`. A mismatched player season is rejected, and player identity remains stable across season-specific changes.
- `PredictionRun` still supports construction without a snapshot for compatibility with the existing published aggregate tests. Application services must supply the snapshot when creating completed runs.

Tests were written before implementation. The snapshot and provenance tests initially failed at import because `fpl.domain.provenance` did not exist; the player-identity test then failed because `resolve_player_id` did not exist. Tests cover snapshot provenance, UTC normalisation, invalid quality states, immutability, run provenance, cutoff consistency, player-identity derivation and mismatched player seasons.

### Unit 5 - Versioned season rules (DOMAIN 3.4, BR-043 to BR-063)

- `SeasonRules` identifies an immutable rules snapshot by `(season_id, version)`. The version must be a positive integer; booleans, floats, zero and negative values are rejected.
- `SeasonRuleSet` is a complete snapshot of the squad, lineup, transfer, chip and scoring rules. Each rule group is a frozen value object, so nested values cannot be mutated.
- `SeasonRulesHistory` retains every published version for one season. A history starts at version 1, corrections create the next contiguous version, and publishing an existing or out-of-order version is rejected.
- Publishing rules for another season is rejected. `SeasonRulesHistory.get` resolves a `SeasonRulesReference` to the exact historical snapshot and rejects references from another season or unknown versions.
- Rule groups enforce internal consistency: squad position counts must equal the squad size, lineup bounds must be ordered and reachable, the starting XI plus bench must equal the squad, lineup maxima cannot exceed squad counts, saved transfers cannot fall below the free allowance, chip counts cannot be negative and a chip set must contain at least one chip.
- The verified 2026/27 values are exercised by the test suite: 15-player squad (2 GK / 5 DEF / 5 MID / 3 FWD), maximum 3 per club, 11-player starting XI with 1 GK / 3-5 DEF / 2-5 MID / 1-3 FWD, four-player bench, 1 free transfer with 5 saved and a -4 hit, 20 transfers per gameweek, two chip sets, and the verified scoring values.
- The domain does not hardcode live deadlines, chip windows or season-specific values. Rule sets are supplied by the caller, and gameweek/chip dates must be sourced from the official API.
- Tests were written before implementation. They initially failed at import because the season-rules module did not exist. Tests cover version validation, immutability of snapshots and nested values, history start, correction, overwrite/out-of-order conflicts, season isolation, exact historical resolution, unknown references, and invalid rule combinations.

### Unit 6 - Season-rules persistence contracts and snapshot metadata (CONTRACTS 5, 6; approved architecture decisions)

- `SeasonRulesSource` records the provider, endpoint, retrieval timestamp and optional payload version. Timestamps are timezone-aware and normalised to UTC.
- `SeasonRules` now preserves optional retrieval and validity metadata: source, effective-from, effective-until and a change summary. Effective timestamps are UTC-normalised, the period must be ordered, and change-summary entries must not be blank. Existing snapshots without metadata remain valid for compatibility.
- `SeasonRulesRepository` is an application port for one aggregate-style stream: exact lookup, latest version, append-next-version and ordered history. It does not commit transactions.
- `SeasonRulesValidationFailureRepository` records rejected retrievals with the season, source, reason, attempted version and optional payload fingerprint.
- `SeasonRulesUnitOfWork` is an explicit transaction port exposing the season-rules repositories. Application use cases control the boundary; commit persists and leaving without a commit or raising an exception rolls back.
- `InMemoryUnitOfWork` and its repositories implement the transaction contract by staging writes in a working state and exposing them only after commit.
- The approved repository and unit-of-work decisions are recorded: one repository per aggregate responsibility, repositories do not coordinate transactions, and application workflows own transaction boundaries.

Tests were written before implementation. They initially failed at import because the metadata types and application ports did not exist. Tests cover metadata validation and normalisation, immutability, backwards compatibility, exact and latest retrieval, append-only history, duplicate/out-of-order conflicts, season isolation, commit visibility, rollback on explicit rollback, missing commit and exceptions, and validation-failure auditing.

The API retrieval and polling workflow is not part of this unit. Live `bootstrap-static` data was verified, but several modelled rule fields are absent or ambiguous in that payload; the required mapping decision is recorded below.

### Unit 7 - Hybrid season-rule retrieval, validation and publication (approved hybrid decision)

- `RuleValueSource` records whether a rule field came from the official FPL API or the reviewed per-season supplement. `RuleFieldProvenance` carries that source for one field.
- `SeasonRules.provenance` stores a provenance entry for every rule field. Blank or duplicate fields and unknown sources are rejected, and provenance remains immutable with the snapshot.
- `rule_change_summary` compares two complete `SeasonRuleSet` values deterministically in rule-group and field-definition order, producing entries such as `scoring.assist: 3 -> 4`.
- `extract_api_rule_values` maps a supplied `bootstrap-static` payload to canonical `group.field` values. It performs no network access, validates section and field types, rejects boolean-as-integer values, and reports the exact missing or invalid path. It extracts 22 values that the live payload exposes unambiguously.
- `assemble_season_rules` treats the reviewed supplement as the complete rule set and the API as the authoritative cross-check. Every API value must agree with the supplement; unknown fields, malformed values and conflicts are rejected. Provenance marks each API-confirmed field as `OFFICIAL_FPL_API` and every remaining field as `VERIFIED_SUPPLEMENT`.
- `refresh_season_rules` publishes version 1 on the first valid retrieval, creates no version when the rules are unchanged, publishes the next version with a change summary for a meaningful change, and records a validation failure while preserving the last valid snapshot when retrieval is rejected. The workflow commits its own transaction boundary.
- The extractor was exercised against the captured live 2026/27 payload: 22 API values were extracted and all 60 rule fields received provenance.

Tests were written before implementation. They initially failed at import because the application workflow and provider modules did not exist. Tests cover API extraction, missing and malformed payload fields, type strictness, per-field provenance, conflict rejection, unknown fields, unchanged retrieval, meaningful publication, rejection auditing and snapshot preservation.

### Unit 8 - HTTP transport for `bootstrap-static` (approved HTTPX decision)

- `fpl.application.ports.http` defines the transport-neutral boundary: immutable `HttpRequest` (absolute http/https URL, positive response limit, frozen headers), immutable `HttpResponse` (100-599 status, byte body, frozen headers), an `HttpTransport` protocol and a distinct error hierarchy for connection, timeout, request and oversized-response failures.
- `TimeoutPolicy` configures separate connect, read, write and pool timeouts. The initial values are 5s, 10s, 10s and 5s: connecting and pool acquisition fail quickly, while a single large read gets more time. No phase may wait indefinitely.
- `RetryPolicy` configures 3 attempts, a 500ms base delay, an 8s exponential cap and 25% jitter. Only 408, 429, 500, 502, 503 and 504 responses are retried; other statuses are returned without retrying. Redirects and permanent client errors are not retried.
- `HttpxTransport` applies the four HTTPX timeouts, sends the descriptive `fpl-autonomous-system/0.1.0` User-Agent, checks both declared `Content-Length` and streamed body size before accepting a response, and translates HTTPX connection, timeout and request failures into the application error hierarchy. Oversized responses are never retried.
- Numeric and HTTP-date `Retry-After` values are honoured. Server-requested delays are bounded by a separate 60s safety ceiling so a realistic `Retry-After` is not discarded when the exponential cap is small, while a single response still cannot block a worker indefinitely.
- `build_user_agent` optionally adds a contact and rejects blank values or values containing control characters, preventing header injection. Bundle and fixture retrieval metadata is preserved on immutable result objects.
- `BootstrapStaticClient` requests `https://fantasy.premierleague.com/api/bootstrap-static/` with `Accept: application/json` and an 8 MiB default response limit. The captured 2026/27 payload is about 1.7 MiB, leaving a safety margin for growth. Empty, invalid-JSON and non-object responses are rejected; non-2xx statuses become `FplApiRetrievalError` carrying the status code; transport failures are wrapped with the original failure as their cause.
- `retrieve_rule_values` passes the retrieved payload to the unchanged `extract_api_rule_values`. The extractor still accepts only a mapping and the provider module imports no HTTPX, so transport and rule interpretation remain independent.
- The captured 2026/27 response lives at `tests/fixtures/fpl/bootstrap_static_2026_27.json` and is used with a controlled fake transport. Unit tests make no live network calls.
- The external controller sets `QC_PROTECTED_CHANGE_APPROVAL` for its protected-files gate. Because that variable is also read by `quality_control/protection.py`, it would otherwise disable the project's own tamper-detection tests during a controller run. With explicit human approval, `tests/conftest.py` now removes the variable only inside the pytest process. The controller process still receives the approval, the project's protection tests keep their original behaviour, and a dedicated regression test asserts that the flag is absent from the test process and that the isolation removes it.

Tests were written before implementation and initially failed at import because the HTTP port, policies, transport and bootstrap client did not exist. The 113 transport tests cover request/response validation, frozen headers, timeout and retry policy validation, exponential backoff, jitter, `Retry-After` handling, attempt limits, service-unavailable propagation, successful retrieval, correct payload delivery to the extractor, retrieval metadata, empty/invalid/non-object payloads, structural rejection, unexpected statuses, oversized declared and streamed responses, connection/connect-timeout/read-timeout failures, non-retryable request errors, transport failure translation, immutability and extractor independence from HTTPX. Two further tests verify the QC approval-flag isolation.

### Unit 9 - FPL API production runtime and isolated live check (approved HTTP client lifecycle decision)

- `FplApiRuntimeConfig` makes the deployment contact mandatory and validates it through the existing `build_user_agent`, so a blank or header-injecting contact cannot reach the wire. Timeout, retry and response-size policies default to the reviewed Unit 8 values and are type-checked.
- `FplApiRuntime` is an explicit context manager that creates one HTTPX client, builds a single `HttpxTransport` and `BootstrapStaticClient` on it, and closes the client on exit. Access outside the context fails fast, and entering twice fails rather than silently replacing the shared client.
- `HttpxTransport` accepts an optional contact and validates it once at construction. Existing callers still send the default application User-Agent.
- `tests/integration/test_fpl_api_live.py` is an opt-in live check gated by `FPL_LIVE_API_INTEGRATION=1` and `FPL_API_CONTACT`. Normal runs skip it, so the suite still makes no ordinary network calls. When enabled, it uses the real runtime to retrieve the official `bootstrap-static` payload and asserts that the unchanged extractor still returns the 22 unambiguous rule values.

The 14 runtime tests initially failed at import because `fpl.infrastructure.providers.fpl_api_runtime` did not exist. They cover default policy wiring, contact and response-limit validation, pre-entry failure, contact propagation, client closure, double-entry rejection, fixture extraction with retrieval metadata, and response-limit forwarding. The live integration check is skipped unless explicitly enabled.

### Unit 10 - Reviewed production 2026/27 season-rules supplement (approved bundle decision)

- `src/fpl/data/season_rules/2026_27.json` is the reviewed, versioned production supplement. It contains the complete `SeasonRuleSet` values, positive version `1`, timezone-aware retrieval time `2026-12-05T10:00:00Z`, reviewer identity, review note, and the two approved official sources: the FPL rules page and FAQ page.
- Every one of the 60 rule fields has exactly one evidence entry with its `value`, source id, a short quoted or paraphrased `evidence` string, and an explicit `derived` flag. Derived fields carry a `derivation` note describing the official basis; non-derived fields must not carry a derivation.
- The eight documented derivations are the position maxima for the starting XI (`lineup.defender_max`, `lineup.midfielder_max`, `lineup.forward_max`), the derived midfielder minimum, bench composition (`lineup.bench_size`, `lineup.bench_goalkeepers`, `lineup.bench_outfield`) and forward clean-sheet points (`scoring.clean_sheet_forward`).
- `load_season_rules_supplement` reads and validates a bundle: required metadata, positive integer version, timezone-aware timestamp, HTTPS source URLs, known fields only, no missing or unknown fields, non-blank evidence, boolean derived flag, and derivation presence/absence. Rule values are then constructed through `SeasonRuleSet`, so every existing domain invariant still applies.
- `load_2026_27_supplement` additionally rejects a bundle whose season is not `2026/27`.
- `DEFAULT_SUPPLEMENT_PATH` resolves to the packaged JSON resource, so the reviewed values live in one auditable data file rather than duplicated test or module constants. Live deadlines, chip windows and prices remain excluded because they must be read from the official API.
- The loader is infrastructure code, so the domain and application layers remain free of file, JSON and source-review concerns.

Tests were written before implementation and initially failed at import because the supplement loader module did not exist. The 30 tests cover the reviewed values matching the verified 2026/27 rules, review metadata, approved sources, one evidence entry per rule field, derived-field accounting, default-path loading, missing bundle, invalid JSON, non-object documents, each required metadata key, missing/unknown fields, unknown sources, blank evidence, non-boolean derived flags, derivation rules, wrong value types, non-positive version, naive timestamps, non-HTTPS URLs and season mismatch.

### Unit 11 - Live supplement publication path (approved hybrid workflow)

- `refresh_reviewed_season_rules` is the provider-level composition joining the reviewed bundle, the official API cross-check and the application publication workflow.
- It loads the packaged 2026/27 supplement by default, retrieves `bootstrap-static` rule values through an injected `BootstrapStaticClient`, records the retrieval as `SeasonRulesSource(provider="official-fpl-api", endpoint=<retrieved URL>, retrieved_at=<retrieval time>)`, and calls `refresh_season_rules`.
- The unit of work is supplied by the caller. The composition therefore works with the in-memory adapter today and with a production adapter later without choosing or embedding persistence technology.
- A conflicting API value rejects the retrieval through the existing assembly rules; the last valid snapshot is preserved and the failure is recorded by the application workflow. An unchanged retrieval creates no new version.
- Transport and payload failures propagate before any rule is assembled, so no snapshot or validation-failure record is written. Freshness and last-known-snapshot handling remain a separate, unapproved policy.
- Effective-from and effective-until timestamps are forwarded to the published snapshot.

Tests were written before implementation and initially failed at import because the composition module did not exist. The 8 tests cover first publication with the reviewed bundle, retrieval source metadata, the 22 API-confirmed and 38 supplement-only provenance split, unchanged re-retrieval, conflict rejection with failure recording and snapshot preservation, effective-period forwarding, and transport/payload failures that publish nothing.

### Unit 12 - Production SQLAlchemy persistence adapter (approved PostgreSQL/SQLAlchemy architecture)

- The approved architecture names PostgreSQL as the primary store and SQLAlchemy as the ORM, so the concrete adapter lives entirely in `src/fpl/infrastructure/database/`. The domain and application layers still depend only on `SeasonRulesRepository`, `SeasonRulesValidationFailureRepository` and `SeasonRulesUnitOfWork`; no SQLAlchemy type leaks into them.
- `models.py` defines infrastructure-only rows. A rules snapshot stores its five rule groups as one JSON document because a snapshot is always read and written whole, while provenance is relational so every field's source stays queryable and auditable. Validation failures are append-only rows with their source, reason, attempted version and payload fingerprint.
- `database.py` owns the engine and session factory. `SqlAlchemyDatabase.from_url` validates a non-blank URL and enables `pool_pre_ping`; `create_schema` exists only for tests and local workflows, not as a production migration strategy.
- `repositories.py` maps rows back to exact `SeasonRules`, `SeasonRulesSource`, `RuleFieldProvenance` and `SeasonRulesValidationFailure` values. `add` checks the next contiguous version inside the transaction and maps database integrity errors to `SeasonRulesVersionConflict`, so a duplicate or skipped version can never overwrite history.
- `unit_of_work.py` shares one session across both repositories, requires an explicit `commit()`, rolls back on an exception or on leaving the context without a commit, rejects a second entry, and rejects `commit`/`rollback` outside an active transaction. It therefore preserves the same transaction contract as the in-memory adapter.
- `alembic.ini`, `migrations/env.py` and `migrations/versions/0001_season_rules.py` create the three tables, the composite foreign key with `ON DELETE CASCADE`, the positive-version checks, the complete-or-absent source check and the effective-period check. The database URL is supplied by `sqlalchemy.url` or `FPL_DATABASE_URL` rather than committed.
- The reviewed bundle was published through the existing `refresh_reviewed_season_rules` path using this adapter: the first refresh creates version 1, an unchanged refresh creates no version, a conflicting API value rejects the retrieval and preserves the snapshot while recording the failure, and a transport failure writes nothing.

The approved dependencies are now declared in `pyproject.toml`: `sqlalchemy>=2.0,<3`, `psycopg[binary]>=3.2,<4` and `alembic>=1.14,<2`. `uv.lock` resolved SQLAlchemy 2.1.10, psycopg 3.3.9 and Alembic 1.20.1, and `pip-audit` reports no known vulnerabilities.

Tests were written before implementation and initially failed at import because the `fpl.infrastructure.database` package did not exist. The 27 new tests cover committed round-trips, complete metadata and provenance, absent optional metadata, change summaries, uncommitted invisibility, exception and explicit rollback, exact-version and latest retrieval, version ordering, duplicate and skipped versions, non-snapshot input, season isolation, validation-failure ordering and fields, commit/rollback outside a transaction, double entry, migration-created schema usability, and the four live-publication behaviours above.

### Unit 13 - Explicit data freshness policies (approved safety-first thresholds)

- `src/fpl/domain/freshness.py` defines `DataCategory` (`team-state`, `player-data`, `predictions`, `season-rules`), an immutable `FreshnessPolicy` mapping each required category to a positive maximum age, and a `FreshnessAssessment` carrying category, status, observed cutoff, age and maximum age.
- Freshness is measured from `DataSnapshot.data_cutoff`, as approved: a recently fetched copy of old information is still stale. A snapshot is confirmed only when its cutoff is within the maximum age and its recorded quality is not already `STALE` or `MISSING`.
- The boundary is inclusive: data exactly at the maximum age is still confirmed; one second older is stale. A missing snapshot and an explicit `None` are reported as `MISSING`.
- Freshness fails closed when it cannot be established: a naive current time or a data cutoff later than the current time raises `UnverifiableFreshness` instead of guessing. A policy with no categories, a non-category key, a non-`timedelta` age or a non-positive age is rejected as `InvalidFreshnessPolicy`.
- `src/fpl/application/freshness.py` records the approved operation profiles:
  - Execution: team state 5 minutes, player data 5 minutes, predictions 30 minutes, season rules 24 hours.
  - Optimisation: team state 15 minutes, player data 60 minutes, predictions 60 minutes, season rules 24 hours.
  - Historical analysis: 24 hours for every category.
- `require_fresh_data` checks every category required by the selected policy, treats a missing mapping entry as `MISSING`, ignores extra categories the operation does not require, and raises `UnsatisfiedFreshness` listing only the unusable categories. Callers must therefore stop the operation rather than silently downgrade stale information to current.
- No thresholds are hardcoded in the domain. The approved values live once in the application profiles; an operation needing different thresholds must construct an explicit policy. Scheduling triggers and polling remain a separate unit, so the approved 24-hour polling default is not implemented here.

Tests were written before implementation and initially failed at import because the freshness modules did not exist. The 36 tests cover category stability, policy validation and immutability, mapping copying, lookup errors, fresh/stale boundaries, absent and flagged-missing data, already-stale quality, future cutoffs, naive and non-UTC clocks, non-snapshot input, the exact approved thresholds for all three operation profiles, multi-category success, stale and missing refusal, execution-versus-optimisation strictness, extra-category tolerance, input immutability and the 24-hour analysis boundary.

### Unit 14 - Prediction application service (partial UC-006)

- `src/fpl/application/predictions.py` adds `create_prediction_run`. Because the model adapter's feature schema and artifact lifecycle are not approved yet, the workflow starts from predictions the model has already produced rather than inventing a model interface.
- A completed run now requires a `DataSnapshot`. Passing `None` raises `MissingPredictionSnapshot`, so the application layer closes the gap left by the aggregate's protected-test-compatible optional field.
- The run's snapshot is treated as the player-data source. Supporting categories required by an explicit `FreshnessPolicy` (for example season rules) are supplied separately; the workflow calls `require_fresh_data`, so stale, missing or unverifiable inputs stop generation before a run is built. No freshness threshold is invented or defaulted in the service.
- Predictions must cover exactly the eligible player seasons. Missing and unexpected player seasons are reported separately through `IncompletePredictionCoverage`; duplicate eligible identifiers require only one prediction. Malformed snapshots, snapshot categories, predictions and identifiers raise `InvalidPredictionGenerationInput`.
- The domain aggregate still validates the run's own invariants: a snapshot cutoff must match the run cutoff, every prediction must target the run's gameweek, duplicates are rejected and an empty run cannot be completed.
- Persistence is deliberately excluded: the prediction repository and its production schema are not approved. The workflow returns the immutable run and leaves storage to the caller. The model call itself remains blocked on the approved model input/output schema.

Tests were written before implementation and initially failed at import because the predictions application module did not exist. The 25 tests cover a complete fresh run, mandatory snapshot presence, stale and missing player data, missing and stale season rules, freshness-before-coverage ordering, exact coverage and both failure directions, duplicate eligible identifiers, empty runs, cutoff mismatch, wrong gameweek, future cutoffs, duplicate PLAYER_DATA input, input immutability, extra and stale extra categories, malformed mappings, categories and values, iterator input and policy type enforcement.

### Unit 15 - Opt-in PostgreSQL adapter integration test

- `tests/integration/test_postgresql_season_rules.py` exercises the production SQLAlchemy adapter against a real PostgreSQL database only when `FPL_POSTGRES_INTEGRATION=1` and `FPL_TEST_DATABASE_URL` are set. Ordinary runs skip all five tests, so the suite stays offline and credential-free.
- The module requires a PostgreSQL psycopg URL, applies the Alembic migrations to the isolated test database, and then verifies the migration-created schema, full snapshot round-trip with all 60 provenance rows, contiguous version enforcement, uncommitted invisibility, validation-failure audit persistence and publication of the reviewed bundle through the live sync path.
- Each test uses a unique season identifier and removes its rows afterwards.
- The module was executed against the provisioned Neon PostgreSQL 18.7 database on 2026-12-06. All five checks passed; the temporary rows were removed afterwards and the schema remained at the Alembic head.

### Unit 16 - Neon PostgreSQL connection configuration

- `src/fpl/infrastructure/database/configuration.py` adds `DatabaseConfiguration.from_environment`. It resolves a migration URL from `FPL_DATABASE_URL`, `DATABASE_URL_UNPOOLED` or `DATABASE_URL`, and a runtime URL from `FPL_DATABASE_POOLED_URL`, `DATABASE_URL_POOLED`, a pooled `DATABASE_URL`, or the migration URL as a fallback.
- URLs are normalised to SQLAlchemy's psycopg 3 driver (`postgresql+psycopg://`). Non-PostgreSQL schemes, unsupported PostgreSQL drivers, missing hosts or databases, and remote hosts without `sslmode=require`, `verify-ca` or `verify-full` are rejected with `DatabaseConfigurationError`. Loopback URLs may omit TLS for local development.
- Passwords and query parameters are preserved. The loader is read-only and never opens a connection; engine creation and pooling remain with `SqlAlchemyDatabase`.
- `migrations/env.py` now falls back to the configuration loader when `sqlalchemy.url` is blank, so `alembic upgrade head` reads the same environment variables while an explicit Alembic override still wins.
- Neon's documented split is honoured: schema migrations use the direct URL because they need a continuous session, while runtime queries use the pooled URL. Both were verified against the provisioned Neon database. Neon's pooler supports protocol-level prepared statements, so no driver-level workaround was introduced.

Tests were written before implementation and initially failed at import because the configuration module did not exist. The 21 tests cover project-variable precedence, Neon generic names, pooled and unpooled selection, driver normalisation, credential and query preservation, missing and blank values, non-PostgreSQL and unsupported drivers, missing host or database, remote TLS refusal and acceptance, loopback hosts including IPv6, environment immutability and Alembic offline SQL generation from `DATABASE_URL`.

### Unit 17 - Player price units and complete official gameweek statistics (ISSUE-006)

- `PlayerSeason.price` is now explicitly `Decimal` in millions of pounds (GBP m), quantised to one decimal place. The domain rejects non-`Decimal`, non-finite, non-positive, sub-GBP-0.1m and non-tenth values, and normalises accepted values to one decimal place. The same rules apply to every preserved price change.
- `price_from_api_now_cost` and `price_to_api_now_cost` convert exactly between the official integer `now_cost` tenths and `Decimal` GBP millions. Conversion never rounds, truncates or silently discards precision.
- `PlayerSeason` carries only the current market price. BR-015 purchase and selling prices remain owner-specific and belong to squad/team state.
- `PlayerGameweekStats` models the complete official `element-summary/{player_id}` `history` performance set: total_points, minutes_played, goals, assists, clean_sheets, goals_conceded, own_goals, penalties_saved, penalties_missed, yellow_cards, red_cards, saves, bonus, bps, influence, creativity, threat, ict_index, starts, expected_goals, expected_assists, expected_goal_involvements, expected_goals_conceded and defensive_contribution. The five pre-existing fields keep their names, and omitted new fields default to zero so published construction remains valid.
- Validation matches official meaning: non-negative integer counts, integer total_points and bps that may be negative, non-negative expected-value decimals, and finite ICT decimals that may be negative. Booleans and floats are rejected for integer fields.
- The canonical statistics source (`element-summary/{player_id}` `history`), the double-gameweek aggregation rule and every API-to-domain field mapping are recorded in `docs/DECISIONS/001-player-price-units-and-stat-set.md`. Retrieval provenance remains with `DataSnapshot`; no per-row provenance fields were added.
- ISSUE-006 did not itself add an element-summary retrieval or ingestion adapter; that adapter is recorded in Unit 18. Persistence of these statistics remains out of scope.

Tests were written before implementation. The price test module initially failed to collect because the conversion helpers did not exist; the statistics module collected but produced 56 failures because the official fields were absent and boolean counts were accepted. The 102 new parametrised test cases cover exact API/domain conversion, one-decimal normalisation, invalid price types and values, price-change rejection without mutation, the complete field set, compatibility defaults, all official values, count/integer/decimal validation and signed score/ICT values. The existing `PlayerSeason` and `PlayerGameweekStats` tests were unchanged and still pass.

### Unit 18 - Official element-summary history ingestion (ISSUE-010)

- `src/fpl/infrastructure/providers/element_summary.py` adds a transport-neutral `ElementSummaryClient` for `element-summary/{player_id}` and a payload-only `extract_player_gameweek_stats` extractor, following the existing `fpl_api.py` split and reusing its API error types.
- The client validates the positive integer player identifier before any request, applies the response-size limit, translates transport failures and non-2xx responses, parses JSON and returns an immutable result with the source URL and retrieval timestamp.
- The extractor implements every ADR 001 mapping: official `round` to a supplied `gameweek_id`, `minutes` to `minutes_played`, all count fields, signed `total_points` and `bps`, and official decimal strings converted exactly to `Decimal` for ICT and expected-value fields, including `defensive_contribution`.
- Records sharing `(player_season_id, gameweek_id)` are summed into one `PlayerGameweekStats`; one identity is generated per aggregated record in first-appearance order. Each raw record is domain-validated before aggregation, so an invalid value cannot be hidden by a later offsetting record.
- Missing, wrong-typed and non-finite values are rejected with the exact `payload.history[index].field` path. Domain-invalid values are wrapped in `FplApiPayloadError` with the same path and the `InvalidPlayerGameweekStats` cause.
- Unit tests use a captured `element-summary/124` fixture and `FakeHttpTransport`, so ordinary runs are offline. A live check is included but skipped unless `FPL_LIVE_API_INTEGRATION=1` and `FPL_API_CONTACT` are set.

Tests were written first and initially failed to collect because the module did not exist. The 119 new test cases cover retrieval, status and transport failures, payload parsing, player-id validation, every field mapping, exact decimal conversion, double-gameweek aggregation and ordering, exact payload paths, domain-failure propagation and the absence of per-row provenance fields. Persistence and `DataSnapshot` construction remain out of scope.

### Unit 19 - XGBoost prediction-model port and adapter (ISSUE-001)

- The approved contract is recorded in `docs/DECISIONS/003-prediction-model-adapter-contract.md` (round-1 answers Q1-Q8, round-2 Q9, round-3 Q10).
- `src/fpl/application/ports/prediction_model.py` defines the application boundary: a `PredictionModel` protocol (`model_version`, `feature_names`, `predict`), immutable `PredictionRequest`/`PlayerSeasonFeatureRow` inputs, an immutable `PredictionResult` output and an explicit error hierarchy (`ModelArtifactUnavailable`, `InvalidModelArtifact`, `FeatureSchemaMismatch`, `InvalidPredictionFeatures`, `InferenceFailure`, `InvalidModelOutput`).
- Request validation rejects blank/duplicate/empty feature names, non-UUID identifiers, boolean, non-numeric, non-finite and non-float32-representable values, rows whose value count differs from the declared names, and duplicate player seasons. An empty batch remains valid at the port; `create_prediction_run` still rejects an empty completed run.
- `src/fpl/infrastructure/prediction/xgboost_model.py` is the only module that imports XGBoost. It reads `FPL_PREDICTION_MODEL_PATH` (no fallback), loads the artifact once, derives `ModelVersion` as `xgboost-sha256:<first 12 hex>` of the file's SHA-256 and exposes the artifact's ordered feature names.
- Loading rejects missing/unreadable paths as `ModelArtifactUnavailable`, and corrupt, empty, featureless, duplicate-named or feature-count-inconsistent artifacts as `InvalidModelArtifact`. An empty payload is rejected before XGBoost sees it because XGBoost 3.2 aborts the process on an empty bytearray.
- Inference requires the supplied feature names to equal the artifact's names exactly, including order. Output is returned raw and unrounded; negative and fractional values are preserved, non-finite values and a wrong prediction count raise `InvalidModelOutput`, and runtime errors become `InferenceFailure` with the original cause.
- Feature assembly, eligible-player selection, club mapping, `index=0` population and `was_home` resolution remain in issue 020. The adapter consumes a complete caller-supplied 170-value matrix and delegates no feature derivation.

Tests were written first; both new modules initially failed at collection with `ModuleNotFoundError: No module named 'fpl.application.ports.prediction_model'`. The 47 new tests cover the port contract and validation, the no-XGBoost-import rule for application/domain source, environment configuration, version derivation, artifact exposure, missing/corrupt/empty/featureless artifacts, exact schema and order matching, raw unrounded output, determinism, empty batches, invalid values and translated inference/output failures.

### Unit 20 - Bootstrap-static football-data ingestion (ISSUE-017)

- ADR 005 records the accepted scope: `bootstrap-static` only, caller-supplied season, identity resolution behind a port, one snapshot per retrieved payload, and no mapping of availability/news fields.
- `src/fpl/application/ports/identity.py` adds `IdentityEntityType` and the `IdentityResolver` port. Season-scoped entity types (`PLAYER_SEASON`, `GAMEWEEK`) also receive the supplied season because provider identifiers repeat per season.
- `src/fpl/infrastructure/providers/bootstrap_data.py` adds `extract_bootstrap_football_data` (payload only, never HTTP) and `ingest_bootstrap_football_data` (one retrieval through `BootstrapStaticClient`). It maps `teams` to `Club`, `element_types`/`elements` to `Player`/`PlayerSeason`, and `events` to `Gameweek`.
- Validation completes before identity resolution, so malformed payloads create no identities. Errors carry exact `payload.<section>[<index>].<field>` paths; duplicate identifiers, unknown club/element-type references, blank names, non-positive identifiers/prices and naive deadlines are rejected without inventing values.
- The single `DataSnapshot` uses provider `official-fpl-api`; the caller supplies `dataset_version` (the content-hash scheme is undecided) and may supply cutoff, quality and snapshot identity. The default cutoff is the retrieval time. The result is compatible with `require_fresh_data`.
- Tests use a synthetic payload for exact mapping/validation and the captured 2026/27 payload for counts and cross-consistency; the live check is opt-in via `FPL_LIVE_API_INTEGRATION=1` and `FPL_API_CONTACT`.
- Verification limitation: this session could not execute shell commands (no command-exec tool available; shell automation fails with `EPERM` and the code runtime cannot access the filesystem). Red phase and green pytest/ruff/pyright were not executed and await the driver/gate.


## Verified complete

- Validation runner with explicit failures for missing commands, timeouts and non-zero exits.
- Configured gates for compilation, Pyright, pytest, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, lockfile consistency and protected-file checks.
- Structured diagnostics with scanner metadata extraction and common-secret redaction.
- Three-attempt remediation counter with HMAC-signed persistent state support.
- Human-escalation report generation.
- Protected-file checks, including modified/deleted existing tests; new test files can be added without changing existing assertions.
- HTTPX-based HTTP transport with explicit timeout, retry, jitter, response-size and User-Agent policies.
- `bootstrap-static` client that retrieves, validates and parses the official payload and feeds the existing rule extractor.
- Production FPL API runtime that owns, shares and closes the HTTPX client and requires an honest deployment contact.
- Reviewed, versioned 2026/27 season-rules supplement with per-field official evidence and an infrastructure loader.
- Live publication path that retrieves API rule values, cross-checks the reviewed bundle and publishes through the unit-of-work port.
- SQLAlchemy/PostgreSQL persistence adapter with an Alembic migration for season-rules versions, provenance and validation-failure audit rows.
- Environment-driven PostgreSQL configuration that separates the direct migration URL from the pooled runtime URL, normalises the psycopg 3 driver and rejects insecure remote connections.
- Explicit freshness policy with approved safety-first thresholds for execution, optimisation and historical analysis, failing closed on stale, missing or unverifiable data.
- Prediction application service that requires data provenance, enforces an explicit freshness policy and validates exact eligible-player coverage before returning an immutable run.
- Prediction-run persistence (issue 002): append-only PredictionRunRepository + separate PredictionRunUnitOfWork ports, store_prediction_run workflow, in-memory and SQLAlchemy adapters, Alembic 0002 migration (prediction_runs + player_predictions), SQLite-tested; opt-in PostgreSQL integration test added (not run).
- Explicit player price unit (`Decimal` GBP millions, one decimal place), fail-closed official API conversion and the complete official per-gameweek statistic set.
- Offline-testable `element-summary/{player_id}` history adapter that maps and aggregates official records into `PlayerGameweekStats`, with exact payload-path errors and an opt-in live check.
- XGBoost prediction-model application port plus the sole infrastructure adapter that loads the approved artifact, validates the exact 170-feature schema and returns raw unrounded per-player-season predictions (issue 001; feature assembly still outstanding).
- Opt-in live integration check against the official endpoint, skipped by default so ordinary tests remain offline.
- PostgreSQL adapter integration test covering migration, persistence, versioning, audit and live publication, executed against the provisioned Neon database; it remains opt-in so ordinary runs stay credential-free.
- CLI validation entry point at `python -m scripts.validate`.
- GitHub Actions workflow, Dependabot configuration and local Semgrep/Gitleaks configuration.
- Separate external controller package is supplied alongside this project archive. It must be extracted outside the coding agent's writable workspace.

## Verification evidence

- Project test suite: 505 passed, 1 skipped with the five PostgreSQL checks enabled against Neon; 500 passed, 6 skipped with the default offline configuration (the live FPL check and five PostgreSQL checks).
- ISSUE-006 run: 602 passed, 6 skipped with the default offline configuration. The 102 new price/statistics test cases passed; `ruff check .`, `ruff format --check .`, Pyright (0 errors, 0 warnings) and `python -m compileall -q src tests` also passed.
- ISSUE-010 run: 721 passed, 7 skipped with the default offline configuration (the additional skip is the opt-in element-summary live check). The 119 new adapter test cases passed; `ruff check .`, `ruff format --check .`, Pyright (0 errors, 0 warnings) and `python -m compileall -q src tests` also passed.
- ISSUE-001 run: 787 passed, 10 skipped with the default offline configuration; the 47 new port/adapter tests passed after the red phase. `compileall`, `ruff check` and `ruff format --check` on the four touched files, `semgrep`, `uv lock --check` and the protected-files check passed. Pyright could not be executed in this sandbox because neither the `pyright`/`basedpyright` executable nor package-index access is available; this is an environment limitation, not an observed type error.
- ISSUE-017 run: the verification commands were **not executed** in this session because no command-execution tool is available (shell automation fails with `EPERM`; the code runtime cannot access the filesystem). The new mapping/validation and workflow tests plus the opt-in live check were added, but pytest, ruff and pyright must be run by the driver/gate; no pass is claimed here.
- External controller tests: 9 passed.
- Application domain tests: 13 accounts tests, 19 prediction tests, 100 football-data tests (50 identity/relationship, 29 season-rules, 12 season-rules metadata and 9 season-rules provenance) and 8 snapshot-provenance tests.
- Persistence-contract tests: 16 in-memory repository and unit-of-work tests.
- SQLAlchemy persistence tests: 22 repository/unit-of-work, 4 live-publication and 1 Alembic migration test (27 total).
- Freshness-policy tests: 20 domain policy/assessment tests and 16 application profile/guard tests (36 total).
- Prediction application tests: 25 (snapshot presence, freshness, coverage and input validation).
- Database configuration tests: 21 (environment precedence, URL normalisation, validation and Alembic fallback).
- PostgreSQL adapter integration tests: 5, executed against Neon PostgreSQL 18.7 and passed. They still skip by default unless `FPL_POSTGRES_INTEGRATION=1` and `FPL_TEST_DATABASE_URL` are supplied.
- Season-rules application tests: 20 assembly and refresh tests.
- FPL API payload-adapter tests: 11 extraction tests.
- HTTP transport tests: 113 (20 contract, 52 policy, 17 HTTPX transport and 24 bootstrap-client tests).
- FPL API runtime tests: 14; opt-in live integration check: 1, skipped by default.
- Season-rules supplement tests: 30.
- Season-rules publication-path tests: 8.
- QC environment isolation tests: 2.
- External controller run `300e62e8-4872-4850-8581-9cee42a1f535`: 11 of 12 gates passed. `compileall`, `pyright`, `pytest`, `security-tests`, `ruff`, `ruff-format`, `bandit`, `semgrep`, `gitleaks`, `pip-audit` and `uv-lock-check` passed. The `protected-files` gate correctly blocked the change because the approved HTTPX dependency modified the protected files `pyproject.toml` and `uv.lock`; external human approval for those protected changes had not yet been recorded through `QC_PROTECTED_CHANGE_APPROVAL`.
- External controller run `f648692c-6a44-4682-a9d3-47f4821d4ee9`: 11 of 12 gates passed with the approval flag set. The `protected-files` gate passed, but the flag leaked into the pytest process and caused four project tamper-detection tests to fail. This exposed the need for the scoped `tests/conftest.py` isolation described above.
- External controller run `f0f71af3-44da-4387-a61a-c8a1c68ae638`: passed all 12 gates. The controller received the human approval for `pyproject.toml` and `uv.lock`, the protected-files gate accepted only those approved changes, and the isolated pytest process still executed the original tamper-detection tests.
- External controller run `f315dbd4-7d4a-436c-bfd5-bf7b0113c39b`: passed all 12 gates after adding the FPL API runtime and opt-in live check. `compileall`, Pyright (0 errors, 0 warnings), pytest (353 passed, 1 skipped), security tests (3 passed), Ruff lint/format, Bandit, Semgrep (0 findings), Gitleaks, pip-audit, `uv lock --check` and the protected-files gate all passed.
- External controller run `ecc01c30-813d-46e8-8a8f-814d46e2f323`: passed all 12 gates after adding the reviewed 2026/27 supplement bundle and loader. `compileall`, Pyright (0 errors, 0 warnings), pytest (383 passed, 1 skipped), security tests, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, `uv lock --check` and the protected-files gate all passed; diagnostics were empty.
- External controller run `ed6fc842-96e6-4a39-8254-31697b2b1b63`: passed all 12 gates after adding the live supplement publication path. `compileall`, Pyright (0 errors, 0 warnings), pytest (391 passed, 1 skipped), security tests, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, `uv lock --check` and the protected-files gate all passed; diagnostics were empty.
- External controller run `b73d61e2-5bec-4b57-977d-3ae935c6cc52`: passed all 12 gates after adding the SQLAlchemy/PostgreSQL persistence adapter and the approved SQLAlchemy, psycopg and Alembic dependencies. `compileall`, Pyright (0 errors, 0 warnings), pytest (418 passed, 1 skipped), security tests, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, `uv lock --check` and the protected-files gate all passed; diagnostics were empty.
- External controller run `afe8d7cc-c146-4cb8-9168-7fa7bce782dd`: passed all 12 gates after adding the approved freshness policies. `compileall`, Pyright (0 errors, 0 warnings), pytest (454 passed, 1 skipped), security tests, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, `uv lock --check` and the protected-files gate all passed; diagnostics were empty.
- External controller run `4365c481-d982-4c57-b3c0-e584087768fd`: passed all 12 gates after adding the prediction application service and the opt-in PostgreSQL integration test. `compileall`, Pyright (0 errors, 0 warnings), pytest (479 passed, 6 skipped), security tests, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, `uv lock --check` and the protected-files gate all passed; diagnostics were empty. The six skips are the off-by-default live FPL check and the five PostgreSQL checks awaiting credentials.
- External controller run `85ef915b-7ab1-40b8-a732-79cfc4e3a5f9`: passed all 12 gates after adding the Neon database configuration and running the PostgreSQL integration checks against the provisioned Neon database. `compileall`, Pyright (0 errors, 0 warnings), pytest (505 passed, 1 skipped), security tests, Ruff lint/format, Bandit, Semgrep, Gitleaks, pip-audit, `uv lock --check` and the protected-files gate all passed; diagnostics were empty. The only skip was the off-by-default live FPL check.
- Neon connectivity evidence: the direct migration URL and the pooled runtime URL both connected to PostgreSQL 18.7. The migrated schema contained `alembic_version`, `season_rules`, `season_rules_provenance` and `season_rules_validation_failures`. The integration tests removed their temporary season rows, leaving zero `season_rules` and zero validation-failure rows.
- Python compileall: passed.
- Pyright: 0 errors, 0 warnings.
- Ruff lint and format: passed.
- Bandit: passed.
- Semgrep: 0 findings.
- Gitleaks: no leaks found.
- Protected-file check: passed.
- `uv lock --check`: passed.
- Configuration files parsed successfully.

All configured local quality gates now run successfully in this environment. The protected-files gate remains effective: the unapproved run `300e62e8-4872-4850-8581-9cee42a1f535` correctly blocked the dependency change, while the approved runs `f0f71af3-44da-4387-a61a-c8a1c68ae638` and `f315dbd4-7d4a-436c-bfd5-bf7b0113c39b` passed all 12 gates with the tamper-detection tests still active.

## Limitations and required setup

- Application implementation currently contains the accounts, prediction, football-data, provenance and versioned season-rules domain models, the season-rules ports, API-payload mapping, hybrid assembly and refresh workflow, the freshness policies, the prediction assembly service, the HTTP transport, `bootstrap-static` client, FPL API runtime, an in-memory persistence adapter, a SQLAlchemy/PostgreSQL persistence adapter for season rules, and environment-driven PostgreSQL configuration. Team-state models, authentication adapters, API routes and execution logic do not exist yet. Application-level authentication, authorization, SQL-injection, rate-limit and FPL execution-security tests must be added with those components.
- The season-rules repository and unit-of-work contracts are implemented against both in-memory storage and SQLAlchemy. The SQLAlchemy adapter and its Alembic migration are tested on in-memory SQLite for ordinary runs, and they were exercised against the provisioned Neon PostgreSQL 18.7 database through the opt-in integration module. The Neon schema is at the Alembic head. Ordinary runs still skip the PostgreSQL checks unless `FPL_POSTGRES_INTEGRATION=1` and `FPL_TEST_DATABASE_URL` are supplied.
- The reviewed 2026/27 rule values now live in the packaged supplement `src/fpl/data/season_rules/2026_27.json` and are validated by the infrastructure loader. The live publication path can retrieve the API cross-check and publish the bundle through either the in-memory or SQLAlchemy unit of work. Publication was verified against Neon with a temporary season identifier; the rows were removed after the test, so a production season identifier must be approved before seeding production data.
- Neon deployment currently provides environment-driven database configuration and a migrated schema only. There is no application entry point, runtime process or seed data yet. The runtime connection uses the pooled URL and the migration connection uses the direct URL, matching Neon's session requirements.
- The Neon connection strings are credentials. They must be supplied through environment variables or a deployment secret store and must never be committed. Python does not load the Neon CLI's `.env.local` automatically in this project; export the variables in the process environment or use a process manager. The supplied pooled URL was truncated at `channel_binding=`; the verified run used `channel_binding=require`.
- The Neon pooler hostname did not resolve immediately after provisioning. The first pooled connection failed and an immediate retry succeeded. `SqlAlchemyDatabase` already enables `pool_pre_ping`, and deployment should still tolerate a transient connection failure during startup.
- The runtime now owns the HTTPX client lifecycle, but there is still no cache, scheduled polling, retry telemetry or production deployment entry point. The opt-in live check is not part of ordinary runs. The initial timeout, retry, jitter and size values are documented engineering defaults chosen under the approved policy, not values measured against sustained provider behaviour.
- The application has no approved production contact identity for the User-Agent yet. The runtime makes a contact mandatory and `build_user_agent` rejects injection, but the actual value must be supplied by deployment configuration.
- Chip windows and gameweek deadlines are not part of a fixed rules snapshot and are not hardcoded. They must be read from live API/gameweek data when the scheduling components are built.
- The official `bootstrap-static` endpoint was verified live for 2026/27. It exposes the chip windows, gameweek deadlines, squad/lineup sizes, transfer cap and most scoring values, but not every rule represented by `SeasonRuleSet`. The 22 unambiguously exposed values are mapped; the remainder require the reviewed supplement.
- The approved freshness thresholds are implemented and the prediction application service calls the guard. Optimisation and execution use cases do not exist yet, so they do not call it. Prediction persistence exists, but scheduled polling, gameweek-transition triggers and the model-to-run orchestration are still not implemented.
- A `PredictionRun` can still be constructed without a `DataSnapshot` because the existing published aggregate tests use that constructor. Production assembly through `create_prediction_run` now rejects a missing snapshot, but the aggregate itself remains permissive until those protected tests are explicitly revised.
- The XGBoost prediction-model port and adapter exist (issue 001), but `xgboost` is still undeclared in the protected `pyproject.toml`/`uv.lock`; the human-approved dependency edit (Q9/Q10) was not applied before this run and package-index access is unavailable, so the provisioned environment supplies `xgboost==3.2.0`. Feature assembly, eligible-player selection, club mapping, `index=0` population and `was_home` resolution remain unimplemented (issue 020), and the original feature-engineering definition required by Q1 A is still outstanding.
- Fixture results and fixture-difficulty values are not modelled yet; their representation is not specified in the reviewed documents. Bootstrap fixture ingestion is deferred to follow-up issue 047 until issue 003 resolves it.
- Bonus-point (BPS) accumulation and award are not part of the season-rules snapshot. Penalty-save BPS stacking and the red-card BPS/yellow-card interaction remain unverified and must be validated against real matches before implementation.
- `PlayerSeason.price` is defined as `Decimal` GBP millions at one decimal place and has exact API conversion helpers. No persistence schema exists yet; any future schema must store the price as an exact decimal and must not widen it to a binary float.
- `PlayerGameweekStats` models the complete official `element-summary` history performance set, and the offline-testable retrieval/mapping adapter now exists. Aggregated records are returned to the caller; persistence, `DataSnapshot` construction and the orchestration that resolves player-season and gameweek identities remain unimplemented. New fields still default to zero for compatibility, so any other ingestion path must populate them explicitly.
- Bootstrap-static ingestion now produces `Club`, `Player`, `PlayerSeason` and `Gameweek` records with a `DataSnapshot`, but identity stability is limited to the lifetime of the supplied `IdentityResolver`. A persistence-backed resolver remains part of issue 019. Player availability/news (`status`, `chance_of_playing_*`, `news`, `news_added`) is deliberately unmapped pending issue 018.
- `requirements-qc.txt` defines the quality-tool dependencies separately from application dependencies. The existing `uv.lock` remains consistent, but the tool requirements are not yet fully hash-locked. Regenerate a fully resolved tool lock when package-index access is available.
- Semgrep 1.188.0 pins `mcp==1.29.0` and `wcmatch~=8.3`, which carry known vulnerabilities. `uv.toml` applies temporary `override-dependencies` for `mcp>=1.30.0,<2` and `wcmatch>=11.2,<12`; remove the overrides once Semgrep permits the fixed versions. Verified with `mcp 1.30.0`, `wcmatch 11.2`, a clean `pip-audit` run and a passing Semgrep scan.
- Install the quality tools and Gitleaks before expecting the complete local validation run to pass.
- Extract `FPL_QC_CONTROLLER` outside the project and restrict its state directory with OS permissions. HMAC signing detects tampering but does not prevent deletion or rollback if the coding agent can access the state directory.
- Configure the GitHub Environment `protected-change-approval` with required reviewers.
- Configure branch protection to require pull requests, human review, and the `quality` status check; prevent direct pushes and bypass by the coding agent.
- Enable Dependabot and verify its first update run.

## Pending architectural decisions

The identity, club, gameweek-deadline, uniqueness, SeasonRules versioning, prediction-provenance, PlayerPrediction identity and data-quality decisions have been approved and are recorded in the implemented units. The following remain unresolved:

- Official rule values for any additional supported season. The 2026/27 values are reviewed and packaged; any future season must be researched and verified rather than inferred by copying them.
- Production per-season supplement lifecycle. The 2026/27 bundle format, sources and derivations are approved and implemented, and the reviewed bundle can be published through the SQLAlchemy adapter, but there is no process yet for reviewing and versioning a future season bundle.
- Rule fields the API does not expose remain supplement-only: goals-conceded and saves denominators, defensive-contribution thresholds/cap, captain/Triple Captain multipliers, transfer-hit cost, free-transfer allowance and saved maximum, unlimited pre-deadline transfers, one-chip-per-gameweek, non-consecutive Free Hit, red-card/yellow-card interaction, exact bench composition and temporary over-limit behaviour. Each is now recorded with official evidence in the reviewed 2026/27 bundle and must be re-verified for any later season.
- Dataset content-hash algorithm and provider identifier format. `DataSnapshot` stores a supplied version or hash string without prescribing either.
- Scheduled polling and gameweek-transition triggers. The safety-first freshness thresholds and the 24-hour default polling interval are approved; the scheduler, job-queue technology and transition-detection details remain unresolved.
- Fixture result and difficulty representation.
- Prediction model feature-engineering specification. The adapter contract, input/output schema and artifact lifecycle are approved and recorded in ADR 003; the original training/feature-engineering definition (windows, EWM, per-90 and short-history behaviour) required by answer Q1 A is still needed before issue 020 can assemble features.
- Prediction persistence contract and schema, including completed-run storage and retrieval for reuse. (Partially implemented by issue 002: append-only PredictionRunRepository + PredictionRunUnitOfWork ports, store_prediction_run workflow, SQLAlchemy/in-memory adapters, Alembic 0002 migration, SQLite/PG-pattern tests; run-validity/selection policy and cross-aggregate UoW remain unresolved.)
- Production database schema for aggregates other than `SeasonRules`. PostgreSQL and SQLAlchemy are approved, and the season-rules adapter, provenance tables, audit-failure table and Alembic migration now exist; the remaining aggregate schemas are not designed yet.
- Authentication flow and account-specific repository method signatures for account application services.
- Production User-Agent contact identity. The runtime requires and validates a contact, but no approved deployment contact value exists yet.

## Next steps

1. Keep the Neon URLs in the deployment environment, never in git, and rotate the credential that was shared in plain text during setup. Approve a production season identifier and publish the reviewed 2026/27 rules under it.
2. Re-run the opt-in PostgreSQL integration test after any schema change by supplying `FPL_POSTGRES_INTEGRATION=1` and `FPL_TEST_DATABASE_URL`.
3. Implement the approved 24-hour polling and gameweek-transition triggers once the scheduler/job-queue decision is resolved; wire the freshness guard into optimisation and execution as those use cases are built.
4. Build feature assembly (issue 020) against the approved adapter contract and the original feature-engineering definition, add the still-pending `xgboost` declaration to `pyproject.toml`/`uv.lock`, then orchestrate model predictions into completed runs and persist them for optimisation.
5. Implement fixture results and difficulty representation after their representation is approved, then fixture ingestion via follow-up issue 047.
6. Resolve the authentication flow and account-specific repository signatures before implementing account application services.
7. Build persistence and the identity/orchestration layer for `PlayerGameweekStats` now that issue 010's retrieval and mapping adapter exists; decide when to run it as part of scheduled polling. The same persistence work should provide a storage-backed `IdentityResolver` for issue 017's ingestion.

## Roadmap

- docs/ROADMAP.md (2026-12-06, issue 011) maps every USE_CASES.md use case and every capability named in ARCHITECTURE.md/AGENTS.md to implemented/partial/missing with evidence. It also lists proposed follow-up issues (012-046) for the gaps; existing open issues 001-005 and 007-009 remain canonical and were not duplicated. Use it to pick the next approved, decision-unblocked increment.

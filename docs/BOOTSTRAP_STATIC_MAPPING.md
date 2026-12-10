# Bootstrap-static endpoint and field mapping

This document records how the official `bootstrap-static` payload is mapped into
football-data domain records by
`src/fpl/infrastructure/providers/bootstrap_data.py`. It is limited to the
approved scope of issue 017 and ADR 005.

Source endpoint: `https://fantasy.premierleague.com/api/bootstrap-static/`
(one retrieval per ingestion; never retrieved by domain or application code).

## Entities and fields

| Source | Target | Mapping |
|---|---|---|
| `teams[].id` | `Club.external_ids["fpl"]` | Decimal string of the provider identifier |
| `teams[].name` | `Club.name` | Non-blank string, preserved as supplied |
| `elements[].id` | `Player.external_ids["fpl"]` | Decimal string of the provider identifier |
| `elements[].web_name` | `Player.name` | Non-blank string, preserved as supplied |
| `elements[].id` + season | `PlayerSeason.id` | Identity resolved per season through `IdentityResolver` |
| `elements[].team` | `PlayerSeason.club_id` | Resolved `Club` identity; unknown clubs are rejected |
| `elements[].element_type` | `PlayerSeason.position` | Resolved through `element_types[].singular_name_short` |
| `elements[].now_cost` | `PlayerSeason.price` | `price_from_api_now_cost` (tenths of a million to `Decimal` GBP millions, ADR 001) |
| `element_types[].singular_name_short` | `Position` | `GKP` -> goalkeeper, `DEF` -> defender, `MID` -> midfielder, `FWD` -> forward |
| `events[].id` | `Gameweek.number` | Positive integer, preserved |
| `events[].id` + season | `Gameweek.id` | Identity resolved per season through `IdentityResolver` |
| `events[].deadline_time` | `Gameweek.deadline` | ISO-8601 parsed and normalised to UTC; naive values are rejected |

`Club` and `Player` identities are not season-scoped. `PlayerSeason` and
`Gameweek` identities are season-scoped because provider identifiers such as
event numbers repeat across seasons.

## Season and provenance

- The caller supplies the existing `Season`; the payload never supplies the
  internal season identity (ADR 005 Q2).
- The caller supplies `dataset_version`. The adapter does not compute a content
  hash, because that algorithm is still undecided.
- One `DataSnapshot` describes the single retrieved payload. Its provider is
  `official-fpl-api`, its retrieval timestamp comes from the reviewed client,
  and its `data_cutoff` defaults to the retrieval time. A caller may supply an
  explicit cutoff, quality and snapshot identity.
- The snapshot is an ordinary `DataSnapshot`, so it is compatible with the
  existing freshness guard (`require_fresh_data`).

## Validation

Validation completes before any identity is resolved, so a malformed payload
never creates partial identities. Rejections use the exact
`payload.<section>[<index>].<field>` path.

- The payload must be a mapping, and `teams`, `element_types`, `elements` and
  `events` must each be present and be lists of mappings.
- Required fields are checked for presence and type. Identifiers must be
  positive integers; names must be non-blank strings; `now_cost` must be a
  positive integer; `deadline_time` must be an ISO-8601 timestamp with a
  timezone.
- Duplicate provider identifiers within a section are rejected.
- An element that references an unknown club or element type is rejected.
- No missing value is defaulted or fabricated.

## Unmapped and deferred fields

- Player availability and news: `status`, `chance_of_playing_this_round`,
  `chance_of_playing_next_round`, `news`, `news_added`. Not mapped here;
  deferred to issue 018 (ADR 005 Q5).
- Fixtures and `/fixtures/` retrieval: deferred to issue 047 after issue 003
  resolves fixture result and difficulty representation (ADR 005 Q1).
- Fixture difficulty and results are not represented by the current `Fixture`
  domain entity.
- Other bootstrap sections and fields are intentionally ignored by this
  adapter, including `chips`, `game_config` (consumed by the separate
  season-rules extractor), element fields such as `first_name`, `second_name`,
  `team_code`, `code`, `photo`, `squad_number` and all statistics/availability
  fields not listed above.
- `element-summary` history remains the responsibility of the existing
  `element_summary.py` adapter (issue 010).

## Live check

`tests/integration/test_fpl_bootstrap_data_live.py` performs an opt-in smoke
check against the live endpoint. It is skipped unless
`FPL_LIVE_API_INTEGRATION=1` and `FPL_API_CONTACT` are supplied, so ordinary
runs stay offline.

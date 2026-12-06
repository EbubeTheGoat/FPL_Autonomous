# ADR 001: PlayerSeason price units and the official player-statistic set

## Status

Accepted

Approved by the human answers to issue `006-player-price-units-and-stat-set` on 2026-12-06
(round 1, questions Q1-Q6).

## Context

Two football-data domain details were undocumented:

- `PlayerSeason.price` was a `Decimal` with no stated unit or precision, so squad-value and budget
  calculations could not safely convert it to or from the official FPL API representation.
- `PlayerGameweekStats` stored only minutes, goals, assists, expected goals and expected assists,
  so the modelled set was incomplete and its official provenance was unrecorded.

The decisions affect how later persistence and budget calculations interpret stored values, so the
human approved the unit, precision, conversion behaviour and statistic set before code was written.

## Decision

### Price unit and representation

`PlayerSeason.price` remains a `Decimal` and represents **millions of pounds (GBP m)**, quantised to
exactly one decimal place. `Decimal("7.5")` therefore means GBP 7.5 million.

The public field type does not change. The domain enforces that a stored price is positive, finite
and an exact multiple of 0.1. Prices are normalised to a one-decimal representation.

`PlayerSeason` carries only the current market price. Purchase prices and selling prices are
owner-specific and belong to the user's squad/team-state model under BR-015; they are not fields on
`PlayerSeason`.

### Conversion to and from the official API

The official API exposes `now_cost` as an integer number of tenths of a million (for example `75`
means GBP 7.5m). Conversion is exact in both directions:

- API to domain: `now_cost / 10` becomes a `Decimal` quantised to one decimal place.
- Domain to API: the price must be an exact multiple of 0.1 and is multiplied by ten to produce the
  integer `now_cost`.

Conversion fails closed. Negative, zero, non-finite and sub-0.1 values are rejected, as are
non-`Decimal` domain inputs and non-integer API inputs. Extra precision is never rounded, truncated
or silently discarded.

### Modelled per-gameweek statistics

`PlayerGameweekStats` models the complete official per-gameweek performance record:

| Official API history field | Domain field | Kind |
|---|---|---|
| `total_points` | `total_points` | integer |
| `minutes` | `minutes_played` | integer count |
| `goals_scored` | `goals` | integer count |
| `assists` | `assists` | integer count |
| `clean_sheets` | `clean_sheets` | integer count |
| `goals_conceded` | `goals_conceded` | integer count |
| `own_goals` | `own_goals` | integer count |
| `penalties_saved` | `penalties_saved` | integer count |
| `penalties_missed` | `penalties_missed` | integer count |
| `yellow_cards` | `yellow_cards` | integer count |
| `red_cards` | `red_cards` | integer count |
| `saves` | `saves` | integer count |
| `bonus` | `bonus` | integer count |
| `bps` | `bps` | integer |
| `influence` | `influence` | decimal |
| `creativity` | `creativity` | decimal |
| `threat` | `threat` | decimal |
| `ict_index` | `ict_index` | decimal |
| `starts` | `starts` | integer count |
| `expected_goals` | `expected_goals` | decimal |
| `expected_assists` | `expected_assists` | decimal |
| `expected_goal_involvements` | `expected_goal_involvements` | decimal |
| `expected_goals_conceded` | `expected_goals_conceded` | decimal |
| `defensive_contribution` | `defensive_contribution` | integer count |

Ownership, market and fixture-context fields (for example `element`, `fixture`, `opponent_team`,
`was_home`, `kickoff_time` and `value`) are deliberately not part of the aggregate: the record is a
performance record attached to the existing player-season/gameweek identity, not an ownership or
fixture record.

`defensive_contribution` is included because the captured 2026/27 official `bootstrap-static`
element schema exposes it. If a later official history payload does not expose a field, the
corresponding domain field defaults to zero rather than inventing a value.

Validation follows official meaning rather than a blanket non-negative rule:

- Counts that cannot be negative (minutes, goals, assists, clean sheets, goals conceded, own goals,
  penalties, cards, saves, bonus, starts and defensive contribution) must be non-negative integers.
- `total_points` and `bps` are integer values and may be negative because official scoring and the
  bonus-points system can deduct points.
- `expected_goals`, `expected_assists`, `expected_goal_involvements` and
  `expected_goals_conceded` must be finite and non-negative decimals.
- `influence`, `creativity`, `threat` and `ict_index` must be finite decimals and may be negative
  because the official ICT components include deductions.

Integer fields must be real integers, not booleans or floats.

### Statistic provenance

The canonical source for per-gameweek statistics is the official endpoint:

`GET https://fantasy.premierleague.com/api/element-summary/{player_id}/`

Its `history` array contains one record per player fixture for the season. Double gameweeks are
combined into the single `PlayerGameweekStats` record identified by the existing natural key
`(player_season_id, gameweek_id)`.

The endpoint and field mapping above are the recorded provenance. Retrieval provenance continues to
be carried by the existing `DataSnapshot` (provider, retrieval timestamp, data cutoff, dataset
version and quality). No per-row source or retrieval-timestamp fields are added to
`PlayerGameweekStats`; doing so would duplicate `DataSnapshot`.

The `event/{gameweek_id}/live` endpoint is not the canonical source in this decision. It may be
used later as a cross-check without changing this mapping.

## Alternatives considered

- **Integer tenths or a `PlayerPrice` value object.** Rejected because the published `PlayerSeason`
  tests already use `Decimal("7.5")`, and changing the public type would break acceptance criterion
  3 without adding safety that exact-tenths validation does not already provide.
- **Rounding or truncating extra precision.** Rejected because FPL prices are always exact tenths;
  silently inventing a value would corrupt squad-value and budget calculations.
- **Adding purchase and selling prices to `PlayerSeason`.** Rejected because those prices depend on
  a particular owner's purchase history and belong to squad/team state under BR-015.
- **Modelling only fields used by scoring or the unresolved XGBoost schema.** Rejected because the
  model feature schema is unresolved and a partial set would keep the ambiguity open.
- **Using the gameweek live endpoint as an equal or alternative source.** Rejected for now because
  the element-summary history is player-scoped and matches the existing aggregate shape.
- **Storing provenance on every statistics row.** Rejected because `DataSnapshot` already records
  retrieval provenance once per dataset.

## Consequences

- Budget and squad-value code has one explicit unit: `Decimal` GBP millions at one decimal place.
- API payload values can be converted without rounding, and malformed prices fail at the domain or
  adapter boundary rather than corrupting stored values.
- Persistence, when designed, must store the price as an exact decimal with one decimal place (or
  an equivalent exact representation) and must not widen it to a binary float.
- The statistic record is now complete enough for historical feature windows without committing to
  the unresolved model feature schema.
- Backwards-compatible defaults keep the existing published tests unchanged while new ingestion
  code should populate every official field.
- Negative score and ICT values remain representable, avoiding false validation failures for real
  matches.

## Related documents

- `DOMAIN.md` sections on `PlayerSeason` and `PlayerGameweekStats`.
- `BUSINESS_RULES.md` BR-015 (budget) and BR-019 (gameweek statistics).
- `IMPLEMENTATION.md` limitations and pending decisions.
- Issue `issues/006-player-price-units-and-stat-set.md`, answers Q1-Q6.

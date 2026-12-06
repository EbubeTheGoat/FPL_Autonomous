---
id: 006
title: Define PlayerSeason price units and the full player statistic set
status: done
owner: agent
priority: 1
depends_on: []
---

## Goal
Remove two documented ambiguities in the football-data domain: the unit and representation of
`PlayerSeason.price` (currently a `Decimal` with no documented unit) and the incomplete
`PlayerGameweekStats` statistic set (currently minutes, goals, assists, xG, xA only).

## Acceptance criteria
- [x] The unit and storage representation of price is stated in a decision record and enforced by tests
      (conversion to and from the official API representation, rounding, invalid values).
- [x] The set of official per-gameweek statistics to model, and their provenance, is agreed before code is written.
- [x] Existing published tests keep passing unchanged.

## Context
- `IMPLEMENTATION.md`: "Limitations" (price unit; statistic set) and "Pending architectural decisions".
- `DOMAIN.md` section on football data; `BUSINESS_RULES.md` scoring rules.
- Price and statistic units affect budget calculations and persistence, so this is a domain decision.

## Out of scope
- Persistence of these entities.
- Changing scoring rules.

## Questions (round 1, answered)

These questions were raised before any `## Answers` section existed. Both matters were listed as
unresolved under "Pending architectural decisions" in `IMPLEMENTATION.md`, and the acceptance
criteria required the decisions to be recorded before code was written. The published tests
currently construct `PlayerSeason(price=Decimal("7.5"))` and
`PlayerGameweekStats(expected_goals=Decimal("0.7"))`, so the answers had to keep those tests
passing unchanged (acceptance criterion 3).

### Q1. What unit and Python representation should `PlayerSeason.price` use?

- A. `Decimal` in millions of pounds (£m), quantised to exactly one decimal place (`Decimal("7.5")` = £7.5m). Keeps all published `PlayerSeason` tests unchanged and gives one unit for every budget calculation.
- B. `int` in tenths of a million (`75` = £7.5m), matching the API `now_cost` field exactly. Exact at the boundary, but changes the public field type so the published tests would fail.
- C. A dedicated `PlayerPrice` value object wrapping integer tenths. Encapsulates conversion, but needs custom equality to keep the published `price == Decimal("7.5")` assertions unchanged.

Recommendation: A — it is already the representation used by the published tests, so it avoids a breaking type change while making the unit explicit.

### Q2. How should API conversion, rounding and invalid prices behave?

- A. Exact conversion only: API `now_cost / 10` becomes `Decimal` £m, converting back requires an exact multiple of 0.1, and negative, zero, non-finite and sub-0.1 values are rejected.
- B. Round half-up to the nearest 0.1 in both directions; reject only negative and non-finite values.
- C. Truncate extra precision toward zero; reject only negative and non-finite values.

Recommendation: A — FPL prices are always exact tenths, so failing closed prevents silent squad-value and budget corruption.

### Q3. Should this issue add purchase and selling prices, or only the current market price?

- A. Only the current market price on `PlayerSeason`; purchase and selling prices are owner-specific and belong to the user's squad/team-state model later (BR-015).
- B. Add `purchase_price` and `selling_price` to `PlayerSeason` now.
- C. Add only a `selling_price` field to `PlayerSeason` now.

Recommendation: A — `PlayerSeason` describes the player, while BR-015 prices depend on a specific owner's purchase history.

### Q4. Which per-gameweek statistics should `PlayerGameweekStats` model?

- A. Every performance field in the official `element-summary/{player_id}` `history` record except ownership/market fields: total_points, minutes, goals_scored, assists, clean_sheets, goals_conceded, own_goals, penalties_saved, penalties_missed, yellow_cards, red_cards, saves, bonus, bps, influence, creativity, threat, ict_index, starts, expected_goals, expected_assists, expected_goal_involvements, expected_goals_conceded, plus defensive_contribution if the API exposes it.
- B. The same performance set but without the ICT fields (influence, creativity, threat, ict_index).
- C. Only the fields that the scoring rules and the XGBoost feature schema require; the model schema is still unresolved, so the set would stay partial.

Recommendation: A — it captures the complete official performance record with clear provenance, and unused fields can simply be ignored downstream.

### Q5. Which official endpoint is the canonical source for per-gameweek statistics?

- A. `element-summary/{player_id}` `history` array (one record per fixture/gameweek for one player).
- B. `event/{gameweek_id}/live` `elements` array (all players for one gameweek).
- C. Treat both as equal sources and require their values to agree.

Recommendation: A — it is organised by player and season and matches the existing `PlayerSeason → PlayerGameweekStats` aggregate; the live endpoint can be added later as a cross-check.

### Q6. How should the provenance of stored statistics be recorded?

- A. Name the source endpoint and field mapping in the accepted decision record, and rely on the existing `DataSnapshot` for retrieval provenance; add no per-row metadata.
- B. Add source/provider and retrieval-timestamp fields to every `PlayerGameweekStats` record.
- C. Add a separate ingestion-batch provenance entity linked to the statistics records.

Recommendation: A — `DataSnapshot` already carries provider, cutoff and quality, so per-row metadata would duplicate it.

## Agent log

### Plan (2026-12-06)

The human answers settle both questions: price stays `Decimal` GBP millions with exact tenths,
and `PlayerGameweekStats` models the complete official `element-summary` history performance set
with `DataSnapshot` as the only provenance record.

1. Write new tests first for price conversion/validation and for the complete statistic set.
2. Run them and record the red phase.
3. Record the accepted decision in `docs/DECISIONS/001-player-price-units-and-stat-set.md`.
4. Implement the minimum domain changes: exact-tenths price validation plus API conversion
   helpers, and the additional `PlayerGameweekStats` fields with appropriate validation.
5. Run the focused tests, the full suite and the lint/format/type gates.
6. Update `IMPLEMENTATION.md` and mark the issue `ready_for_gate`.

### Red phase (2026-12-06)

Command:

```text
python -m pytest tests/unit/domain/football_data/test_player_price.py tests/unit/domain/football_data/test_player_gameweek_stats_official_set.py -q
```

Result: the price module failed to collect because `price_from_api_now_cost` and
`price_to_api_now_cost` do not exist. The statistics module collected but produced 56 failures
because the new official fields are not dataclass parameters and boolean counts are currently
accepted (7 existing assertions passed). Both failures are the expected missing-behaviour causes.

### Implementation summary (2026-12-06)

Changed:

- `src/fpl/domain/football_data/__init__.py`: exact-tenths `PlayerSeason`/price-change validation,
  `price_from_api_now_cost` and `price_to_api_now_cost`, and the complete official
  `PlayerGameweekStats` field set with count/integer/expected-value/ICT validation.
- `docs/DECISIONS/001-player-price-units-and-stat-set.md`: accepted decision record with price
  unit/conversion rules, source endpoint, full field mapping, double-gameweek rule and provenance.
- `tests/unit/domain/football_data/test_player_price.py` and
  `test_player_gameweek_stats_official_set.py`: 102 new parametrised test cases. No existing test
  was modified.
- `IMPLEMENTATION.md`: verified Unit 17 state, limitations, pending decisions and next step.
- `issues/010-player-gameweek-stat-ingestion.md`: proposal for the follow-up element-summary
  ingestion adapter (not implemented here).

Commands and actual results:

```text
python -m pytest tests/unit/domain/football_data/test_player_price.py tests/unit/domain/football_data/test_player_gameweek_stats_official_set.py tests/unit/domain/football_data/test_player_season.py tests/unit/domain/football_data/test_player_gameweek_stats.py -q
118 passed

python -m pytest -q
602 passed, 6 skipped

ruff check .
All checks passed!

ruff format --check .
116 files already formatted

.venv\Scripts\pyright.exe
0 errors, 0 warnings, 0 informations

python -m compileall -q src tests
passed (no output)
```

Assumptions and notes:

- Negative `total_points`, `bps` and ICT values are allowed because official scoring and ICT
  components can deduct points; all other counts and expected values are non-negative as recorded
  in ADR 001.
- `defensive_contribution` is included because the captured 2026/27 `bootstrap-static` element
  schema exposes it; the per-player history payload itself has no captured fixture yet.
- New statistic fields default to zero only to keep existing construction compatible. Ingestion
  code must populate them explicitly.

No open questions.

## Answers (round 1, from the human, 2026-12-06 12:19:08)
Q1: A — PlayerSeason.price stays a Decimal in millions of pounds (GBP m), quantised to exactly one decimal place (Decimal("7.5") = GBP 7.5m). Document the unit; do not change the public field type.
Q2: A — Exact tenths only. API now_cost/10 converts to Decimal GBP m; converting back requires an exact multiple of 0.1; reject negative, zero, non-finite and sub-0.1 values.
Q3: A — Current market price only on PlayerSeason. Purchase and selling prices are owner-specific and belong to squad/team state (BR-015).
Q4: A — Model the complete official per-gameweek performance set from element-summary history: total_points, minutes, goals_scored, assists, clean_sheets, goals_conceded, own_goals, penalties_saved, penalties_missed, yellow_cards, red_cards, saves, bonus, bps, influence, creativity, threat, ict_index, starts, expected_goals, expected_assists, expected_goal_involvements, expected_goals_conceded, plus defensive_contribution where the official API exposes it.
Q5: A — element-summary/{player_id} history array is the canonical source for per-gameweek statistics; double gameweeks are aggregated per the existing natural key.
Q6: A — Record the source endpoint and field mapping in the accepted ADR and rely on the existing DataSnapshot for retrieval provenance; add no per-row provenance fields.

## Gate result (written by the driver)
Independent quality gate PASSED at 2026-12-06 12:32:06 after 1 attempt(s).

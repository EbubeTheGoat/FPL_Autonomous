---
id: 003
title: Fixture results and fixture-difficulty representation
status: blocked
owner: agent
priority: 3
depends_on: []
---

## Goal
Represent fixture results and fixture difficulty in the football-data domain so that upcoming-opponent
strength can feed planning later.

## Acceptance criteria
- [ ] The representation of results and of difficulty (source, scale, who computes it) is agreed first.
- [ ] Domain tests cover valid and invalid results and difficulty values.

## Context
- `IMPLEMENTATION.md`: "Fixture result and difficulty representation" is UNRESOLVED and not specified
  in the reviewed documents.
- `Fixture` currently has gameweek, two clubs and an optional kickoff only.
- `DOMAIN.md`, `BUSINESS_RULES.md`.

## Out of scope
- Optimisation use of difficulty.

## Questions

`IMPLEMENTATION.md` lists "Fixture result and difficulty representation" as an unresolved pending
architectural decision, and the first acceptance criterion requires the representation to be agreed
first. No `## Answers` section exists yet, so the questions below must be answered before any code
or tests are written. Answers can be given as, for example: `Q1 A, Q2 A, Q3 A, Q4 A, Q5 A`.

### Q1 - Difficulty source

Which source of truth should fixture difficulty use?

- A. Store the official FPL API `fixtures.team_h_difficulty` / `team_a_difficulty` ratings (1-5).
  Uses the provider's maintained ratings and needs no internal algorithm.
- B. Derive difficulty inside the domain from club strength (league position/points).
  Introduces a new computed metric with no approved formula.
- C. Do not model difficulty in this issue; model results only.
  Leaves BR-022/BR-035 fixture-difficulty inputs unrepresented until a later issue.

Recommended: A - the official FPL rating is already produced and maintained by the platform, so no unapproved algorithm is invented.

### Q2 - Difficulty scale and type

What scale and type represents a difficulty value?

- A. Integer 1-5 exactly as the official API publishes, validated on construction and rejecting values outside the range.
  Simple to validate and matches the source without conversion.
- B. Float in 0-1 (or 0-100) normalised rating.
  Requires a documented conversion that does not exist in the source.
- C. Unvalidated free-form number or string.
  Defers validation and risks inconsistent values entering the domain.

Recommended: A - keeping the official 1-5 integer avoids a conversion that the source does not define.

### Q3 - Who computes difficulty, and for whom

Should difficulty be stored per club per fixture or once per fixture?

- A. Store `home_club_difficulty` and `away_club_difficulty` exactly as supplied, preserving each team's perspective.
  Matches FPL, where home and away difficulty differ for the same fixture.
- B. Store one shared fixture difficulty (for example the average of both ratings).
  Loses the home/away distinction the provider exposes.
- C. Compute an internal opponent-strength value per club and store that instead of the API rating.
  Adds an unapproved computation layer.

Recommended: A - planning needs the difficulty from the perspective of the team being assessed, which is what the API provides.

### Q4 - Result representation

How should a completed fixture's result be represented?

- A. Optional `home_goals` / `away_goals` plus a derived outcome (home win / draw / away win), present only when the fixture is finished and never fabricated.
  Explicit, testable and keeps interpretation in one place.
- B. Optional goals only, with callers deriving the outcome.
  Smaller model but repeats outcome derivation in every caller.
- C. Keep raw official status/score fields in an ad-hoc DTO outside `Fixture`.
  Defers a domain decision and leaks provider shape into callers.

Recommended: A - DOMAIN.md already says a fixture "can contain a result", and a derived outcome keeps the interpretation in one place.

### Q5 - Reschedules and changing difficulty

How should postponements, reschedules and difficulty changes affect an existing fixture?

- A. Keep one fixture identity and record score, kickoff, difficulty and status changes in an ordered history, as Gameweek deadlines and PlayerSeason changes already do.
  Preserves history without duplicating fixtures.
- B. Create a new `Fixture` identity for each schedule change and mark the old one superseded.
  Duplicates fixtures and complicates linkage to gameweeks and results.
- C. Overwrite mutable fields in place with no history.
  Silent overwrite conflicts with the rule against overwriting historical records.

Recommended: A - it follows the established change-history pattern and preserves data for reconciliation and audit.

---
id: 022
title: Player valuation and planning-horizon heuristic
status: blocked
owner: agent
priority: 2
depends_on: []
---

## Goal
Implement the player valuation component combining next-GW XGBoost prediction with future-gameweek heuristic over a dynamic horizon.

## Acceptance criteria
- [ ] Heuristic inputs/weights/horizon formula are agreed and recorded (undecided now) before implementation.
- [ ] Domain/application tests cover calculation, horizon boundaries, missing future data handling.
- [ ] No fabricated XGBoost future-gameweek predictions (AGENTS 9).

## Context
AGENTS.md 9, ARCHITECTURE.md 12.1/12.2, BUSINESS_RULES.md optimisation rules, USE_CASES.md UC-007. Depends on predictions and fixture data.

## Out of scope
- No transfer selection. No team mutation.

## Questions

Q1. **Future-value heuristic formula and weights.** BR-035 permits a weighted heuristic, but `BUSINESS_RULES.md` section 17 and `CONTRACTS.md` section 14 leave the exact formula and weights unapproved, so the calculation cannot be implemented or tested. Which formula should this increment implement?
- A. **Recent-form baseline:** for each future gameweek, estimate = mean official points per appearance over the player's last 5 appearances x a fixed fixture-difficulty multiplier (FDR 2 = 1.10, 3 = 1.00, 4 = 0.90, 5 = 0.80). No decay, no availability adjustment. Deterministic and simple to test; ignores form older than 5 appearances and treats all five equally.
- B. **Recent-form with decay:** as A, then discount each future gameweek by 0.90^(offset-1) from the target gameweek. Weights nearer fixtures more heavily; adds one unverified parameter.
- C. **Caller-supplied estimates:** implement only validation and combination of already-computed per-gameweek future estimates supplied by the caller; no valuation formula in this issue. Avoids inventing weights, but the component would not itself value players.
**Recommended:** A - it is the smallest deterministic formula that satisfies BR-035 and can be fully unit-tested.

Q2. **Planning-horizon duration.** BR-034 requires a defined, recordable horizon, but `BUSINESS_RULES.md` section 17 says the exact selection method is unresolved. How should the horizon length be selected?
- A. **Caller-supplied N:** the caller passes a positive integer N; the horizon starts at the `PredictionRun` target gameweek, with the target gameweek using the XGBoost prediction and target+1 through target+N-1 using the heuristic. The component validates and records N. Deterministic; orchestration can choose N dynamically later.
- B. **Fixed default:** always 5 gameweeks and not caller-configurable. Simple, but cannot respond to chips or fixtures and conflicts with BR-034's dynamic intent.
- C. **Automatic formula:** derive N from chip availability, fixture density or player availability. Matches the long-term intent, but needs rules this issue does not define.
**Recommended:** A - it makes the horizon explicit and testable while leaving the dynamic selection policy to the authorised orchestration step.

Q3. **Horizon boundary at season end.** What should happen when target gameweek + N - 1 is later than the season's last known gameweek?
- A. **Clamp:** value only the gameweeks that exist and record the actual horizon used. Keeps the run usable without inventing fixtures.
- B. **Reject:** fail the valuation because the requested horizon cannot be satisfied. Strict, but blocks otherwise valid end-of-season planning.
- C. **Extend or wrap:** continue into a following season. Not valid because predictions, fixtures and season rules are season-scoped.
**Recommended:** A - truncation is honest as long as the recorded horizon reflects what was actually valued.

Q4. **Missing future data.** When a required input for a future gameweek (for example recent form or fixture difficulty) is missing, what should valuation do?
- A. **Fail closed:** raise and produce no valuations for the run. Prevents the optimiser comparing partial totals, but one missing input blocks all players.
- B. **Incomplete result:** return valuations covering only available data, explicitly flag each missing item and never substitute a value. Preserves information, but totals are not comparable across players unless callers honour the flags.
- C. **Neutral substitute:** use league-average form or neutral FDR and flag uncertainty. Keeps totals comparable, but introduces fabricated values into the objective.
**Recommended:** A - the expected-points objective must not be computed from fabricated or silently partial data.

Q5. **Valuation result representation.** BR-036 requires heuristic estimates to be distinguishable from XGBoost predictions, and `CONTRACTS.md` section 14 says the representation is unresolved. Which output shape should be implemented?
- A. **Structured valuation:** immutable `PlayerValuation` containing the player-season identity, next-gameweek predicted points tagged `XGBOOST`, an ordered tuple of future-gameweek estimates each tagged `HEURISTIC`, the horizon and the total expected points. Explicit provenance; the two sources cannot be confused.
- B. **Total plus flag:** one total and a single `contains_heuristic` flag. Smaller, but loses which gameweeks came from which source.
- C. **Reuse `PlayerPrediction`:** represent every horizon gameweek as a prediction with a source tag. Conflicts with BR-023 and BR-036 because `PlayerPrediction` is a next-gameweek XGBoost prediction.
**Recommended:** A - it directly satisfies BR-036 and gives downstream optimisation an unambiguous contract.

Q6. **Heuristic input source and unresolved inputs.** Fixture difficulty (issue 003), player availability (issue 018) and historical-statistics persistence (issue 019) have no approved representation. Which inputs should this increment use, and how should they be supplied?
- A. **Caller-supplied form and fixtures:** pass ordered recent appearances (official points per appearance) and per-fixture difficulty for each future gameweek; sum estimates for a double gameweek and value a blank gameweek at zero; availability is excluded until issue 018. No change to `Fixture` or `PlayerSeason` and no new persistence.
- B. **Caller-supplied form and availability:** pass recent appearances and an availability multiplier, but exclude fixture difficulty until issue 003. Uses form and availability, but omits the fixture context that most affects future value.
- C. **Repository ports:** read historical statistics, fixtures and availability through new application ports. Cleanest long term, but requires persistence and representations that issues 003, 018 and 019 have not approved.
**Recommended:** A - it adds the material fixture context without pre-empting issues 003, 018 or 019.

## Agent log
- 2026-12-10: Triaged BLOCKED. No production code or tests written. BR-035 allows a heuristic but the exact formula and weights, the horizon-selection method, the result representation and missing-data behaviour are explicitly undecided in `BUSINESS_RULES.md` section 17 and `CONTRACTS.md` section 14; fixture difficulty, availability and historical-statistics persistence are unresolved in issues 003, 018 and 019. Set status to `blocked` pending answers.

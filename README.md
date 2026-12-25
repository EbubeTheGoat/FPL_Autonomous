# FPL Autonomous — prototype

A **read-only, advice-only** Fantasy Premier League helper for a single owner.
It predicts next-gameweek player points with XGBoost, finds the best feasible
squad/transfers/lineup/captain by exact optimisation, and emits a JSON plan
for you to apply manually in the FPL app.

> It never authenticates to FPL and never writes to the official API.
> Applying a plan is a manual step you do yourself. **Advice only.**

## Install

Requires Python 3.12+. Dependencies are declared in `pyproject.toml`;
run `uv lock && uv sync` once network access is available to build `.venv`
(see `IMPLEMENTATION.md`). Until then, any Python environment with
`pandas`, `numpy`, `xgboost` and `pulp` installed works.

The package is not pip-installed (`package = false` in `pyproject.toml`);
put `src` on `PYTHONPATH` (the same mechanism `tests/conftest.py` uses):

```powershell
$env:PYTHONPATH = "src"
```

## Run

All commands emit one JSON document (add `--output PATH` to write to a file
instead of stdout).

```powershell
# 1. Train the model from local history CSVs (merged_gw_<season>.csv)
python -m fpl.prototype train `
  --history data/prototype/history `
  --artifact data/prototype/model/model.json

# 2. Walk-forward backtest over completed gameweeks
python -m fpl.prototype backtest --first-gw 1 --last-gw 10

# 3. Produce next-gameweek advice for your team (public data only)
python -m fpl.prototype plan --team-id <your-fpl-team-id> `
  --free-transfers <exact N from the FPL app> `
  --free-transfers-gameweek <the upcoming gameweek number> `
  --output data/prototype/reports/plan-latest.json
```

Notes:

- Responses are cached under `data/prototype/cache/` — add `--refresh` to
  refetch. The cache is git-ignored; it is regenerable.
- **Free transfers are gameweek-bound.** The public API doesn't expose the
  balance, so supply `--free-transfers N --free-transfers-gameweek GW` with
  the exact number for that one upcoming gameweek (update it each
  gameweek). After that gameweek the slot expires; with no valid slot for
  the target gameweek, planning falls back to **1 free transfer** (recorded
  in the plan limitations). Alternatively `--state PATH` loads an
  authenticated capture (exact selling prices, bank, free transfers,
  deadline — see `data/prototype/state/` for the format); a stale/mismatched
  capture aborts.
- Chips in the plan are heuristic advice only; they never enter the optimiser.

## Notify (optional, Telegram)

```powershell
$env:TELEGRAM_BOT_TOKEN = "..."; $env:TELEGRAM_CHAT_ID = "..."   # see .env.example
python -m fpl.prototype.notify `
  --plan data/prototype/reports/plan-latest.json --send-telegram
```

Sends only inside a window around **24 hours before the deadline** by
default (`--lead-hours` to change it, `--deadline` to override the deadline,
`--force-send` to bypass the window for a freshly generated plan).

A GitHub Actions workflow (`.github/workflows/fpl-notify.yml`) makes this
hands-off: scheduled runs fetch the live deadline, and the **first run
at/after deadline−24h** (until 1h before the deadline — a one-sided window,
because GitHub cron frequently drops/delays runs) **regenerates a fresh plan
itself** (public data only) and sends it to Telegram, uploading the plan as
a workflow artifact; a per-gameweek cache marker stops duplicate sends.
To enable
it: commit the trained artifact (`data/prototype/model/model.json`), set the
`TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` repo secrets, and optionally set
the `FPL_TEAM_ID` repo variable (your team ID from `.env.example` — keep it
in GitHub variables / your local git-ignored `.env`, never hardcoded in the
workflow). Manual
`workflow_dispatch` runs always regenerate and send. For exact free
transfers, set `FPL_FREE_TRANSFERS` + `FPL_FREE_TRANSFERS_GW` repo variables
(the balance and the one upcoming gameweek it belongs to) before the 24h
window opens each gameweek; an empty/expired slot falls back to 1 free
transfer. Selling prices are approximated
under this option (listed in the plan's limitations); an authenticated
capture at `data/prototype/state/latest.json` is supported as an alternative
if present.

## Tests

```powershell
python -m pytest -q                       # full suite (offline)
python -m pytest tests/unit/prototype -q   # prototype only
python -m scripts.validate                # all quality gates
```

Live/PostgreSQL integration tests are opt-in via environment flags
(`FPL_LIVE_API_INTEGRATION=1`, `FPL_POSTGRES_INTEGRATION=1`) and skip by default.

## Layout

| Path | What |
|---|---|
| `src/fpl/prototype/` | **The product**: features, XGBoost training/inference, PuLP/CBC optimiser, planner, backtest, CLI, Telegram notify, and a tested-but-unwired execution safety contract (`execution/`, ADR 008/009) |
| `src/fpl/domain/`, `application/`, `infrastructure/` | Production Clean-Architecture implementation (partial — see `IMPLEMENTATION.md`); the prototype reuses its XGBoost adapter and reviewed season-rules supplement |
| `docs/DECISIONS/` | Architecture Decision Records (see `ARCHITECTURE.md` §20 and ADR 010) |
| `data/prototype/` | History CSVs, trained model, state captures, reports (cache excluded) |

Start with `AGENTS.md` (working rules), `IMPLEMENTATION.md` (verified status),
and `docs/DECISIONS/` for why things are the way they are.

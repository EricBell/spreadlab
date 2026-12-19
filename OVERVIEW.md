# SpreadLab — Overview

> A web app for visually back-testing multi-leg options spreads, with strategies defined as JSON and one engine that runs at any data resolution.

## Status

| Phase | Scope | State |
|-------|-------|-------|
| 1 | Scaffold, blueprint models, leg resolver, synthetic 1s quote generator | Done (#1) |
| 2 | Backtest engine, multi-price evaluation, stale-quote filter, summary stats | Done (#3) |
| 3 | FastAPI endpoints and the React UI | Done (#5) |
| 4 | Real market data | Re-planned. The original provider-interface scope (#8) was closed as not planned. Now: real underlying history for the generator (#16) and multi-day positions (#15). Both are filed, not started. |

The requirements are in `spreadlab_requirements_spec.md`. `spreadlab_options_spread_backtester_prototype.html` is a standalone UI mock on simulated data and is not part of the app.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.11+, FastAPI, Pydantic v2, managed with `uv` |
| Frontend | Next.js 15, React 19, TypeScript, Tailwind 4 |
| Tests | pytest (backend only) |
| Planned | Polars or DuckDB over partitioned Parquet; a charting library for the UI |

## Directory Structure

```
backend/
  pyproject.toml, uv.lock
  src/spreadlab/
    models.py       StrategyBlueprint, legs, the 4 selectors, rules, resolutions
    chain.py        Contract, Quote, ChainEntry value types
    resolver.py     blueprint + chain snapshot -> concrete contracts
    synthetic.py    seeded 1-second options quote generator (multi-day)
    provider.py     QuoteProvider protocol the engine depends on
    pricing.py      mid / natural / modeled prices for any signed legs
    engine.py       two-phase backtest loop and exit rules
    results.py      Trade, TickRecord, summary and result models
    presets.py + presets/*.json   put credit, call debit, iron condor, iron butterfly
    api.py          /api/strategies, /api/backtest, /api/trades/{id}/ticks
    storage.py      saved strategies as JSON files (presets are read-only)
    main.py         FastAPI app
  tests/            models, resolver, synthetic data, pricing, engine, API
frontend/app/
  page.tsx          state and orchestration (run, select trade, fetch ticks)
  components/       StrategyBuilder, JsonEditor, Controls, Kpis, TradeList, TradeWorkspace, Chart (SVG)
  lib/              API client, types, blueprint helpers, formatters
spreadlab_requirements_spec.md
spreadlab_options_spread_backtester_prototype.html
```

## Architecture

- **Declarative blueprints.** There are no per-strategy classes. A spread is a `StrategyBlueprint`: legs with a `selector` (`delta`, `atm`, `offset_from_leg`, `fixed_strike`), plus entry rules, exit rules and an execution model. Offset legs reference other legs by id; the model rejects unknown refs and cycles, and the resolver handles any declaration order.
- **Data behind an interface.** The engine only needs `trading_days`, `session_bounds`, `get_chain` and `get_leg_quotes` (`provider.py`). `SyntheticQuoteGenerator` implements them today, so real providers can be swapped in later.
- **Synthetic market.** Everything is a pure function of `(seed, date, contract, second)`. It has an underlying random walk, volatility spikes that widen bid-ask spreads, and about 0.4% stale `$0.00` bids. Weekdays only, 09:30–16:00.
- **Two-phase engine.**
  - Scan: step through the entry window at the chosen resolution, resolve legs, and enter if the entry rules pass.
  - Position: stream only the open contracts until an exit fires. Positions are intraday, so any still open at the last tick of the day are closed there.
  - Resolution (`1s`, `15s`, `1m`, `5m`, `1d`) only changes the sampling grid. The same code runs at every resolution, and time-stop and last-tick samples are always included.
- **Prices.** Signed legs (BUY = +qty, SELL = −qty). `mid` is the sum of mids. `natural` is worst case (open: buy at ask, sell at bid; close: the reverse). `modeled = mid + slippage × (natural − mid)`. P&L per share = close price − open price; slippage drag = P&L at mid − P&L in the run's pricing mode.
- **Exit rules**, with B = |entry price|:
  - take profit when P&L ≥ `take_profit_pct` × B
  - stop loss, by spread type: credit spreads use `credit_stop_loss_multiple` N (close when the spread costs N× the credit to buy back, so P&L ≤ −(N−1) × B, N > 1); debit spreads use `debit_stop_loss_pct` (P&L ≤ −pct × B, 0 < pct ≤ 1). Setting the other type's field is an error (HTTP 422 from the API)
  - time stop at the first valid sample at or after `time_stop`
  - stop loss wins a tie.
- **Stale-quote filter.** With `ignore_zero_bid`, a sample where any leg has `bid <= 0` or `ask <= bid` can't trigger a TP or SL, can't enter, and doesn't reset a streak. `min_persistence_seconds` is converted to a number of samples at the resolution.
- **Result metadata.** Every result carries `resolution` and `coarse_data_warning` (true above 1s).
- **API.** `POST /api/backtest` takes a `strategy_id` or an inline `blueprint` and returns trades without ticks. `GET /api/trades/{id}/ticks?resolution=` re-samples a trade at any resolution, with TP/SL price lines. Runs are kept in memory (last 50), so a backend restart invalidates trade ids. `seed` picks the synthetic market. Saved strategies go to `backend/data/strategies/` (override with `SPREADLAB_STRATEGY_DIR`).
- **UI.** The blueprint is the single source of truth: the builder, the JSON editor and the rule controls all edit the same object. The chart is hand-rolled SVG (min/max decimation keeps spikes), not a charting library.

## Running

```bash
cd backend && uv sync && uv run pytest
cd backend && uv run uvicorn spreadlab.main:app --reload     # port 8000
cd frontend && npm install && npm run dev                     # port 3000
```

The frontend proxies `/api/*` to `BACKEND_URL` (default `http://127.0.0.1:8000`).

## Known limitations

**Not built yet**
- **Real market data.** All quotes are synthetic. There is no `DataProvider` interface, vendor adapter or Parquet/DuckDB loader (#8, closed as not planned). Real underlying prices feeding the generator are planned in #16; real option quotes are not planned. The engine depends on the `QuoteProvider` protocol (`provider.py`), which only the synthetic generator implements.
- **Multi-day positions.** Planned in #15 (see Engine and data below).

**Engine and data**
- **Synthetic market only.** One underlying (SPX around 5,800), weekdays only, no holidays, regular session 09:30–16:00. Each day is independent of the day before.
- **Intraday positions only.** A position still open at the last tick of its entry day is closed there (`end_of_data`); nothing is held overnight, so multi-day trades such as ~45DTE spreads or calendars can't be tested to expiry. Planned in #15.
- **1s scanning is slow** when entry conditions rarely pass, because the chain is rebuilt every second. About 4 seconds for 5 trading days with early entries; much longer if entry fails for hours.

**Differences from the spec**
- **Charting library.** The spec names Lightweight Charts, Recharts or ECharts; the charts are hand-rolled SVG (`frontend/app/components/Chart.tsx`) with no charting dependency.
- **Underlying is ignored.** The blueprint's `underlying` field is not used to pick data. The synthetic market is SPX only, and the spec's `get_chain(ts, underlying, dte)` signature is not implemented: the current provider methods take no underlying. Real-data work (#16) and multi-day positions (#15) will need it settled.
- **Added blueprint field.** `max_trades_per_day` (default 1) is not in the spec's blueprint schema (see Notes).

**API**
- **Runs live in memory.** `POST /api/backtest` keeps the last 50 runs and their trade ids in the process. A backend restart (including `--reload`) invalidates them, and the ticks endpoint then returns 404.
- **Saved strategies are local files** in `backend/data/strategies/`, with no per-user separation or locking.

**Frontend and testing**
- **Layout checked at desktop width only,** in headless Chromium. Phone width and other browsers have not been tried.
- **No frontend unit tests.** The UI was verified once by an ad-hoc headless-browser run whose script is not in the repo.
- **No CI.** Nothing runs the backend tests, the type check or the build automatically.

## Left out

Stop and exit ideas that were considered and deliberately not built yet. Each would need its own issue.

- **Stops on the underlying.** Exit when the underlying (for example SPX or SPY) trades through a chosen price level, such as the entry trigger or an invalidation level, whatever the spread is worth. Spread prices are noisy and wide bid/ask can make a stop on the spread price unreliable, so a level on the underlying is often the better signal. The engine's exits (take profit, stop loss, time stop) all look at the spread's own price.
- **Short-strike-touch exit.** For credit spreads, exit as soon as the underlying trades through the strike that was sold, regardless of the spread's price. It avoids holding the position until max loss (spread width minus credit), which is a common way credit-spread accounts are damaged. It needs the underlying's price against the short leg's strike on every sample.
- **Decision-point alerts.** A marker halfway between the entry price and the short strike where the trader makes an active choice to close, adjust or hold. A backtest has no human in the loop, so this would be either a flagged event on the trade or a configurable rule that exits or pauses at that level.

## Notes & Gotchas

- **`max_trades_per_day`** (default 1) is an addition to the spec's blueprint schema. It stops a one-position strategy from re-entering every second after an exit.
- **Stop-loss meaning.** Credit spreads close when the buyback costs N× the credit (`credit_stop_loss_multiple`), so 2.0 on a 1.00 credit is a 1.00 loss, matching the prototype. Debit spreads use `debit_stop_loss_pct`, a fraction of the debit lost. The spread type is decided at entry from the sign of the entry price, so a blueprint is one type or the other. A stop at or beyond the position's maximum loss at expiry can never fire; the run reports a warning (`warnings`, `stop_loss_unreachable` on the trade). The max-loss check assumes all legs expire together and ignores slippage.
- **Shared `.next` directory.** `next build` and `next dev` both write `frontend/.next`; building while a dev server runs breaks the dev server until it is restarted. Set `NEXT_DIST_DIR` to build elsewhere.
- **`.gitignore` and `lib/`.** The Python template ignores `lib/`; `frontend/app/lib/` is re-included explicitly.
- **Prototype vs spec.** The prototype's JSON view is read-only and its legs use fixed offsets from 5,800 rather than selectors.
- **Issue-first rule.** Per the global `CLAUDE.md`, file a GitHub issue before implementing features.

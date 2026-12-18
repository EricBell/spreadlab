# SpreadLab — Overview

> A planned web app for visually back-testing multi-leg options spreads, with strategies defined as JSON and one engine that runs at any data resolution.

## Purpose

SpreadLab is for options traders who want to test spreads such as vertical spreads and iron condors, and compare how results change between 1-second and coarser data. **The real app does not exist yet.** The repo holds a requirements spec and a single-file UI prototype that runs on simulated data. Both are committed; no application code has been written.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Planned backend | Python 3.11+, FastAPI, Polars or DuckDB over partitioned Parquet |
| Planned frontend | React / Next.js (TypeScript), Tailwind CSS, Lightweight Charts / Recharts / ECharts |
| Planned data layer | Local Parquet partitioned by `underlying/expiration/date`, behind a `DataProvider` interface. Adapters for Theta Data / Databento come later. |
| Prototype (exists) | One HTML file with vanilla JS, Tailwind via CDN, Inter and JetBrains Mono from Google Fonts, and a hand-drawn `<canvas>` chart |

## Directory Structure

```
spreadlab/
├── README.md                                           Short project description
├── OVERVIEW.md                                         This file
├── spreadlab_requirements_spec.md                      Requirements (architecture, blueprint schema, engine, API, UI, phases)
├── spreadlab_options_spread_backtester_prototype.html  Standalone UI prototype (1,316 lines, no build step)
├── LICENSE
└── .gitignore
```

The planned layout is `/backend` and `/frontend` (spec §7, Phase 1). Neither exists yet.

## Architecture

### Planned (from the spec)

- **Declarative `StrategyBlueprint`.** There are no per-strategy classes such as `IronCondor`. Every spread is JSON with these parts:
  - `legs`: each has an `action`, `type`, `qty`, a `selector` and an optional `dte`.
  - `entry_rules`: time window, max concurrent positions, min credit.
  - `exit_rules`: take-profit %, stop-loss multiple, time stop.
  - `execution_model`: pricing mode, slippage % of spread, stale-quote filter.
- **Leg selectors:** `delta`, `atm`, `offset_from_leg` (relative to another leg's `id`) and `fixed_strike`.
- **Two-phase event loop.** The scan phase evaluates entry rules against the chain and resolves legs to contracts. The position phase streams only the open contracts at `1s`, `15s`, `1m`, `5m` or `1d` until an exit fires.
- **Three prices per tick.** Mid, Natural (shorts closed at ask, longs at bid) and Modeled (`Mid ± slippage_pct × (Natural − Mid)`).
- **Stale-quote protection.** Quotes with a zero bid or a crossed market can be ignored. A TP or SL must stay breached for N consecutive samples before it fires.
- **Coarse-data flag.** Results at resolution above 1s carry `coarse_data_warning: true`.
- **API.** `GET/POST /api/strategies`, `POST /api/backtest` and `GET /api/trades/{id}/ticks`.
- **Build phases.**
  1. Scaffold, Pydantic models, leg resolver and synthetic 1s quote generator.
  2. Backtest engine with unit tests.
  3. FastAPI endpoints and React UI.
  4. `DataProvider` stubs for Theta Data / Databento plus the DuckDB/Parquet loader.

### Prototype (what runs today)

All logic is in one IIFE inside the HTML file:

- `generateSession` builds a seeded (mulberry32) 2,400-second SPX random walk starting at 5,800. It injects a roughly 35-second price/IV/bid-ask spike and a smaller 12-second quote-widening blip, so coarse resolutions visibly miss them.
- `priceOption` is a Black-Scholes approximation, and `quoteLeg` turns it into bid/ask with a time-varying width.
- `evaluateSpreadAtTick` computes mid, natural and modeled prices for open and close, using the same signed-leg approach for any leg array.
- `runBacktest` samples the session at the chosen resolution. It checks TP and SL with an optional consecutive-tick filter and exits on SL, TP or time stop. `recompute()` always runs it twice, at 1s as the baseline and at the active resolution.
- `computeGenericMaxRisk` scans terminal payoffs, so max risk works for arbitrary legs.
- Presets: `bull_put_vertical`, `iron_condor`, `iron_butterfly` and `custom`.
- The UI has a leg builder, a read-only JSON viewer, TP/SL sliders, a stale-filter toggle and a coarse-resolution banner. It also has KPI cards, a canvas price chart with a 1s ghost overlay, and a playback scrubber with a per-leg bid/ask tape.

## Integrations

None yet. The prototype's only external requests are CDN loads (Tailwind, Google Fonts). The spec plans Theta Data and Databento as swappable `DataProvider` adapters.

## Database & Data Layer

None yet. The plan is partitioned Parquet files queried through Polars or DuckDB. The prototype generates its data in memory.

## Connectivity & Configuration

No environment variables, ports or proxy config exist yet. The spec says the app must run without live API keys, using the deterministic simulated tick generator.

## Key Entry Points

1. `spreadlab_requirements_spec.md`: the source of truth for what to build.
2. `spreadlab_options_spread_backtester_prototype.html`:
   - Pricing math: `evaluateSpreadAtTick` (~line 622).
   - Exit logic: `runBacktest` (~line 666).
   - Render pipeline: `recompute()` (~line 812).
   - Chart: `drawChart` (~line 1036).

## Notes & Gotchas

- **The prototype is not the engine.** The spec's blueprint JSON is richer than what the prototype uses. The prototype's legs use a fixed strike `offset` from 5,800 and an `ivBase`, with no delta selectors or entry rules. It enters at tick 0 and uses a hard-coded 25% slippage (`slipFraction`).
- **The prototype's JSON view is read-only.** The spec calls for a two-way synced editor.
- **Spec vs prototype differences.** The spec lists a Call Debit Spread preset, which the prototype lacks. The spec's coarse-data flag is per result; the prototype shows a banner only.
- **Prototype session window.** The prototype session is a fixed 40-minute window (14:00–14:40), not a full trading day.
- **Prototype debit-spread SL math** is a rough heuristic (`slPrice` in `runBacktest`) and is not the spec's stop-loss multiple.
- **Issue-first rule.** Per the global `CLAUDE.md`, file a GitHub or Gitea issue before implementing features. The git remote status was not checked.

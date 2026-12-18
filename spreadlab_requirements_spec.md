# Project: Extensible Resolution-Agnostic Options Spread Backtester (SpreadLab)

## 1. Objective
Build a web application for backtesting multi-leg options spreads (starting with Vertical Spreads and Iron Condors) that is:
1. **Extensible via configuration, not code:** Any arbitrary multi-leg spread (butterfly, calendar, diagonal, ratio, jade lizard, etc.) must be definable as a declarative JSON leg blueprint with zero changes to the core engine.
2. **Resolution-agnostic:** The same backtest engine must run seamlessly on 1-second quotes, 1-minute bars, or 5-minute bars—allowing fast coarse screening and 1-second fine-tuning.
3. **Realistic about execution:** Must model bid-ask spread widening, mid vs. natural fills, slippage, and stale-quote noise that occur second-by-second in live trading.

---

## 2. Core Architecture & Tech Stack
* **Backend:** Python 3.11+, FastAPI, Polars (or DuckDB) for fast columnar quote querying over partitioned Parquet files.
* **Frontend:** React / Next.js (TypeScript) + Tailwind CSS + Lightweight Charts (or Recharts/ECharts for spread P&L curves).
* **Data Layer:** Local Parquet storage partitioned by `underlying/expiration/date`. Include a deterministic **simulated tick generator** (1-second resolution) so the entire app can be developed, tested, and demoed immediately without live API keys.
* **Adapter Pattern for Data:** Abstract quote loading behind a `DataProvider` interface (`get_chain(ts, underlying, dte)`, `get_leg_quotes(start_ts, end_ts, contract_ids, resolution)`). Make it trivial to swap in Theta Data or Databento later.

---

## 3. Data Model: Declarative Leg Blueprint
Do **NOT** create strategy-specific classes (e.g., no `IronCondor` or `VerticalSpread` classes). Every strategy is an instance of `StrategyBlueprint`:

```json
{
  "id": "spx_0dte_ic",
  "name": "SPX 0DTE Iron Condor",
  "underlying": "SPX",
  "entry_rules": {
    "time_window": ["09:35:00", "14:00:00"],
    "max_concurrent_positions": 1,
    "min_credit": 1.00
  },
  "legs": [
    { "id": "short_put",  "action": "SELL", "type": "PUT",  "qty": 1, "selector": { "by": "delta", "value": -0.15 }, "dte": 0 },
    { "id": "long_put",   "action": "BUY",  "type": "PUT",  "qty": 1, "selector": { "by": "offset_from_leg", "ref": "short_put", "strikes": -5 } },
    { "id": "short_call", "action": "SELL", "type": "CALL", "qty": 1, "selector": { "by": "delta", "value": 0.15 }, "dte": 0 },
    { "id": "long_call",  "action": "BUY",  "type": "CALL", "qty": 1, "selector": { "by": "offset_from_leg", "ref": "short_call", "strikes": 5 } }
  ],
  "exit_rules": {
    "take_profit_pct": 0.50,
    "stop_loss_multiple": 2.0,
    "time_stop": "15:45:00"
  },
  "execution_model": {
    "pricing_mode": "modeled",
    "slippage_pct_of_spread": 0.25,
    "stale_quote_filter": {
      "ignore_zero_bid": true,
      "min_persistence_seconds": 3
    }
  }
}
```

### Required Leg Selectors
* `by: "delta"` (closest contract to target delta)
* `by: "atm"` (closest strike to underlying price)
* `by: "offset_from_leg"` (strike offset relative to another leg's `id`, e.g., `-5` strikes or `-$5` width)
* `by: "fixed_strike"` (explicit strike price)

---

## 4. Backtest Engine Requirements
1. **Event-Driven Two-Phase Loop:**
   * **Scan phase:** At the configured resolution, evaluate `entry_rules` against the option chain. Once triggered, resolve all legs into concrete contract symbols.
   * **Position phase:** Stream *only* the open leg contracts at the selected resolution (`1s`, `15s`, `1m`, `5m`, `1d`) until an exit rule fires.
2. **Multi-Price Evaluation (Per Tick):**
   For any open list of signed legs (`BUY = +qty`, `SELL = -qty`), calculate:
   * **Mid Price:** Sum of signed leg midpoints `(bid + ask) / 2`.
   * **Natural Price (Worst-Case Liquidation):** Close short legs at `ask`, close long legs at `bid`.
   * **Modeled Fill Price:** `Mid ± (slippage_pct_of_spread * (Natural - Mid))`.
3. **Stale Quote Protection:**
   * Optionally ignore quotes where any leg has `bid <= 0` or `ask <= bid`.
   * Support `min_persistence_seconds`: a stop-loss or take-profit trigger must remain breached for N consecutive seconds (or samples) before firing, preventing single-tick quote glitches from stopping out a trade.
4. **Resolution Comparison Metadata:**
   * Every backtest result must carry its `resolution` metadata. When resolution > `1s`, flag results with a `coarse_data_warning: true` indicator noting that intrabar spikes and bid-ask blowouts may be smoothed out.

---

## 5. Required API Endpoints
* `GET /api/strategies` — List saved strategy blueprint JSONs (include presets: Put Credit Spread, Call Debit Spread, Iron Condor, Iron Butterfly).
* `POST /api/strategies` — Validate and save a new/edited blueprint.
* `POST /api/backtest` — Run a backtest given `{ strategy_id | blueprint, start_date, end_date, resolution, execution_model }`. Returns summary stats (win rate, net P&L, max drawdown, avg slippage impact), equity curve, and list of trades.
* `GET /api/trades/{trade_id}/ticks?resolution=1s` — Return tick-by-tick spread price (`mid`, `natural`, `modeled`), underlying price, and individual leg `bid`/`ask` quotes for playback.

---

## 6. Frontend UI Requirements
1. **Strategy Builder Sidebar:**
   * Dropdown to load presets (Vertical Put, Vertical Call, Iron Condor, Iron Butterfly).
   * Dynamic leg list where users can add/remove legs, change `BUY/SELL`, `CALL/PUT`, `qty`, and selector rules.
   * Toggleable raw **JSON Blueprint Viewer/Editor** kept in sync with the UI.
2. **Simulation & Execution Controls:**
   * Data Resolution toggle: `1s`, `15s`, `1m`, `5m`.
   * Pricing Mode selector: `Mid`, `Modeled (Slippage %)`, `Natural (Worst Case)`.
   * Stale Quote Filter toggle + persistence seconds input.
   * Entry/exit rule sliders (take profit %, stop loss multiple, time stop).
3. **Main Workspace:**
   * **Coarse Resolution Banner:** Displays prominently whenever resolution > `1s`, warning that intrabar spikes and brief bid-ask blowouts are hidden.
   * **Summary KPI Strip:** Net P&L, Win Rate, Max Drawdown, Slippage Drag ($ vs Mid), Exit Trigger Count.
   * **Spread Price & Execution Chart:** Plots the active trade's `mid`, `modeled`, and `natural` curves alongside take-profit and stop-loss threshold lines. Include an optional ghost overlay of the `1s` path when viewing coarser resolutions.
   * **Tick-by-Tick Trade Playback Scrubber:** Slider that steps through any selected trade timestamp-by-timestamp, displaying live individual leg bids/asks, spread width, and current P&L at that exact second.

---

## 7. Build Phases (Start Here)
1. **Phase 1:** Scaffold repo (`/backend`, `/frontend`), implement the `StrategyBlueprint` Pydantic models, leg resolver, and 1-second synthetic options quote generator (include realistic bid-ask widening during volatility spikes and occasional stale `$0.00` bids).
2. **Phase 2:** Build the event-driven backtest engine supporting `1s`/`15s`/`1m`/`5m` downsampling, multi-price calculation (`mid`/`natural`/`modeled`), and stale quote filtering, plus unit tests verifying math on arbitrary leg combinations.
3. **Phase 3:** Build the FastAPI endpoints and React UI with the leg builder, JSON editor, coarse-data warning banner, chart, and playback scrubber.
4. **Phase 4:** Implement the `DataProvider` interface stubs for Theta Data / Databento + DuckDB/Parquet loader.
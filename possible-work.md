# Possible work to hand to offline LLMs

## 1. Assessment

Choose tasks that can be proved offline by running the tests. The best candidates are listed below, with the ones that suit an unsupervised LLM first.

**First check:** the `make-zip/spreadlab.zip` leaves out `node_modules` and `.venv`. With no internet, the LLM can't install anything. Hand over a copy with `backend/.venv` and `frontend/node_modules` already in place, or give it only backend tasks and make sure `uv run pytest` works offline. Note that numpy, pandas, polars, duckdb and pyarrow are **not** installed in the backend venv, so every prompt below says "standard library only".

### Good fits
1. **Speed up 1-second scanning.** It's a known limitation, and a successful result is easy to measure. Backtest results must be byte-for-byte identical, the existing tests must pass, and a timed run must get faster. It's low risk and a clean comparison across LLMs.
2. **Short-strike-touch exit** and **stops on the underlying.** Both are in the "Left out" list. Each is a self-contained engine rule. Quotes already carry the underlying price, so the data is there. Spec the new field names, semantics and tests up front.
3. **The offline half of #16.** Skip the Alpaca download. Ask for:
   - the generator taking an external price series per day
   - a seeded 1-second fill between minute bars, pinned to each bar's open, high, low and close
   - forward-filling gaps
   - an implied-volatility option (flat, or a daily series)
   - a reader for a small local CSV fixture
4. **#15 multi-day positions.** This is the most valuable and the riskiest. Split it into several jobs: an audit of single-day assumptions, the calendar and continuous overnight path, holding positions across days, and the new exit rules. It's a good stress test, and the first parts are easy to review.
5. **Planning and review tasks.** These are safe to discard. Examples: a design for decision-point alerts, an adversarial review of the stop-loss change, or finding missing tests.

### Poor fits
- Anything needing the network or credentials: the real Alpaca or Schwab loaders, vendor adapters.
- Anything that can't be checked offline: CI, phone layout, the UI beyond a type check, and frontend unit tests (they need `npm install`).
- Vendor terms and pricing, which need the web.

### Tips for the prompts
- **Missing docs.** Without `OVERVIEW.md` the LLM must infer conventions from code. State the key ones: a negative entry price means a credit, P&L is (close price − entry price) × 100, and the spread type is decided at entry. The shared primer below does this.
- **Success criteria.** Make the criteria concrete tests, and require the LLM to report the pytest output.
- **Comparison.** Give each LLM an identical copy and the same prompt so results are comparable.
- **Known trap.** Exit thresholds can tie on floating-point values, which burned one of my tests. Warn them about it.
- **Scope.** Say not to touch the stop-loss field names or the presets.

## 2. Task index and staging

Run stages in order within a letter. Items with different letters are independent unless the "Needs" column says otherwise. Give every LLM a **fresh copy** of the code, and paste the shared primer (section 3) above its prompt.

| ID | Task | Kind | Needs | Judged by |
|----|------|------|-------|-----------|
| A1 | Profile 1-second scanning | read-only report | none | numbers in the report |
| A2 | Golden-output harness | tests only | none | harness passes on unmodified code |
| A3 | Optimize 1-second scanning | code | A2 | harness identical, pytest, speedup |
| B1 | Short-strike-touch exit | code | none | new tests + pytest |
| C1 | Underlying-move stop | code | none | new tests + pytest |
| D1 | Generator accepts external underlying paths | code | none | new tests + pytest |
| D2 | Minute bars to 1-second path | code (new module) | none | property tests |
| D3 | Implied-volatility models | code | none | new tests + pytest |
| D4 | Local CSV loader + provider selection | code | D1, D2, D3 | new tests + pytest |
| E0 | Audit single-day assumptions | read-only report | none | report |
| E1 | Trading calendar + continuous synthetic days | code | none | new tests + pytest |
| E2 | Hold positions across days | code | E1 | new tests + pytest |
| E3 | Multi-day exit rules | code | E2 | new tests + pytest |
| E4 | Multi-day results, ticks and API | code | E3 | new tests + pytest |
| F1 | Adversarial review of the stop-loss code | read-only report | none | reproducers |
| F2 | Design: decision-point alerts | plan only | none | the document |
| F3 | Find missing tests, then write them | report, then tests | none | pytest |
| G1 | Reject unknown underlyings | code | none | new tests + pytest |
| G2 | Safe writes for saved strategies | code | none | new tests + pytest |

Suggested first experiment: **A1, then A2, then A3** (a clean three-step chain with a measurable result), plus **B1** and **C1** as independent comparisons across LLMs.

## 3. Shared primer (paste above every prompt)

````
You are working on SpreadLab, an options-spread backtester, in a copy of the repo with no git history and no documentation files. You have NO internet access. Do not try to install packages or call any external service. Use only the Python standard library plus what is already installed in `backend/.venv` (fastapi, pydantic v2, uvicorn, httpx, pytest). numpy, pandas, polars, duckdb and pyarrow are NOT available.

LAYOUT
- backend/src/spreadlab/: api.py (FastAPI routes), chain.py (Contract, Quote, ChainEntry), engine.py (the backtest engine), models.py (pydantic blueprint models, extra fields forbidden), pricing.py (spread prices), provider.py (the QuoteProvider protocol), resolver.py (turns blueprint legs into concrete contracts), results.py (Trade, BacktestResult), storage.py (saved strategies), synthetic.py (the synthetic quote generator), presets/*.json.
- backend/tests/: pytest tests. tests/test_engine.py has a `Stub` provider that serves scripted quotes with hand-computed expectations; use it as the model for new engine tests.
- frontend/ is a Next.js app. Do not change it unless your task says so.
- Run the tests with: cd backend && uv run pytest -q   (if uv cannot run offline, use: cd backend && .venv/bin/python -m pytest -q)

CONVENTIONS YOU MUST KEEP
- A leg's signed quantity is +qty for BUY and -qty for SELL. A spread's price is the sum of signed leg prices. The ENTRY PRICE IS NEGATIVE FOR A CREDIT SPREAD (credit received) and positive for a debit spread. A trade is a credit or debit spread depending on the sign of its entry price, decided at entry.
- P&L in dollars = (close price - entry price) * 100 (the contract multiplier). Pricing modes are "mid", "modeled" and "natural"; Trade.entry_credit = -entry_price.
- B means |entry price| per share. take_profit_pct fires when P&L >= take_profit_pct * B. Credit spreads use credit_stop_loss_multiple N (N > 1), which fires when P&L <= -(N-1) * B, i.e. when buying the spread back costs N times the credit. Debit spreads use debit_stop_loss_pct (0 < pct <= 1), which fires when P&L <= -pct * B. Setting the field for the wrong spread type raises StopRuleError. Do NOT rename or change these fields.
- Engine phases: a scan phase (_run_day / _try_enter) steps through the entry window at the chosen resolution, resolves legs and enters; a position phase (_run_position) streams only the open contracts until an exit fires. Stop loss wins over take profit on the same sample. A stale-quote filter (ignore bid <= 0 or ask <= bid) and a persistence streak (min_persistence_seconds) apply to exits.
- Resolutions: "1s", "15s", "1m", "5m", "1d" (models.RESOLUTION_SECONDS). Positions are currently INTRADAY ONLY: anything still open at the last tick of its entry day is closed there with exit reason "end_of_data".
- The provider protocol (provider.py) is: trading_days(start, end), session_bounds(day), get_chain(ts, dte=0), get_leg_quotes(start_ts, end_ts, contract_ids, resolution_seconds=1). The engine must keep working with any object that implements it (the test Stub does).
- The synthetic generator (synthetic.py) is a pure function of (seed, day, contract, second): 23,400 one-second samples per session (09:30-16:00), SPX near 5800, strikes every 5 points, 40 strikes each side, Black-Scholes prices with skew and volatility spikes, 0.4% stale $0.00 bids. Contract ids look like SPX_20260105_C_00580000.

RULES
1. All existing tests must still pass when you are done. Do not delete or weaken existing tests to make them pass.
2. Add new tests for what you build, in backend/tests/. Tests must make no network calls and be deterministic.
3. Floating-point trap: a P&L that equals an exit threshold exactly may not trigger because of rounding. Build test scenarios whose expected values are not exact ties.
4. Do not touch the presets, the stop-loss field names, or the frontend unless your task says so.
5. Keep changes focused. Do not refactor unrelated code.
6. There is no git, so end your answer with a report containing: (a) every file you created or changed, (b) the tests you added, (c) the full final pytest summary line(s), (d) every design decision you made where the task left a choice, (e) anything you did not finish or are unsure about.

YOUR TASK:
````

## 4. Prompts

### A. Speed up 1-second scanning

Known limitation: when entry conditions rarely pass, the scan phase rebuilds a full chain every second (about 162 contracts, each priced with Black-Scholes and wrapped in a pydantic model). Baseline timings from this repo are in the "Measured baseline" note under A1.

#### A1. Profile (read-only)

````
TASK A1 — Profile 1-second scanning. Do NOT change any file in the repo.

Goal: find out where the time goes when a backtest scans at 1-second resolution and the entry conditions rarely pass.

Steps:
1. Write a small benchmark script OUTSIDE the repo (for example in a scratch directory) that runs run_backtest from spreadlab.engine at resolution "1s" with keep_ticks=False against SyntheticQuoteGenerator(seed=42) for 2026-01-05 to 2026-01-09, using the iron_condor preset (backend/src/spreadlab/presets/iron_condor.json). Run two scenarios: (a) the preset as is (enters early), (b) the same preset with entry_rules.min_credit set to 99.0 so it never enters and scans the whole entry window every day.
2. Profile scenario (b) with cProfile for ONE trading day (to keep it short) and list the top 10 functions by cumulative and by own time.
3. Count how many times get_chain is called, how many Quote and ChainEntry and Contract objects are created, and how many Black-Scholes evaluations happen per scanned second.
4. Propose a ranked list of optimizations. For each: expected gain, risk to result identity (backtest output must stay byte-for-byte identical), and which files it touches. Ideas to evaluate (do not assume they are right): cache per-day constants, cache Contract objects and ids, avoid building pydantic objects on the hot path, compute only the strikes a blueprint can select, skip resolve_legs work when the entry window or min_credit can already be ruled out, reuse the chain across identical seconds.

Deliver a written report only, with the measured numbers. No code changes in the repo.
````

> **Measured baseline** (iron_condor preset, `SyntheticQuoteGenerator(seed=42)`, resolution `1s`, `keep_ticks=False`, 2026-01-05 to 2026-01-09, on this machine):
>
> | Scenario | Time | Trades |
> |---|---|---|
> | Enters early (preset as is) | about 7.2 s | 5 |
> | Never enters (`min_credit` = 99.0), 5 days | about 288 s | 0 |
> | Never enters, 1 day | about 55 s | 0 |
>
> The never-enters case is the slow one: about 55 s per day of scanning. A good A3 result brings it down by at least 3x.

#### A2. Golden-output harness (tests only)

````
TASK A2 — Build a golden-output harness BEFORE any optimization. Do not change any code under backend/src/.

Goal: a test that proves a backtest's complete output is unchanged, so a later optimization can be verified.

Steps:
1. Write a helper that runs run_backtest with SyntheticQuoteGenerator for a matrix of cases and reduces each result to a deterministic, comparable form (use result.model_dump(mode="json") with keep_ticks=True for the small cases, and a stable hash such as sha256 of a canonical JSON dump, sort_keys=True, for each case). The matrix must include: each of the four presets (backend/src/spreadlab/presets/*.json); seeds 1 and 42; resolutions "1s", "1m" and "5m"; a 2-day range starting 2026-01-05; plus one case with a stale_quote_filter enabled and one case with min_credit set so high that nothing enters.
2. Run the harness against the CURRENT, unmodified code and store the expected hashes in a JSON file under backend/tests/golden/. Add backend/tests/test_golden.py that recomputes the hashes and compares them with the stored file. Keep total runtime under about 90 seconds (use short ranges at 1s resolution).
3. Add a way to regenerate the golden file deliberately (for example running the module with --update), and make the test fail with a clear message when output changes.

The golden file must be created from the unmodified code. Report the runtime of the new test.
````

#### A3. Optimize (needs A2)

````
TASK A3 — Make 1-second scanning faster WITHOUT changing any output. A golden-output test exists at backend/tests/test_golden.py with stored hashes in backend/tests/golden/. It must keep passing UNCHANGED (do not regenerate the golden file).

Goal: at least 3x faster on this scenario, measured before and after with the same script: iron_condor preset, entry_rules.min_credit = 99.0 (never enters, scans the whole entry window), SyntheticQuoteGenerator(seed=42), resolution "1s", keep_ticks=False, dates 2026-01-05 to 2026-01-09. Report before and after wall-clock times.

Constraints:
- Backtest output must remain identical (golden test + the whole existing suite).
- The QuoteProvider protocol and the engine's use of it must not change for other providers: the test Stub in backend/tests/test_engine.py must still work with no changes.
- Do not change blueprint models or the API.
- Prefer caching and avoiding repeated work in synthetic.py and the scan path in engine.py/resolver.py over clever rewrites. Any cache must be deterministic and bounded in memory (a 5-day 1-second run must not use hundreds of MB more).

Add tests for any new caching behavior (for example, that repeated get_chain calls at the same second return equal results). Include the before/after timings in your report.
````

### B. Short-strike-touch exit

#### B1. Implement

````
TASK B1 — Add a "short strike touch" exit rule.

Behavior: for a position that has SELL legs, exit as soon as the underlying price touches or passes the strike of ANY sold leg, regardless of what the spread is worth:
- a sold PUT leg is touched when the underlying price <= that leg's strike;
- a sold CALL leg is touched when the underlying price >= that leg's strike.
For an iron condor with two sold legs, either side touching triggers the exit.

Specification:
1. models.ExitRules gets a new optional field `short_strike_touch: bool = False`. Update nothing else in the schema.
2. A new exit reason "short_strike_touch" is added to results.ExitReason.
3. The underlying price at each sample is the `underlying_price` of the first resolved leg's Quote (the same value the tick records already use). The entry sample is never an exit.
4. The touch must obey the same stale-quote filter and persistence streak as the stop loss: when the filter is on, a touch only fires after it has persisted for the required number of consecutive valid samples (reuse the existing streak logic in engine._run_position; ignore invalid samples the same way).
5. Priority when several rules fire on the same sample: stop_loss, then short_strike_touch, then take_profit. Time stop behaves as it does today.
6. If short_strike_touch is True but the position has no SELL legs (a pure debit position), raise a ValueError subclass in the same style as StopRuleError (name it ShortStrikeTouchError) and make the API return HTTP 422 with the message, the same way StopRuleError is handled in api.py.
7. Add `short_strike_touch` handling to the blueprint JSON only; do not change presets or the frontend.

Tests (use the Stub provider in backend/tests/test_engine.py; note Stub quotes carry underlying_price 5810.0 — extend the Stub or write a similar one so you can script the underlying price over time): touch on a sold put; touch on a sold call in an iron condor; no touch when the price stays outside; persistence streak with the stale filter on; priority against stop_loss and take_profit on the same sample; the error for a position with no sold legs; API returns 422 for it. Remember rule 3 (no exact ties).
````

### C. Stop on the underlying's move

#### C1. Implement

````
TASK C1 — Add an exit rule that closes a position when the UNDERLYING moves a set percentage away from where it was at entry.

Specification:
1. models.ExitRules gets two new optional fields: `underlying_stop_down_pct: float | None` and `underlying_stop_up_pct: float | None`. Each must be > 0 and < 1 when set (for example 0.004 means 0.4%).
2. The reference price is the underlying price at the entry sample (the `underlying_price` of the first resolved leg's Quote at entry_ts). The rule fires when the underlying price <= entry_reference * (1 - underlying_stop_down_pct), or >= entry_reference * (1 + underlying_stop_up_pct).
3. The rule uses the same stale-quote filter and persistence streak as the stop loss (reuse the logic in engine._run_position). The entry sample is never an exit.
4. New exit reason "underlying_stop" is added to results.ExitReason.
5. Priority when several rules fire on the same sample: stop_loss, then underlying_stop, then take_profit. Time stop is unchanged.
6. The new fields work for credit and debit spreads alike (they do not depend on spread type).
7. Do not change presets, the stop-loss fields, or the frontend.

Tests (extend or copy the Stub in backend/tests/test_engine.py so the scripted underlying price can change over time): down-move fires; up-move fires; no fire when the move is smaller; persistence streak with the stale filter on; priority against stop_loss and take_profit; both fields unset keeps current behavior; field validation bounds (0, negative, 1.0 rejected). Remember rule 3 (no exact ties).
````

### D. Real underlying prices into the generator (offline half of issue #16)

Run D1, D2 and D3 independently, then D4 (which uses all three). No network is involved anywhere; fixtures are generated by the tests themselves.

#### D1. External underlying paths

````
TASK D1 — Let SyntheticQuoteGenerator use a supplied underlying price series instead of its random walk.

Specification:
1. Add an optional constructor argument `underlying_paths: dict[date, list[float]] | None = None`. Each list has exactly SESSION_SECONDS (23,400) prices, index 0 = 09:30:00. Reject wrong lengths, non-positive or non-finite prices with a ValueError.
2. When a day has a supplied path, use it instead of generating one. The path replaces `_Session.path`. Days without a supplied path keep the current random-walk behavior ONLY when `underlying_paths` is None. When `underlying_paths` is given, trading_days(start, end) returns only weekdays that have a supplied path, and get_chain/get_leg_quotes/session_bounds for a day without a path raise KeyError.
3. Volatility "stress" for a supplied path is derived from the path itself, because there are no seeded spikes: stress(idx) = min(1.0, |price[idx] - price[idx-60]| / price[idx] / 0.001) for idx >= 60, and 0.0 for idx < 60 (so a 0.1% move in 60 seconds is full stress).
4. The strike grid must follow the day's prices: when a path is supplied, strikes() for that day is centered on round(price[0] / strike_step) * strike_step with `strikes_each_side` strikes each side. strikes() currently takes no argument — add an optional `day` argument, keep the no-argument behavior when no external paths are used, and update _parse_contract and get_chain to use the per-day grid.
5. Everything else (Black-Scholes pricing, skew, spreads, stale bids, contract id format) stays as is. With underlying_paths=None the generator's output must be IDENTICAL to today's (existing tests prove it).

Tests: a flat path produces the expected at-the-money prices; a supplied path is reflected in Quote.underlying_price; wrong-length and bad-value paths are rejected; days without a path are excluded from trading_days and raise KeyError otherwise; the strike grid moves with a path that opens at 6100; the stress rule widens bid-ask after a sharp move; the default (None) behavior is unchanged.
````

#### D2. Minute bars to a 1-second path

````
TASK D2 — Add a new module backend/src/spreadlab/bars.py that turns 1-minute OHLC bars into a deterministic 1-second price path.

Specification:
1. A dataclass `Bar` with fields: open, high, low, close (floats). A function `bars_to_seconds(bars: list[Bar], seed: int | str) -> list[float]`.
2. Input is exactly 390 bars (one per minute, 09:30 to 15:59); anything else raises ValueError, as do non-finite values or bars where low > min(open, close) or high < max(open, close) or low > high.
3. Output has exactly 23,400 prices: 60 per bar, in order.
4. Within each minute the path must: start at the bar's open (second 0 of that minute), end at the bar's close (second 59), never leave [low, high], and touch both the high and the low at least once (at seeded, distinct seconds when possible). Between the pinned points use a seeded, bounded random walk (Brownian-bridge style) that is clipped into [low, high]. Use random.Random(f"{seed}:{minute_index}") so each minute is independent of the others and the whole result is deterministic.
5. A bar's first second starts at its own open even if it differs from the previous bar's close (real data gaps are allowed).
6. Standard library only.

Tests (property-style, run over many random valid bars): length 23,400; every minute starts at open, ends at close, stays within [low, high], touches high and low; determinism for the same seed; different seeds give different interiors; invalid input is rejected; a flat bar (all four prices equal) gives a flat minute.
````

#### D3. Implied-volatility models

````
TASK D3 — Let the synthetic generator take its base implied volatility from a daily series.

Specification:
1. SyntheticQuoteGenerator's `base_iv` argument currently is a float (default 0.16). Make it accept either a float or a `dict[date, float]` mapping a calendar date to that day's base implied volatility (a number like 0.18 for 18%).
2. For a dict, a day uses its own entry; if the day has none, use the most recent EARLIER date's value (forward-fill); if there is no earlier date at all, raise ValueError with a clear message. Values must be positive and finite, else ValueError.
3. The skew and stress adjustments in _quote still apply on top of the day's base value (iv = base * (1 - 0.8*moneyness) * (1 + 0.6*stress), floored at 0.05).
4. Add a small helper in a new module backend/src/spreadlab/iv.py: `vix_to_base_iv(vix_by_date: dict[date, float]) -> dict[date, float]` converting VIX-style quotes (for example 18.4) into base implied volatilities (0.184). Reject non-positive values.
5. With a float, behavior must be IDENTICAL to today's (the existing tests prove it).

Tests: the float path is unchanged; a dict gives different prices on different days; forward-fill over a weekend; ValueError before the first date; ValueError for bad values; vix_to_base_iv conversion and rejection.
````

#### D4. Local CSV loader and provider selection (needs D1, D2, D3)

````
TASK D4 — Load real-looking bar data from a local directory and select the provider with environment variables. The previous work is in place: SyntheticQuoteGenerator accepts `underlying_paths` and a dict `base_iv`; bars.bars_to_seconds exists; iv.vix_to_base_iv exists.

Specification:
1. New module backend/src/spreadlab/local_data.py with `load_generator(data_dir: Path, symbol: str, seed: int = 42, **generator_kwargs) -> SyntheticQuoteGenerator`.
2. Directory layout it reads: `<data_dir>/<SYMBOL>/<YYYY-MM-DD>.csv` with header `ts,open,high,low,close,volume` and one row per minute (390 rows, 09:30 to 15:59, ts like 2026-01-05T09:30:00). An optional `<data_dir>/vix_daily.csv` with header `date,close` supplies the daily implied volatility via vix_to_base_iv; without it use a flat 0.16.
3. Days with a bad file (wrong row count, missing minutes, unparsable numbers, bad OHLC) are SKIPPED with a warning recorded in a `skipped_days: dict[date, str]` attribute on the returned generator (set it on the instance), not a crash. A directory with no valid days raises ValueError.
4. The generator is built with strike_step and base price suitable for the symbol: default strike_step 1.0 for "SPY", 5.0 for "SPX", otherwise 1.0; allow overrides through generator_kwargs. Use the symbol as the `underlying` name (contract ids become SPY_20260105_C_...).
5. Provider selection in backend/src/spreadlab/api.py `_provider(seed)`: environment variable SPREADLAB_PROVIDER = "synthetic" (default) or "local_bars". For "local_bars", SPREADLAB_DATA_DIR is the data directory and SPREADLAB_SYMBOL (default "SPY") the symbol. Unknown values or a missing data dir raise a clear error (HTTP 500 with a readable message is fine). Load the generator once and cache it (it can be slow to build); synthetic behavior and its per-seed cache are unchanged. The standard library `csv` module only.
6. The blueprint's `underlying` field is unchanged by this task.

Tests: build a tiny fixture directory inside tmp_path from code (a couple of days of generated bars written as CSV); loading works; a bad day is skipped and reported; an empty directory raises; the API test client runs a backtest with SPREADLAB_PROVIDER=local_bars (use monkeypatch.setenv) and with the default; vix_daily.csv changes option prices; the default provider is untouched.
````

### E. Multi-day positions (issue #15)

Stage E0 first. E1 to E4 build on each other.

#### E0. Audit single-day assumptions (read-only)

````
TASK E0 — Audit the code for single-day assumptions. Do NOT change any file in the repo.

Context: today a position is closed at the end of its entry day. We will let positions stay open across several trading days (for example a 45-day-to-expiry spread).

Read engine.py, synthetic.py, provider.py, resolver.py, api.py, results.py and the tests. Produce a report listing EVERY place that assumes one trading day, for example: where the position phase asks the provider for quotes using only the entry day; where `session_last` is passed around; how trade ticks are re-sampled; how the synthetic generator parses contract ids against one day; how DTE is computed; what the API limits; how time_stop is interpreted; how `end_of_data` is assigned; how equity curves and summaries use exit timestamps. For each place give file and function, what it assumes, and what would have to change. Then propose an order of changes that keeps all existing tests passing at every step, and list the risks (for example behaviors that existing tests lock in).

Deliver a written report only.
````

#### E1. Calendar and continuous synthetic days

````
TASK E1 — Add a US market trading calendar and optional continuous underlying prices across days to the synthetic market.

Specification:
1. New module backend/src/spreadlab/calendar.py with `is_trading_day(d: date) -> bool` and `trading_days(start: date, end: date) -> list[date]` (inclusive). A day is closed on weekends and on NYSE full-day holidays: New Year's Day (NYSE observance rule for every fixed-date holiday: one falling on a Saturday is observed on the preceding Friday and one falling on a Sunday on the following Monday, EXCEPT New Year's Day on a Saturday, which is not observed on any other day), Martin Luther King Jr. Day (3rd Monday of January), Washington's Birthday (3rd Monday of February), Good Friday (compute Easter with the standard anonymous Gregorian algorithm), Memorial Day (last Monday of May), Juneteenth (June 19, from 2022), Independence Day (July 4), Labor Day (1st Monday of September), Thanksgiving (4th Thursday of November), Christmas (December 25). Early-close days are ignored (treated as normal days). Standard library only.
2. SyntheticQuoteGenerator.trading_days uses the calendar (so Jan 1, 2026 and other holidays are excluded). Check that existing tests that use 2026-01-05 and 2026-01-06 still pass.
3. New constructor option `continuous_days: bool = False`. When False, behavior is IDENTICAL to today's (each day's path is independent). When True, a trading day's opening price equals the PREVIOUS trading day's last price plus a seeded overnight gap (gauss with sigma 0.15% of the previous close, from random.Random(f"{seed}:gap:{day.isoformat()}")), and the day's intraday walk starts from that opening price. To stay a pure function of (seed, day) regardless of the order days are queried, compute the chain of days forward from a fixed anchor trading day (use date(2025, 1, 2) as the anchor with open = base_price) and cache the results; querying a day before the anchor raises ValueError.
4. In continuous mode keep the strike grid, spikes and everything else as they are, but make the strike grid for a day centered on that day's opening price (rounded to strike_step) so deep price drifts still have strikes.

Tests: holidays for 2025 and 2026 (list the exact expected closed weekdays, including Good Friday 2025-04-18 and 2026-04-03, and an observed holiday such as 2026-07-03); trading_days counts for a known month; continuous mode is deterministic and independent of query order; overnight gaps exist (open != previous close) but are bounded; default mode unchanged.
````

#### E2. Hold positions across days (needs E1)

````
TASK E2 — Let a position stay open across trading days. The calendar and continuous synthetic days from E1 exist.

Specification:
1. Positions are no longer closed at the end of their entry day. They stay open through following trading days (per the provider's trading_days) until an exit rule fires, the earliest expiration among the position's legs is reached, or the data runs out.
2. EXPIRY: at the close (last sample) of the day the earliest-expiring leg expires, the position is closed with exit reason "expired" (add it to results.ExitReason). Mark it at the closing sample like any other forced close. Positions can never outlive their earliest-expiring leg.
3. DATA RUNS OUT: if the provider has no further trading day before expiry and no rule fired, close at the last available sample with "end_of_data" (as today).
4. The existing intraday behavior must be unchanged for 0DTE blueprints: their legs expire the same day, so they close on the entry day at the last sample — the exit reason for that case must stay "end_of_data" exactly as today so existing tests and golden outputs still pass. (Use "expired" only when the position was held past its entry day and reached expiry.)
5. The provider protocol: get_leg_quotes(start_ts, end_ts, ...) must accept a range that spans several days. Update SyntheticQuoteGenerator.get_leg_quotes to return samples for every trading day in the range (skipping closed days) on the resolution grid within each day's session; contract ids are parsed against the contract's own expiration, so DTE must be computed per sample day, not from start_ts alone (time to expiry shrinks as days pass). Update the test Stub in backend/tests/test_engine.py ONLY if needed and keep it backward compatible.
6. Sampling for a multi-day hold: for resolutions finer than "1d", the grid applies within each day's session. For resolution "1d" there is one sample at each day's last tick (session close) after the entry sample.
7. Scanning at resolution "1d": scan once per day at the start of the entry window. max_trades_per_day and max_concurrent_positions keep their meaning (concurrent counts positions still open at that time, including ones carried from earlier days).
8. Persistence streaks and stale-quote handling carry over across days without resetting at the day boundary except that a new day's first sample continues the streak count.
9. Do not add new exit rules in this task (that is E3). time_stop semantics are unchanged for now.

Tests: a 3-day-DTE credit spread is held overnight and expires with reason "expired" with correct P&L; a stop loss fires on day 2; a take profit fires on day 3; data running out closes with end_of_data; 0DTE results are identical to before (existing tests); a weekend/holiday between days is skipped; resolution "1d" produces one sample per day; DTE shrinks across days (option value decays in a constant-underlying scripted market). Add a multi-day test Stub or extend the existing one.
````

#### E3. Multi-day exit rules (needs E2)

````
TASK E3 — Add exit rules that make sense for multi-day holds. Multi-day positions from E2 exist.

Specification:
1. models.ExitRules gets two new optional fields: `close_at_dte: int | None` (>= 0) and `max_days_held: int | None` (>= 1).
2. close_at_dte = N closes the position at the first sample on or after the START of the trading day on which the position's earliest-expiring leg has N calendar days or fewer to expiration (DTE counted as expiration date minus the sample's calendar date). Example: a 45DTE position with close_at_dte=21 closes on its first sample of the day when DTE reaches 21 (or the first trading day after, if that day is closed). Exit reason "dte_exit".
3. max_days_held = N closes the position at the first sample on or after the start of the Nth trading day after the entry day. Exit reason "max_days_held".
4. `time_stop` (time of day) now applies ONLY on the position's expiry day (the day its earliest leg expires). For a 0DTE position that is the entry day, so current behavior is unchanged. Document this in a code comment.
5. Priority on the same sample: stop_loss, then take_profit, then dte_exit/max_days_held, then time_stop.
6. Stale-quote handling: the new rules fire on the first VALID sample at or after the trigger when the stale filter is on (like time_stop does today).
7. Add the new exit reasons to results.ExitReason. Do not change presets or the frontend.

Tests: close_at_dte on a 45-day contract with a holiday on the trigger day; max_days_held across a weekend; time_stop does nothing before the expiry day for a multi-day position but still works for 0DTE; priority rules; stale filter delay; validation bounds; combinations with existing stop/profit rules.
````

#### E4. Results, ticks and API for multi-day trades (needs E3)

````
TASK E4 — Make results, tick re-sampling and the API correct for multi-day trades. Multi-day positions and exit rules (E2, E3) exist.

Specification:
1. results.Trade gets `days_held: int` (trading days between entry day and exit day, 0 for same-day trades). Keep existing fields unchanged.
2. engine.trade_ticks must re-sample a multi-day trade: samples across all days the trade was open, on the requested resolution grid within each day, plus each day's last tick, and the exit sample. A same-day trade must produce exactly what it does today. Guard against huge outputs: if a request would return more than 200,000 ticks, raise a ValueError that the API turns into HTTP 422 with a message suggesting a coarser resolution.
3. api.py: the TicksResponse stop_loss_price / take_profit_price lines stay valid. The date-range limit MAX_RANGE_DAYS (62) applies to the backtest range as today; do not change it.
4. The equity curve and summary use exit timestamps: confirm they work when a trade exits on a later day than it entered (add a test), including max drawdown ordering by exit time.
5. Do not change the frontend. If the TypeScript Trade type in frontend/app/lib/types.ts must gain `days_held: number` to stay accurate, add only that line.

Tests: days_held values; trade_ticks for a 3-day trade at 1m and at 1d (counts and endpoints); a same-day trade is unchanged; the 200,000-tick guard returns 422 through the API; equity curve order with overlapping trades.
````

### F. Planning and review (safe to throw away)

#### F1. Adversarial review of the stop-loss code (read-only)

````
TASK F1 — Review the stop-loss implementation for bugs. Do not change any file under backend/src/.

Read engine.stop_loss_pnl, engine._max_loss_per_share, StopRuleError, how _run_position uses them, api.get_ticks (stop_loss_price) and the ExitRules model. Also read the related tests in tests/test_engine.py and tests/test_api.py.

Find real defects and edge cases, for example: a position whose entry price is exactly zero; a "credit" that is only a credit in one pricing mode (mid vs modeled vs natural) so the spread type flips; the maximum-loss calculation for unusual leg combinations (calendars with different expirations, ratio spreads, multiple legs at the same strike, qty > 1, naked short calls and short puts); whether stop_loss_unreachable can be wrong; how multiplier is applied; slippage effects on the thresholds; the stop-loss price line returned by the API versus the level the engine actually uses.

For each finding: write a failing pytest test that demonstrates it in a NEW file under /tmp or a scratch directory (not in the repo), state expected versus actual, and rate severity. Say clearly which items are bugs and which are judgement calls. Deliver the report only.
````

#### F2. Design: decision-point alerts (plan only)

````
TASK F2 — Write a design document for "decision-point alerts". Do NOT write code or change any file in the repo; deliver the document as your answer.

Background: for credit spreads, a decision point is a price level halfway between the entry underlying price and the sold strike. When the underlying reaches it, a human would stop and decide: close, adjust, or hold. A backtest has no human, so the feature must turn this into something the engine can do.

Read engine.py, models.py, results.py and api.py first. Then write a design that covers: (1) the blueprint fields and exact definition of the decision-point level for put-side, call-side and iron-condor positions, with a worked numeric example; (2) the options for what the engine does when the level is hit, for example flag only (record an event on the trade and keep going), or apply a configurable action (close, or tighten the stop to a given multiple); recommend one and explain the trade-offs; (3) how the event appears in results (new Trade fields, new tick markers) and in the API; (4) how it interacts with the stale-quote persistence streak, stop loss, take profit and the short-strike-touch idea; (5) a test plan with concrete scenarios; (6) a step-by-step implementation plan in small, individually testable pieces; (7) open questions for the product owner.
````

#### F3. Find missing tests, then write them

````
TASK F3a — Test-gap report. Do not change any file in the repo.

Read all code under backend/src/spreadlab/ and all tests under backend/tests/. List behaviors that are NOT covered or only weakly covered by tests, grouped by module, with a one-line example scenario for each. Rank the top 15 by risk (likelihood of a real bug times cost). Include at least: API error handling and validation, storage.py behavior (saving, listing, deleting, preset conflicts), resolver selector edge cases (delta ties, offsets off the chain, mixed DTE legs), pricing.py with unusual books, stale-quote handling at resolution boundaries, summary statistics edge cases (zero trades, one trade, all losers), and synthetic.py determinism and bounds. Deliver the report only.
````

````
TASK F3b — Write the missing tests. You will be given the ranked list from the test-gap report below (paste it here: ______). Write tests for the top 10 items, in new test files under backend/tests/ named test_gap_<area>.py. Tests must pass against the current code. If a test reveals what looks like a real bug, do NOT fix the code: mark the test with @pytest.mark.xfail(reason="...", strict=True), explain the suspected bug in your report, and continue. Do not modify existing tests or any file under backend/src/.
````

### G. Small cleanups

#### G1. Reject unknown underlyings

````
TASK G1 — The blueprint's `underlying` field is ignored today: the synthetic market only has one underlying (SPX by default) and any blueprint runs against it. Make the backtest reject a blueprint whose underlying the provider does not serve.

Specification:
1. SyntheticQuoteGenerator already has an `underlying` attribute (default "SPX"). In api.py's POST /api/backtest, compare the blueprint's `underlying` (case-insensitive, trimmed) with the provider's underlying. If they differ, return HTTP 422 with a message naming both ("blueprint underlying 'TSLA' is not available; this data source serves 'SPX'").
2. The same check in engine.run_backtest for direct callers: raise a ValueError subclass `UnknownUnderlyingError` only when the provider exposes an `underlying` attribute (the test Stub does not, and must keep working unchanged).
3. All four presets use "SPX" and must still run. Strategies saved with another underlying must still be listable and savable; only RUNNING them is rejected.

Tests: matching and mismatching underlyings through the API (422 and message); case-insensitivity; Stub without an underlying attribute is unaffected; the presets still run.
````

#### G2. Safe writes for saved strategies

````
TASK G2 — Make saved-strategy writes safe. Read backend/src/spreadlab/storage.py first. Strategies are stored as JSON files in a directory and there is no protection against two requests writing at once or a crash mid-write.

Specification:
1. Write each strategy atomically: write to a temporary file in the same directory, flush and fsync it, then os.replace it onto the final name. A failure must never leave a partial file under the final name, and temporary files must be cleaned up on error.
2. Serialize writes and deletes within the process with a lock, and use a lock file next to the strategies directory (fcntl.flock on POSIX; if fcntl is unavailable, fall back to the in-process lock only) so two backend processes do not interleave writes.
3. Listing strategies must skip temporary files and must not crash on a corrupt JSON file: skip it and keep going (add a module-level function that returns the names of skipped files so the API or logs can report them).
4. Behavior for valid use must not change (same file names, same errors such as PresetConflict).
5. Standard library only.

Tests: atomicity (simulate a failure between temp write and replace and assert the old file is intact and no temp file remains); concurrent saves from several threads to the same id end with a valid file; listing ignores temp files and corrupt files; existing storage and API tests still pass.
````

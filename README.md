# SpreadLab

SpreadLab is a web app for visually back-testing options spread strategies, such as vertical spreads and iron condors.

> **Status:** The app works end to end on a built-in simulated market. Real market-data providers are not built yet. See [OVERVIEW.md](OVERVIEW.md) for the architecture and known limitations.

## Goals

- **Define spreads with configuration.** Every strategy is a JSON "blueprint": a list of buy and sell legs plus entry and exit rules. Butterflies, calendars, diagonals, ratio spreads and other multi-leg structures should need no changes to the core engine.
- **Work at any data resolution.** The same engine runs on 1-second quotes, 1-minute bars or 5-minute bars. You can screen fast on coarse data, then fine-tune on 1-second data. The app warns you when coarse data may hide short spikes and bid-ask widening.
- **Model realistic fills.** Results can use mid price, a modeled fill with slippage, or the natural (worst-case) price. The engine also filters stale and zero-bid quotes. Trades are exited on take-profit, stop-loss and time-stop rules.

## Getting started

**Requirements:** Python 3.11+ with [uv](https://docs.astral.sh/uv/), and Node.js 20+ with npm.

### Startup

Run the backend and the frontend in two terminals, starting the backend first. The page loads its strategy list from the backend when it opens.

1. **Backend** (API on port 8000):

   ```bash
   cd backend
   uv sync
   uv run uvicorn spreadlab.main:app --reload
   ```

   Check it: `curl http://127.0.0.1:8000/api/health` should return `{"status":"ok"}`.

2. **Frontend** (page on port 3000):

   ```bash
   cd frontend
   npm install
   npm run dev
   ```

3. Open http://localhost:3000, pick a strategy, and press **Run backtest**.

**If port 8000 is already taken**, run the backend on another port and tell the frontend where it is:

```bash
cd backend && uv run uvicorn spreadlab.main:app --reload --port 8001
cd frontend && BACKEND_URL=http://127.0.0.1:8001 npm run dev
```

### Shutdown

1. Press `Ctrl+C` in the frontend terminal, then in the backend terminal.
2. If a terminal is gone and the servers are still running, find them by port and stop the parent process:

   ```bash
   ss -ltnp | grep -E ':(3000|8000)\b'
   kill <pid>
   ```

   With `--reload`, uvicorn runs a reloader process and a worker. Stop the reloader (the parent), or it will start a new worker.

**What survives a restart:** strategies you save are kept as files in `backend/data/strategies/`. Backtest runs are held in memory, so stopping the backend discards them and their trade ids.

### Good to know

- After restarting the frontend, hard-reload any open browser tab (`Ctrl+Shift+R`). A tab left open across a restart can stay stuck on "Loading strategies…".
- Don't run `npm run build` while the dev server is running. Both write to `frontend/.next` and the build breaks the dev server. To build while it runs, use `NEXT_DIST_DIR=.next-build npm run build`.
- Run the backend tests with `cd backend && uv run pytest`.

## Features

- Strategy builder with presets, an editable leg list and a JSON blueprint editor.
- Summary stats: net P&L, win rate, max drawdown and slippage drag.
- A spread price chart with take-profit and stop-loss lines. It can overlay the 1-second price path on coarser runs.
- A tick-by-tick trade playback scrubber that shows each leg's bid and ask.
- A built-in simulated 1-second quote generator, so the app runs and can be demoed without paid data. Using real SPY underlying prices with modeled options is planned (#16); real option quotes are not.

## Tech stack

- **Backend:** Python, FastAPI and Pydantic. A local cache of real underlying history is planned (#16).
- **Frontend:** Next.js and React (TypeScript) with Tailwind CSS.

## Repo contents

| Path | Description |
| --- | --- |
| `backend/` | FastAPI app, backtest engine, simulated market and tests. |
| `frontend/` | Next.js UI. |
| `OVERVIEW.md` | Architecture, status and known limitations. |
| `spreadlab_requirements_spec.md` | Requirements: blueprint format, engine behavior, API, UI and build phases. |
| `spreadlab_options_spread_backtester_prototype.html` | Standalone UI prototype. It runs on simulated data and is not the real app. |

## License

See [LICENSE](LICENSE).

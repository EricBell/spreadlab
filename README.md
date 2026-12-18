# SpreadLab

SpreadLab is a planned web app for visually back-testing options spread strategies, such as vertical spreads and iron condors.

> **Status:** Early planning. There is no working app yet. The repo holds a requirements spec and a clickable HTML prototype.

## Goals

- **Define spreads with configuration.** Every strategy is a JSON "blueprint": a list of buy and sell legs plus entry and exit rules. Butterflies, calendars, diagonals, ratio spreads and other multi-leg structures should need no changes to the core engine.
- **Work at any data resolution.** The same engine runs on 1-second quotes, 1-minute bars or 5-minute bars. You can screen fast on coarse data, then fine-tune on 1-second data. The app warns you when coarse data may hide short spikes and bid-ask widening.
- **Model realistic fills.** Results can use mid price, a modeled fill with slippage, or the natural (worst-case) price. The engine also filters stale and zero-bid quotes. Trades are exited on take-profit, stop-loss and time-stop rules.

## Planned features

- Strategy builder with presets, an editable leg list and a JSON blueprint editor.
- Summary stats: net P&L, win rate, max drawdown and slippage drag.
- A spread price chart with take-profit and stop-loss lines. It can overlay the 1-second price path on coarser runs.
- A tick-by-tick trade playback scrubber that shows each leg's bid and ask.
- A built-in simulated 1-second quote generator, so the app can be built and demoed without paid data. Real providers such as Theta Data or Databento are planned to plug in later.

## Planned tech stack

- **Backend:** Python, FastAPI, and Polars or DuckDB over Parquet quote files.
- **Frontend:** React / Next.js (TypeScript), Tailwind CSS and a charting library.

## Repo contents

| File | Description |
| --- | --- |
| `spreadlab_requirements_spec.md` | Requirements: blueprint format, engine behavior, API, UI and build phases. |
| `spreadlab_options_spread_backtester_prototype.html` | Standalone UI prototype. It runs on simulated data and is not the real app. |

## License

See [LICENSE](LICENSE).

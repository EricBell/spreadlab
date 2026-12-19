import { EXIT_LABEL, money, pct, pnlClass } from "../lib/format";
import type { BacktestResult } from "../lib/types";

export function CoarseBanner({ result }: { result: BacktestResult }) {
  if (!result.coarse_data_warning) return null;
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-warn/30 bg-warn/10 px-4 py-2 text-xs text-amber-300"
    >
      <span>
        <strong>Coarse data.</strong> Intrabar spikes and brief bid-ask blowouts are hidden at this
        resolution, so stops and fills may look better than they would live. Compare against the 1s
        ghost overlay.
      </span>
      <span className="rounded border border-warn/30 bg-warn/15 px-2 py-0.5 font-mono text-[11px]">
        Sampling every {result.resolution}
      </span>
    </div>
  );
}

export function WarningsBanner({ result }: { result: BacktestResult }) {
  if (!result.warnings?.length) return null;
  return (
    <div
      role="alert"
      className="rounded-xl border border-warn/30 bg-warn/10 px-4 py-2 text-xs text-amber-300"
    >
      {result.warnings.map((w) => (
        <div key={w}>{w}</div>
      ))}
    </div>
  );
}

function Kpi({ label, value, sub, tone = "text-white" }: { label: string; value: string; sub?: string; tone?: string }) {
  return (
    <div className="rounded-xl border border-border bg-surface p-3.5">
      <div className="mb-1 text-[11px] uppercase tracking-wider text-slate-400">{label}</div>
      <div className={`font-mono text-xl font-bold ${tone}`}>{value}</div>
      {sub && <div className="mt-1 font-mono text-[11px] text-slate-400">{sub}</div>}
    </div>
  );
}

export function KpiStrip({ result }: { result: BacktestResult }) {
  const s = result.summary;
  const exits = Object.entries(s.exit_counts)
    .map(([k, n]) => `${EXIT_LABEL[k] ?? k} ${n}`)
    .join(" · ");
  return (
    <section className="grid grid-cols-2 gap-3 xl:grid-cols-5" aria-label="Summary">
      <Kpi label="Net P&L" value={money(s.net_pnl, true)} tone={pnlClass(s.net_pnl)} sub={`${s.n_trades} trades · ${result.pricing_mode}`} />
      <Kpi label="Win rate" value={s.n_trades ? pct(s.win_rate) : "–"} />
      <Kpi label="Max drawdown" value={money(-s.max_drawdown)} tone={s.max_drawdown > 0 ? "text-loss" : "text-white"} />
      <Kpi
        label="Slippage drag"
        value={money(-s.total_slippage_drag)}
        tone={s.total_slippage_drag > 0 ? "text-warn" : "text-white"}
        sub={`avg ${money(s.avg_slippage_drag)} per trade vs mid`}
      />
      <Kpi label="Exit triggers" value={String(s.n_trades)} sub={exits || "no trades"} />
    </section>
  );
}

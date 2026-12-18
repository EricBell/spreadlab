"use client";

import { useEffect, useMemo, useState } from "react";
import { clock, epoch, money, pnlClass, price } from "../lib/format";
import type { Trade, TicksResponse } from "../lib/types";
import Chart, { type HLine, type Series } from "./Chart";
import { Card } from "./ui";

interface Props {
  trade: Trade;
  ticks: TicksResponse | null;
  ghost: TicksResponse | null; // the 1s path, when the run is coarser
  loading: boolean;
  error: string | null;
  showGhost: boolean;
  onShowGhost: (v: boolean) => void;
}

const SPEEDS = [1, 5, 20, 60];

export default function TradeWorkspace({ trade, ticks, ghost, loading, error, showGhost, onShowGhost }: Props) {
  const [idx, setIdx] = useState(0);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(5); // samples per second

  const n = ticks?.ticks.length ?? 0;

  // A new trade or new data restarts playback.
  useEffect(() => {
    setIdx(0);
    setPlaying(false);
  }, [trade.id, ticks]);

  useEffect(() => {
    if (!playing || n === 0) return;
    const id = setInterval(() => {
      setIdx((i) => {
        if (i >= n - 1) {
          setPlaying(false);
          return i;
        }
        return Math.min(n - 1, i + Math.max(1, Math.round(speed / 10)));
      });
    }, 100);
    return () => clearInterval(id);
  }, [playing, speed, n]);

  const mode = ticks?.pricing_mode ?? "modeled";

  const series = useMemo<Series[]>(() => {
    if (!ticks) return [];
    const line = (key: "mid" | "modeled" | "natural") =>
      ticks.ticks.map((t) => ({ x: epoch(t.ts), y: t[key] }));
    const out: Series[] = [];
    if (ghost && showGhost) {
      out.push({
        name: "1s path", color: "#94a3b8", dashed: true, width: 1.2, opacity: 0.7,
        points: ghost.ticks.map((t) => ({ x: epoch(t.ts), y: t[mode] })),
      });
    }
    out.push(
      { name: "Natural", color: "#f59e0b", points: line("natural"), width: 1.3 },
      { name: "Mid", color: "#e2e8f0", points: line("mid"), width: 1.3 },
      { name: "Modeled", color: "#38bdf8", points: line("modeled"), width: 1.9 },
    );
    return out;
  }, [ticks, ghost, showGhost, mode]);

  const hlines = useMemo<HLine[]>(() => {
    if (!ticks) return [];
    const out: HLine[] = [];
    if (ticks.take_profit_price != null) out.push({ y: ticks.take_profit_price, color: "#10b981", label: "TP" });
    if (ticks.stop_loss_price != null) out.push({ y: ticks.stop_loss_price, color: "#f43f5e", label: "SL" });
    return out;
  }, [ticks]);

  const cur = ticks?.ticks[Math.min(idx, n - 1)];
  const first = ticks?.ticks[0];

  const scrubTo = (x: number) => {
    if (!ticks) return;
    let best = 0;
    for (let i = 0; i < ticks.ticks.length; i++) {
      if (Math.abs(epoch(ticks.ticks[i].ts) - x) < Math.abs(epoch(ticks.ticks[best].ts) - x)) best = i;
    }
    setIdx(best);
    setPlaying(false);
  };

  return (
    <>
      <Card
        title="Spread price & execution"
        subtitle={`Closing prices per share · negative = credit · ${mode} mode drives TP/SL`}
        actions={
          <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-300">
            <input
              type="checkbox" className="accent-sky-400" checked={showGhost}
              disabled={!ticks?.coarse_data_warning}
              onChange={(e) => onShowGhost(e.target.checked)}
            />
            1s ghost overlay
          </label>
        }
      >
        <div className="p-3">
          {error && <p role="alert" className="mb-2 text-xs text-loss">{error}</p>}
          <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-slate-400">
            <Legend color="#38bdf8" label="Modeled" />
            <Legend color="#e2e8f0" label="Mid" />
            <Legend color="#f59e0b" label="Natural" />
            <Legend color="#10b981" label="Take profit" dashed />
            <Legend color="#f43f5e" label="Stop loss" dashed />
            {ghost && showGhost && <Legend color="#94a3b8" label="1s path" dashed />}
          </div>
          {loading && !ticks ? (
            <div className="flex h-80 items-center justify-center text-sm text-slate-500">Loading ticks…</div>
          ) : (
            <Chart
              height={320}
              label="Spread price chart"
              series={series}
              hlines={hlines}
              cursorX={cur ? epoch(cur.ts) : null}
              onScrub={scrubTo}
              xFormat={(x) => new Date(x).toISOString().slice(11, 19)}
              yFormat={price}
            />
          )}
        </div>
      </Card>

      <Card title="Trade playback" subtitle="Step through the trade sample by sample">
        {ticks && cur && first ? (
          <>
            <div className="flex flex-wrap items-center gap-3 border-b border-border px-4 py-3">
              <button
                onClick={() => (idx >= n - 1 ? (setIdx(0), setPlaying(true)) : setPlaying((p) => !p))}
                aria-label={playing ? "Pause" : "Play"}
                className="flex h-8 w-9 items-center justify-center rounded-lg bg-accent text-base text-slate-900 hover:bg-sky-400"
              >
                <svg viewBox="0 0 24 24" className="h-4 w-4" fill="currentColor" aria-hidden="true">
                  {playing ? (
                    <>
                      <rect x="6" y="4" width="4" height="16" />
                      <rect x="14" y="4" width="4" height="16" />
                    </>
                  ) : (
                    <polygon points="6 3 20 12 6 21" />
                  )}
                </svg>
              </button>
              <div className="flex min-w-[180px] flex-1 flex-col gap-1">
                <input
                  type="range" min={0} max={Math.max(0, n - 1)} value={idx} aria-label="Playback position"
                  onChange={(e) => { setIdx(Number(e.target.value)); setPlaying(false); }}
                  className="w-full accent-sky-400"
                />
                <div className="flex justify-between font-mono text-[10px] text-slate-500">
                  <span>{clock(first.ts)}</span>
                  <span className="font-semibold text-accent">{clock(cur.ts)} (sample {idx + 1}/{n})</span>
                  <span>{clock(ticks.ticks[n - 1].ts)}</span>
                </div>
              </div>
              <div className="flex items-center gap-3 border-l border-border pl-3 font-mono text-xs">
                <div>
                  <div className="text-[10px] uppercase text-slate-500">Spot</div>
                  <div className="font-semibold text-white">{cur.underlying_price.toFixed(2)}</div>
                </div>
                <label>
                  <div className="text-[10px] uppercase text-slate-500">Speed</div>
                  <select
                    value={speed} onChange={(e) => setSpeed(Number(e.target.value))}
                    className="rounded border border-border bg-surface2 px-1.5 py-0.5 text-[11px] text-white"
                  >
                    {SPEEDS.map((s) => <option key={s} value={s}>{s}/s</option>)}
                  </select>
                </label>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-surface2/40 px-4 py-2.5 font-mono text-xs">
              <div className="flex flex-wrap gap-4">
                <span><span className="text-slate-400">Mid:</span> <strong>{price(cur.mid)}</strong></span>
                <span><span className="text-slate-400">Modeled:</span> <strong className="text-accent">{price(cur.modeled)}</strong></span>
                <span><span className="text-slate-400">Natural:</span> <strong className="text-warn">{price(cur.natural)}</strong></span>
                {!cur.valid && <span className="font-sans text-warn">stale/crossed quote</span>}
              </div>
              <span>
                <span className="text-slate-400">P&amp;L now:</span>{" "}
                <strong className={pnlClass(cur.pnl)}>{money(cur.pnl, true)}</strong>
              </span>
            </div>

            <LegTape trade={trade} cur={cur} first={first} />
          </>
        ) : (
          <p className="p-6 text-center text-sm text-slate-500">{loading ? "Loading ticks…" : "No tick data."}</p>
        )}
      </Card>
    </>
  );
}

function Legend({ color, label, dashed }: { color: string; label: string; dashed?: boolean }) {
  return (
    <span className="flex items-center gap-1.5">
      <span
        className="inline-block w-4"
        style={{ borderTop: `2px ${dashed ? "dashed" : "solid"} ${color}` }}
      />
      {label}
    </span>
  );
}

function LegTape({ trade, cur, first }: { trade: Trade; cur: NonNullable<TicksResponse["ticks"][0]>; first: TicksResponse["ticks"][0] }) {
  const firstBy = new Map(first.legs.map((l) => [l.leg_id, l]));
  let totalWidth = 0;
  const rows = trade.legs.map((leg) => {
    const q = cur.legs.find((l) => l.leg_id === leg.leg_id);
    const q0 = firstBy.get(leg.leg_id);
    if (!q || !q0) return null;
    const mid = (q.bid + q.ask) / 2;
    const width = q.ask - q.bid;
    totalWidth += width * leg.qty;
    const sign = leg.action === "BUY" ? 1 : -1;
    const legPnl = sign * leg.qty * (mid - (q0.bid + q0.ask) / 2) * 100;
    return { leg, q, mid, width, legPnl };
  });
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <thead>
          <tr className="border-b border-border bg-base/40 text-[10px] uppercase tracking-wider text-slate-400">
            <th className="px-4 py-2">Leg</th>
            <th className="px-3 py-2">Side / type</th>
            <th className="px-3 py-2 text-right">Strike</th>
            <th className="px-3 py-2 text-right">Bid</th>
            <th className="px-3 py-2 text-right">Ask</th>
            <th className="px-3 py-2 text-right">Mid</th>
            <th className="px-3 py-2 text-right">Width</th>
            <th className="px-4 py-2 text-right">Leg P&amp;L (mid)</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/60 font-mono text-xs">
          {rows.map((r) =>
            r && (
              <tr key={r.leg.leg_id} className={r.q.bid <= 0 ? "bg-warn/10" : ""}>
                <td className="px-4 py-1.5">{r.leg.leg_id}</td>
                <td className={`px-3 py-1.5 ${r.leg.action === "SELL" ? "text-loss" : "text-profit"}`}>
                  {r.leg.action} {r.leg.qty} {r.leg.type}
                </td>
                <td className="px-3 py-1.5 text-right">{r.leg.strike.toFixed(0)}</td>
                <td className="px-3 py-1.5 text-right">{r.q.bid.toFixed(2)}</td>
                <td className="px-3 py-1.5 text-right">{r.q.ask.toFixed(2)}</td>
                <td className="px-3 py-1.5 text-right">{r.mid.toFixed(2)}</td>
                <td className="px-3 py-1.5 text-right">{r.width.toFixed(2)}</td>
                <td className={`px-4 py-1.5 text-right ${pnlClass(r.legPnl)}`}>{money(r.legPnl, true)}</td>
              </tr>
            ),
          )}
        </tbody>
        <tfoot>
          <tr className="border-t border-border text-xs text-slate-400">
            <td colSpan={6} className="px-4 py-1.5 text-right">Total spread width (sum of leg bid-ask)</td>
            <td className="px-3 py-1.5 text-right font-mono text-white">{totalWidth.toFixed(2)}</td>
            <td />
          </tr>
        </tfoot>
      </table>
    </div>
  );
}

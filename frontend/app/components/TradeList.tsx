import { clock, dayOf, epoch, EXIT_LABEL, money, pnlClass } from "../lib/format";
import type { BacktestResult } from "../lib/types";
import Chart from "./Chart";
import { Card } from "./ui";

interface Props {
  result: BacktestResult;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export default function TradeList({ result, selectedId, onSelect }: Props) {
  const equity = result.equity_curve.map((p) => ({ x: epoch(p.ts), y: p.equity }));
  return (
    <Card title="Trades" subtitle="Select a trade to chart and replay it">
      <div className="grid gap-0 lg:grid-cols-[1fr_minmax(0,320px)]">
        <div className="max-h-64 overflow-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead className="sticky top-0 bg-surface text-[10px] uppercase tracking-wider text-slate-400">
              <tr className="border-b border-border">
                <th className="px-4 py-2">Date</th>
                <th className="px-3 py-2">Entry</th>
                <th className="px-3 py-2">Exit</th>
                <th className="px-3 py-2">Reason</th>
                <th className="px-3 py-2 text-right">Credit</th>
                <th className="px-4 py-2 text-right">P&amp;L</th>
              </tr>
            </thead>
            <tbody className="font-mono">
              {result.trades.map((t) => (
                <tr
                  key={t.id}
                  onClick={() => onSelect(t.id)}
                  className={`cursor-pointer border-b border-border/60 hover:bg-surface2/60 ${
                    t.id === selectedId ? "bg-accent/10" : ""
                  }`}
                >
                  <td className="px-4 py-1.5">
                    <button className="text-left" onClick={() => onSelect(t.id)} aria-pressed={t.id === selectedId}>
                      {dayOf(t.entry_ts)}
                    </button>
                  </td>
                  <td className="px-3 py-1.5">{clock(t.entry_ts)}</td>
                  <td className="px-3 py-1.5">{clock(t.exit_ts)}</td>
                  <td className="px-3 py-1.5 font-sans">{EXIT_LABEL[t.exit_reason]}</td>
                  <td className="px-3 py-1.5 text-right">{t.entry_credit.toFixed(2)}</td>
                  <td className={`px-4 py-1.5 text-right font-semibold ${pnlClass(t.pnl)}`}>
                    {money(t.pnl, true)}
                  </td>
                </tr>
              ))}
              {result.trades.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-6 text-center font-sans text-slate-500">
                    No trades. Entry rules (for example min credit) never passed in this range.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
        <div className="border-t border-border p-2 lg:border-l lg:border-t-0">
          <div className="px-2 pb-1 text-[10px] uppercase tracking-wider text-slate-400">Equity</div>
          <Chart
            height={180}
            label="Equity curve"
            series={[{ name: "Equity", points: equity, color: "#38bdf8" }]}
            xFormat={(x) => new Date(x).toISOString().slice(5, 16).replace("T", " ")}
            yFormat={(y) => money(y)}
          />
        </div>
      </div>
    </Card>
  );
}

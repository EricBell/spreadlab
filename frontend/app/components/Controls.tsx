"use client";

import type { Blueprint, PricingMode, Resolution, RunParams } from "../lib/types";
import { btnCls, Card, Field, inputCls } from "./ui";

interface Props {
  blueprint: Blueprint;
  params: RunParams;
  running: boolean;
  onBlueprint: (bp: Blueprint) => void;
  onParams: (p: RunParams) => void;
  onRun: () => void;
}

const RESOLUTIONS: { value: Resolution; label: string }[] = [
  { value: "1s", label: "1s (fine)" },
  { value: "15s", label: "15s" },
  { value: "1m", label: "1m (coarse)" },
  { value: "5m", label: "5m (coarse)" },
];

const PRICING: { value: PricingMode; label: string }[] = [
  { value: "mid", label: "Mid (optimistic)" },
  { value: "modeled", label: "Modeled (slippage %)" },
  { value: "natural", label: "Natural (worst case)" },
];

export default function Controls({ blueprint: bp, params, running, onBlueprint, onParams, onRun }: Props) {
  const em = bp.execution_model;
  const ex = bp.exit_rules;
  const en = bp.entry_rules;
  const stale = em.stale_quote_filter;

  const setEm = (patch: Partial<typeof em>) =>
    onBlueprint({ ...bp, execution_model: { ...em, ...patch } });
  const setEx = (patch: Partial<typeof ex>) => onBlueprint({ ...bp, exit_rules: { ...ex, ...patch } });
  const setEn = (patch: Partial<typeof en>) => onBlueprint({ ...bp, entry_rules: { ...en, ...patch } });

  return (
    <Card title="Simulation & execution" subtitle="Rules are part of the blueprint JSON">
      <div className="flex flex-col gap-3.5 p-4">
        <div className="grid grid-cols-2 gap-2">
          <Field label="Start date">
            <input
              type="date" className={`${inputCls} font-mono`} value={params.start_date}
              onChange={(e) => onParams({ ...params, start_date: e.target.value })}
            />
          </Field>
          <Field label="End date">
            <input
              type="date" className={`${inputCls} font-mono`} value={params.end_date}
              onChange={(e) => onParams({ ...params, end_date: e.target.value })}
            />
          </Field>
          <Field label="Data resolution">
            <select
              className={`${inputCls} font-mono`} value={params.resolution}
              onChange={(e) => onParams({ ...params, resolution: e.target.value as Resolution })}
            >
              {RESOLUTIONS.map((r) => (
                <option key={r.value} value={r.value}>{r.label}</option>
              ))}
            </select>
          </Field>
          <Field label="Market seed">
            <input
              type="number" className={`${inputCls} font-mono`} value={params.seed}
              onChange={(e) => onParams({ ...params, seed: Math.trunc(Number(e.target.value)) || 0 })}
            />
          </Field>
        </div>

        <Field label="Pricing / fill model">
          <select
            className={inputCls} value={em.pricing_mode}
            onChange={(e) => setEm({ pricing_mode: e.target.value as PricingMode })}
          >
            {PRICING.map((p) => (
              <option key={p.value} value={p.value}>{p.label}</option>
            ))}
          </select>
        </Field>

        {em.pricing_mode === "modeled" && (
          <Slider
            label="Slippage (% of bid-ask)" display={`${Math.round(em.slippage_pct_of_spread * 100)}%`}
            min={0} max={100} step={5} value={Math.round(em.slippage_pct_of_spread * 100)}
            onChange={(v) => setEm({ slippage_pct_of_spread: v / 100 })}
          />
        )}

        <div className="flex flex-col gap-3 border-t border-border pt-3">
          <Slider
            label="Take profit (% of credit/debit)" tone="text-profit"
            display={ex.take_profit_pct == null ? "off" : `${Math.round(ex.take_profit_pct * 100)}%`}
            min={5} max={100} step={5} value={Math.round((ex.take_profit_pct ?? 0.5) * 100)}
            onChange={(v) => setEx({ take_profit_pct: v / 100 })}
            onToggle={() => setEx({ take_profit_pct: ex.take_profit_pct == null ? 0.5 : null })}
            enabled={ex.take_profit_pct != null}
          />
          <Slider
            label="Credit stop (close at N× the credit)" tone="text-loss"
            display={ex.credit_stop_loss_multiple == null ? "off" : `${ex.credit_stop_loss_multiple.toFixed(1)}x`}
            min={1.1} max={4} step={0.1} value={ex.credit_stop_loss_multiple ?? 2}
            onChange={(v) => setEx({ credit_stop_loss_multiple: Math.round(v * 10) / 10 })}
            onToggle={() => setEx({ credit_stop_loss_multiple: ex.credit_stop_loss_multiple == null ? 2 : null })}
            enabled={ex.credit_stop_loss_multiple != null}
          />
          <Slider
            label="Debit stop (% of debit lost)" tone="text-loss"
            display={ex.debit_stop_loss_pct == null ? "off" : `${Math.round(ex.debit_stop_loss_pct * 100)}%`}
            min={5} max={100} step={5} value={Math.round((ex.debit_stop_loss_pct ?? 0.5) * 100)}
            onChange={(v) => setEx({ debit_stop_loss_pct: v / 100 })}
            onToggle={() => setEx({ debit_stop_loss_pct: ex.debit_stop_loss_pct == null ? 0.5 : null })}
            enabled={ex.debit_stop_loss_pct != null}
          />
          <div className="grid grid-cols-2 gap-2">
            <Field label="Time stop">
              <input
                type="time" step={1} className={`${inputCls} font-mono`}
                value={ex.time_stop ?? ""}
                onChange={(e) => setEx({ time_stop: e.target.value || null })}
              />
            </Field>
            <Field label="Min credit ($/share)">
              <input
                type="number" step={0.05} className={`${inputCls} font-mono`} placeholder="none"
                value={en.min_credit ?? ""}
                onChange={(e) => setEn({ min_credit: e.target.value === "" ? null : Number(e.target.value) })}
              />
            </Field>
            <Field label="Entry window start">
              <input
                type="time" step={1} className={`${inputCls} font-mono`} value={en.time_window[0]}
                onChange={(e) => e.target.value && setEn({ time_window: [e.target.value, en.time_window[1]] })}
              />
            </Field>
            <Field label="Entry window end">
              <input
                type="time" step={1} className={`${inputCls} font-mono`} value={en.time_window[1]}
                onChange={(e) => e.target.value && setEn({ time_window: [en.time_window[0], e.target.value] })}
              />
            </Field>
          </div>
        </div>

        <div className="flex flex-col gap-2 border-t border-border pt-3">
          <label className="flex cursor-pointer items-center justify-between gap-3">
            <span>
              <span className="block text-xs font-medium text-slate-200">Stale quote filter</span>
              <span className="block text-[10px] text-slate-400">
                Ignore zero-bid/crossed quotes; require triggers to persist
              </span>
            </span>
            <input
              type="checkbox" className="h-4 w-4 accent-sky-400" checked={stale != null}
              onChange={(e) =>
                setEm({
                  stale_quote_filter: e.target.checked
                    ? { ignore_zero_bid: true, min_persistence_seconds: 3 }
                    : null,
                })
              }
            />
          </label>
          {stale && (
            <div className="flex items-center justify-between rounded-lg border border-border bg-surface2/60 px-3 py-1.5">
              <span className="text-[11px] text-slate-300">Persistence (seconds)</span>
              <input
                type="number" min={1} max={600} aria-label="Persistence seconds"
                className="w-16 rounded border border-border bg-base px-2 py-0.5 text-center font-mono text-xs text-white"
                value={stale.min_persistence_seconds}
                onChange={(e) =>
                  setEm({
                    stale_quote_filter: {
                      ...stale,
                      min_persistence_seconds: Math.max(1, Math.trunc(Number(e.target.value)) || 1),
                    },
                  })
                }
              />
            </div>
          )}
        </div>

        <button
          onClick={onRun} disabled={running}
          className={`${btnCls} border-accent/50 bg-accent/20 py-2 text-sm font-semibold text-accent hover:bg-accent/30`}
        >
          {running ? "Running…" : "Run backtest"}
        </button>
      </div>
    </Card>
  );
}

function Slider({
  label, display, min, max, step, value, onChange, tone = "text-slate-200", onToggle, enabled = true,
}: {
  label: string;
  display: string;
  min: number;
  max: number;
  step: number;
  value: number;
  onChange: (v: number) => void;
  tone?: string;
  onToggle?: () => void;
  enabled?: boolean;
}) {
  return (
    <div>
      <div className="mb-1 flex items-center justify-between text-xs">
        <span className="flex items-center gap-2 text-slate-300">
          {onToggle && (
            <input
              type="checkbox" className="accent-sky-400" checked={enabled} onChange={onToggle}
              aria-label={`Enable ${label}`}
            />
          )}
          {label}
        </span>
        <span className={`font-mono font-semibold ${tone}`}>{display}</span>
      </div>
      <input
        type="range" min={min} max={max} step={step} value={value} disabled={!enabled}
        aria-label={label} onChange={(e) => onChange(Number(e.target.value))}
        className="w-full accent-sky-400 disabled:opacity-40"
      />
    </div>
  );
}

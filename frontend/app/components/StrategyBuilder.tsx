"use client";

import { useState } from "react";
import { defaultSelector, newLeg, removeLeg, renameLeg } from "../lib/blueprint";
import type { Blueprint, Leg, SelectorBy, StrategyEntry } from "../lib/types";
import JsonEditor from "./JsonEditor";
import { btnCls, Card, Field, inputCls } from "./ui";

interface Props {
  blueprint: Blueprint;
  strategies: StrategyEntry[];
  onChange: (bp: Blueprint) => void;
  onLoad: (bp: Blueprint) => void;
  onSave: () => void;
  saveMessage: string | null;
}

const SELECTORS: { value: SelectorBy; label: string }[] = [
  { value: "delta", label: "Delta" },
  { value: "atm", label: "ATM" },
  { value: "fixed_strike", label: "Fixed strike" },
  { value: "offset_from_leg", label: "Offset from leg" },
];

export default function StrategyBuilder({
  blueprint: bp,
  strategies,
  onChange,
  onLoad,
  onSave,
  saveMessage,
}: Props) {
  const [showJson, setShowJson] = useState(false);

  const setLeg = (id: string, patch: Partial<Leg>) =>
    onChange({ ...bp, legs: bp.legs.map((l) => (l.id === id ? { ...l, ...patch } : l)) });

  const loaded = strategies.find((s) => s.blueprint.id === bp.id)?.blueprint.id ?? "";

  return (
    <Card
      title="Strategy builder"
      subtitle="Any spread is a list of signed legs"
      actions={
        <button
          className="rounded-lg border border-accent/40 bg-accent/15 px-2.5 py-1 text-xs font-semibold text-accent hover:bg-accent/25"
          onClick={() => onChange({ ...bp, legs: [...bp.legs, newLeg(bp.legs)] })}
        >
          + Add leg
        </button>
      }
    >
      <div className="flex flex-col gap-3 p-3">
        <Field label="Load preset or saved strategy">
          <select
            className={inputCls}
            value={loaded}
            onChange={(e) => {
              const s = strategies.find((x) => x.blueprint.id === e.target.value);
              if (s) onLoad(structuredClone(s.blueprint));
            }}
          >
            {loaded === "" && <option value="">Custom</option>}
            <optgroup label="Presets">
              {strategies
                .filter((s) => s.source === "preset")
                .map((s) => (
                  <option key={s.blueprint.id} value={s.blueprint.id}>
                    {s.blueprint.name}
                  </option>
                ))}
            </optgroup>
            {strategies.some((s) => s.source === "saved") && (
              <optgroup label="Saved">
                {strategies
                  .filter((s) => s.source === "saved")
                  .map((s) => (
                    <option key={s.blueprint.id} value={s.blueprint.id}>
                      {s.blueprint.name}
                    </option>
                  ))}
              </optgroup>
            )}
          </select>
        </Field>

        <div className="grid grid-cols-2 gap-2">
          <Field label="Id">
            <input
              className={`${inputCls} font-mono`}
              value={bp.id}
              onChange={(e) => onChange({ ...bp, id: e.target.value })}
            />
          </Field>
          <Field label="Name">
            <input
              className={inputCls}
              value={bp.name}
              onChange={(e) => onChange({ ...bp, name: e.target.value })}
            />
          </Field>
        </div>

        <ul className="flex max-h-[420px] flex-col gap-2 overflow-y-auto">
          {bp.legs.map((leg) => (
            <LegRow
              key={leg.id}
              leg={leg}
              others={bp.legs.filter((l) => l.id !== leg.id)}
              onPatch={(p) => setLeg(leg.id, p)}
              onRename={(id) => onChange(renameLeg(bp, leg.id, id))}
              onRemove={() => onChange(removeLeg(bp, leg.id))}
              canRemove={bp.legs.length > 1}
              allLegs={bp.legs}
            />
          ))}
        </ul>

        <div className="flex items-center gap-2">
          <button className={btnCls} onClick={onSave}>
            Save strategy
          </button>
          {saveMessage && <span className="text-[11px] text-slate-400">{saveMessage}</span>}
        </div>
      </div>

      <div className="border-t border-border">
        <button
          onClick={() => setShowJson((v) => !v)}
          aria-expanded={showJson}
          className="flex w-full items-center justify-between px-4 py-2.5 text-xs font-medium text-slate-300 hover:bg-surface2/60"
        >
          <span>Blueprint JSON</span>
          <span className="text-slate-500">{showJson ? "▴" : "▾"}</span>
        </button>
        {showJson && (
          <div className="border-t border-border p-3">
            <JsonEditor blueprint={bp} onChange={onChange} />
          </div>
        )}
      </div>
    </Card>
  );
}

function LegRow({
  leg,
  others,
  allLegs,
  onPatch,
  onRename,
  onRemove,
  canRemove,
}: {
  leg: Leg;
  others: Leg[];
  allLegs: Leg[];
  onPatch: (p: Partial<Leg>) => void;
  onRename: (id: string) => void;
  onRemove: () => void;
  canRemove: boolean;
}) {
  const sel = leg.selector;
  const small = `${inputCls} font-mono`;
  return (
    <li
      className={`rounded-lg border bg-base/60 p-2.5 ${
        leg.action === "SELL" ? "border-loss/30" : "border-profit/30"
      }`}
    >
      <div className="grid grid-cols-[1fr_auto] items-end gap-2">
        <Field label="Leg id">
          <input className={small} value={leg.id} onChange={(e) => onRename(e.target.value)} />
        </Field>
        <button
          onClick={onRemove}
          disabled={!canRemove}
          aria-label={`Remove leg ${leg.id}`}
          className="rounded-lg border border-border px-2 py-1.5 text-xs text-slate-400 hover:text-loss disabled:opacity-30"
        >
          ✕
        </button>
      </div>

      <div className="mt-2 grid grid-cols-4 gap-2">
        <Field label="Side">
          <select
            className={inputCls}
            value={leg.action}
            onChange={(e) => onPatch({ action: e.target.value as Leg["action"] })}
          >
            <option>BUY</option>
            <option>SELL</option>
          </select>
        </Field>
        <Field label="Type">
          <select
            className={inputCls}
            value={leg.type}
            onChange={(e) => onPatch({ type: e.target.value as Leg["type"] })}
          >
            <option>CALL</option>
            <option>PUT</option>
          </select>
        </Field>
        <Field label="Qty">
          <input
            type="number" min={1} className={small} value={leg.qty}
            onChange={(e) => onPatch({ qty: Math.max(1, Math.trunc(Number(e.target.value)) || 1) })}
          />
        </Field>
        <Field label="DTE">
          <input
            type="number" min={0} className={small} placeholder="auto"
            value={leg.dte ?? ""}
            onChange={(e) =>
              onPatch({ dte: e.target.value === "" ? null : Math.max(0, Math.trunc(Number(e.target.value))) })
            }
          />
        </Field>
      </div>

      <div className="mt-2 grid grid-cols-2 gap-2">
        <Field label="Strike selector">
          <select
            className={inputCls}
            value={sel.by}
            onChange={(e) =>
              onPatch({ selector: defaultSelector(e.target.value as SelectorBy, allLegs, leg.id) })
            }
          >
            {SELECTORS.map((s) => (
              <option key={s.value} value={s.value}>
                {s.label}
              </option>
            ))}
          </select>
        </Field>

        {sel.by === "delta" && (
          <Field label="Target delta">
            <input
              type="number" step={0.01} min={-1} max={1} className={small} value={sel.value}
              onChange={(e) => onPatch({ selector: { by: "delta", value: Number(e.target.value) } })}
            />
          </Field>
        )}
        {sel.by === "fixed_strike" && (
          <Field label="Strike">
            <input
              type="number" step={5} className={small} value={sel.value}
              onChange={(e) => onPatch({ selector: { by: "fixed_strike", value: Number(e.target.value) } })}
            />
          </Field>
        )}
        {sel.by === "offset_from_leg" && (
          <Field label="Relative to">
            <select
              className={inputCls}
              value={sel.ref}
              onChange={(e) => onPatch({ selector: { ...sel, ref: e.target.value } })}
            >
              {sel.ref === "" && <option value="">Choose a leg</option>}
              {others.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.id}
                </option>
              ))}
            </select>
          </Field>
        )}
      </div>

      {sel.by === "offset_from_leg" && (
        <div className="mt-2 grid grid-cols-2 gap-2">
          <Field label="Offset in">
            <select
              className={inputCls}
              value={sel.width != null ? "width" : "strikes"}
              onChange={(e) =>
                onPatch({
                  selector:
                    e.target.value === "width"
                      ? { by: "offset_from_leg", ref: sel.ref, width: 5 }
                      : { by: "offset_from_leg", ref: sel.ref, strikes: 1 },
                })
              }
            >
              <option value="strikes">Strikes</option>
              <option value="width">$ width</option>
            </select>
          </Field>
          <Field label={sel.width != null ? "Width ($)" : "Strikes (+/-)"}>
            <input
              type="number" className={small}
              step={sel.width != null ? 5 : 1}
              value={sel.width ?? sel.strikes ?? 0}
              onChange={(e) => {
                const v = Number(e.target.value);
                onPatch({
                  selector:
                    sel.width != null
                      ? { by: "offset_from_leg", ref: sel.ref, width: v }
                      : { by: "offset_from_leg", ref: sel.ref, strikes: Math.trunc(v) },
                });
              }}
            />
          </Field>
        </div>
      )}
    </li>
  );
}

"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Controls from "./components/Controls";
import { CoarseBanner, KpiStrip, WarningsBanner } from "./components/Kpis";
import StrategyBuilder from "./components/StrategyBuilder";
import TradeList from "./components/TradeList";
import TradeWorkspace from "./components/TradeWorkspace";
import { getStrategies, getTicks, runBacktest, saveStrategy } from "./lib/api";
import type {
  BacktestResult,
  Blueprint,
  RunParams,
  StrategyEntry,
  TicksResponse,
} from "./lib/types";

const DEFAULT_PARAMS: RunParams = {
  start_date: "2026-01-05",
  end_date: "2026-01-09",
  resolution: "1s",
  seed: 42,
};

const msg = (e: unknown) => (e instanceof Error ? e.message : String(e));

export default function Home() {
  const [strategies, setStrategies] = useState<StrategyEntry[]>([]);
  const [blueprint, setBlueprint] = useState<Blueprint | null>(null);
  const [params, setParams] = useState<RunParams>(DEFAULT_PARAMS);
  const [result, setResult] = useState<BacktestResult | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saveMessage, setSaveMessage] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [ticks, setTicks] = useState<TicksResponse | null>(null);
  const [ghost, setGhost] = useState<TicksResponse | null>(null);
  const [showGhost, setShowGhost] = useState(true);
  const [ticksLoading, setTicksLoading] = useState(false);
  const [ticksError, setTicksError] = useState<string | null>(null);
  const ticksRequest = useRef(0);

  // Initial load: presets, default to the iron condor.
  useEffect(() => {
    getStrategies()
      .then((list) => {
        setStrategies(list);
        const start = list.find((s) => s.blueprint.id === "spx_0dte_ic") ?? list[0];
        if (start) setBlueprint(structuredClone(start.blueprint));
      })
      .catch((e) => setError(msg(e)));
  }, []);

  // Fetch the selected trade's ticks at the run's resolution, plus 1s for the ghost.
  useEffect(() => {
    if (!result || !selectedId) {
      setTicks(null);
      setGhost(null);
      return;
    }
    const mine = ++ticksRequest.current;
    setTicksLoading(true);
    setTicksError(null);
    Promise.all([
      getTicks(selectedId, result.resolution),
      result.resolution === "1s" ? Promise.resolve(null) : getTicks(selectedId, "1s"),
    ])
      .then(([t, g]) => {
        if (mine !== ticksRequest.current) return; // a newer selection won the race
        setTicks(t);
        setGhost(g);
      })
      .catch((e) => mine === ticksRequest.current && setTicksError(msg(e)))
      .finally(() => mine === ticksRequest.current && setTicksLoading(false));
  }, [result, selectedId]);

  const run = useCallback(async () => {
    if (!blueprint) return;
    setRunning(true);
    setError(null);
    try {
      const r = await runBacktest(blueprint, params);
      setResult(r);
      setTicks(null);
      setGhost(null);
      setSelectedId(r.trades[0]?.id ?? null);
    } catch (e) {
      setError(msg(e));
    } finally {
      setRunning(false);
    }
  }, [blueprint, params]);

  const save = async () => {
    if (!blueprint) return;
    try {
      await saveStrategy(blueprint);
      setStrategies(await getStrategies());
      setSaveMessage(`Saved “${blueprint.name}”`);
    } catch (e) {
      setSaveMessage(msg(e));
    }
  };

  const trade = result?.trades.find((t) => t.id === selectedId) ?? null;

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-30 border-b border-border bg-base/95 backdrop-blur-md">
        <div className="mx-auto flex max-w-[1600px] items-center gap-3 px-4 py-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-sky-500 to-emerald-500 text-base font-black text-slate-900">
            S
          </div>
          <div>
            <h1 className="text-base font-bold tracking-tight text-white">SpreadLab</h1>
            <p className="text-[11px] text-slate-400">
              Declarative leg engine · resolution-agnostic options backtester
            </p>
          </div>
        </div>
      </header>

      <main className="mx-auto grid w-full max-w-[1600px] flex-1 grid-cols-1 gap-4 p-4 lg:grid-cols-12">
        <aside className="flex flex-col gap-4 lg:col-span-4 xl:col-span-3">
          {blueprint ? (
            <>
              <StrategyBuilder
                blueprint={blueprint}
                strategies={strategies}
                onChange={(bp) => { setBlueprint(bp); setSaveMessage(null); }}
                onLoad={(bp) => { setBlueprint(bp); setSaveMessage(null); }}
                onSave={save}
                saveMessage={saveMessage}
              />
              <Controls
                blueprint={blueprint}
                params={params}
                running={running}
                onBlueprint={setBlueprint}
                onParams={setParams}
                onRun={run}
              />
            </>
          ) : (
            <p className="text-sm text-slate-400">{error ?? "Loading strategies…"}</p>
          )}
        </aside>

        <div className="flex min-w-0 flex-col gap-4 lg:col-span-8 xl:col-span-9">
          {error && blueprint && (
            <pre role="alert" className="whitespace-pre-wrap rounded-xl border border-loss/40 bg-loss/10 p-3 font-mono text-xs text-rose-300">
              {error}
            </pre>
          )}

          {!result && !running && (
            <div className="rounded-xl border border-dashed border-border p-10 text-center text-sm text-slate-400">
              Pick a strategy, adjust the legs and rules, then press <strong>Run backtest</strong>.
            </div>
          )}
          {running && !result && (
            <div className="rounded-xl border border-border p-10 text-center text-sm text-slate-400">Running…</div>
          )}

          {result && (
            <>
              <CoarseBanner result={result} />
              <WarningsBanner result={result} />
              <KpiStrip result={result} />
              <TradeList result={result} selectedId={selectedId} onSelect={setSelectedId} />
              {trade && (
                <TradeWorkspace
                  trade={trade}
                  ticks={ticks}
                  ghost={ghost}
                  loading={ticksLoading}
                  error={ticksError}
                  showGhost={showGhost}
                  onShowGhost={setShowGhost}
                />
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}

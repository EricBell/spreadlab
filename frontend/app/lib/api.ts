import type {
  BacktestResult,
  Blueprint,
  Resolution,
  RunParams,
  StrategyEntry,
  TicksResponse,
} from "./types";

export class ApiError extends Error {}

async function describeError(res: Response): Promise<string> {
  try {
    const d = (await res.json()).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((e: { loc?: (string | number)[]; msg: string }) => {
          const where = (e.loc ?? []).filter((p) => p !== "body").join(".");
          return where ? `${where}: ${e.msg}` : e.msg;
        })
        .join("\n");
    }
  } catch {
    /* fall through */
  }
  return `Request failed (${res.status})`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(path, {
      ...init,
      headers: { "content-type": "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError("Backend unreachable. Is it running?");
  }
  if (!res.ok) throw new ApiError(await describeError(res));
  return (await res.json()) as T;
}

export const getStrategies = () => request<StrategyEntry[]>("/api/strategies");

export const saveStrategy = (bp: Blueprint) =>
  request<StrategyEntry>("/api/strategies", { method: "POST", body: JSON.stringify(bp) });

export const runBacktest = (blueprint: Blueprint, p: RunParams) =>
  request<BacktestResult>("/api/backtest", {
    method: "POST",
    body: JSON.stringify({ blueprint, ...p }),
  });

export const getTicks = (tradeId: string, resolution: Resolution) =>
  request<TicksResponse>(
    `/api/trades/${encodeURIComponent(tradeId)}/ticks?resolution=${resolution}`,
  );

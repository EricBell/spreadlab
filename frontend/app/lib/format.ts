export function money(v: number, sign = false): string {
  const s = v < -0.004 ? "-" : sign && v > 0.004 ? "+" : "";
  const body = Math.abs(v).toLocaleString("en-US", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  return `${s}$${body}`;
}

export const price = (v: number) => v.toFixed(2);

export const pct = (v: number) => `${(v * 100).toFixed(0)}%`;

// Timestamps from the API are naive exchange-local ISO strings; never convert zones.
export const clock = (ts: string) => ts.slice(11, 19);
export const dayOf = (ts: string) => ts.slice(0, 10);
export const epoch = (ts: string) => Date.parse(`${ts}Z`);

export const pnlClass = (v: number) =>
  v > 0.004 ? "text-profit" : v < -0.004 ? "text-loss" : "text-slate-200";

export const EXIT_LABEL: Record<string, string> = {
  take_profit: "Take profit",
  stop_loss: "Stop loss",
  time_stop: "Time stop",
  end_of_data: "End of data",
};

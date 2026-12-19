export type PricingMode = "mid" | "modeled" | "natural";
export type Resolution = "1s" | "15s" | "1m" | "5m";
export type SelectorBy = "delta" | "atm" | "fixed_strike" | "offset_from_leg";

export type Selector =
  | { by: "delta"; value: number }
  | { by: "atm" }
  | { by: "fixed_strike"; value: number }
  | { by: "offset_from_leg"; ref: string; strikes?: number; width?: number };

export interface Leg {
  id: string;
  action: "BUY" | "SELL";
  type: "CALL" | "PUT";
  qty: number;
  selector: Selector;
  dte?: number | null;
}

export interface StaleQuoteFilter {
  ignore_zero_bid: boolean;
  min_persistence_seconds: number;
}

export interface Blueprint {
  id: string;
  name: string;
  underlying: string;
  entry_rules: {
    time_window: [string, string];
    max_concurrent_positions: number;
    max_trades_per_day: number;
    min_credit: number | null;
  };
  legs: Leg[];
  exit_rules: {
    take_profit_pct: number | null;
    credit_stop_loss_multiple: number | null;
    debit_stop_loss_pct: number | null;
    time_stop: string | null;
  };
  execution_model: {
    pricing_mode: PricingMode;
    slippage_pct_of_spread: number;
    stale_quote_filter: StaleQuoteFilter | null;
  };
}

export interface StrategyEntry {
  source: "preset" | "saved";
  blueprint: Blueprint;
}

export interface TradeLeg {
  leg_id: string;
  contract_id: string;
  action: "BUY" | "SELL";
  type: "CALL" | "PUT";
  strike: number;
  qty: number;
}

export interface Trade {
  id: string;
  entry_ts: string;
  exit_ts: string;
  exit_reason: "take_profit" | "stop_loss" | "time_stop" | "end_of_data";
  legs: TradeLeg[];
  entry_price: number;
  exit_price: number;
  entry_credit: number;
  pnl: number;
  pnl_mid: number;
  slippage_drag: number;
}

export interface Summary {
  n_trades: number;
  win_rate: number;
  net_pnl: number;
  max_drawdown: number;
  total_slippage_drag: number;
  avg_slippage_drag: number;
  exit_counts: Record<string, number>;
}

export interface BacktestResult {
  run_id: string;
  blueprint_id: string;
  resolution: Resolution;
  resolution_seconds: number;
  coarse_data_warning: boolean;
  pricing_mode: PricingMode;
  summary: Summary;
  equity_curve: { ts: string; equity: number }[];
  trades: Trade[];
  warnings: string[];
}

export interface Tick {
  ts: string;
  underlying_price: number;
  mid: number;
  natural: number;
  modeled: number;
  pnl: number;
  valid: boolean;
  legs: { leg_id: string; bid: number; ask: number }[];
}

export interface TicksResponse {
  trade_id: string;
  resolution: string;
  resolution_seconds: number;
  coarse_data_warning: boolean;
  pricing_mode: PricingMode;
  entry_price: number;
  take_profit_price: number | null;
  stop_loss_price: number | null;
  ticks: Tick[];
}

export interface RunParams {
  start_date: string;
  end_date: string;
  resolution: Resolution;
  seed: number;
}

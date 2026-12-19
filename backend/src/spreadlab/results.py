"""Backtest output models."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from .models import Resolution

ExitReason = Literal["take_profit", "stop_loss", "time_stop", "end_of_data"]


class LegTick(BaseModel):
    leg_id: str
    bid: float
    ask: float


class TickRecord(BaseModel):
    ts: datetime
    underlying_price: float
    mid: float  # closing-side spread prices, per share
    natural: float
    modeled: float
    pnl: float  # $ P&L if closed now, in the run's pricing mode
    valid: bool  # False if any leg had a stale/crossed quote
    legs: list[LegTick]


class TradeLeg(BaseModel):
    leg_id: str
    contract_id: str
    action: str
    type: str
    strike: float
    qty: int


class Trade(BaseModel):
    id: str
    entry_ts: datetime
    exit_ts: datetime
    exit_reason: ExitReason
    legs: list[TradeLeg]
    entry_price: float  # open price in the run's pricing mode (negative = credit)
    exit_price: float
    entry_credit: float  # -entry_price: net credit per share (negative for a debit)
    pnl: float  # $ in the run's pricing mode
    pnl_mid: float  # $ had both fills been at mid
    slippage_drag: float  # pnl_mid - pnl; $ lost to execution
    stop_loss_unreachable: bool = False  # stop is at or beyond the position's max loss
    ticks: list[TickRecord] = []


class BacktestSummary(BaseModel):
    n_trades: int
    win_rate: float
    net_pnl: float
    max_drawdown: float  # positive $ peak-to-trough on the closed-trade equity curve
    total_slippage_drag: float
    avg_slippage_drag: float
    exit_counts: dict[str, int]


class EquityPoint(BaseModel):
    ts: datetime
    equity: float


class BacktestResult(BaseModel):
    blueprint_id: str
    resolution: Resolution
    resolution_seconds: int
    coarse_data_warning: bool
    pricing_mode: str
    summary: BacktestSummary
    equity_curve: list[EquityPoint]
    trades: list[Trade]
    warnings: list[str] = []

"""HTTP API (spec §5)."""

from __future__ import annotations

import itertools
from collections import OrderedDict
from dataclasses import dataclass
from datetime import date
from threading import Lock
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, model_validator

from . import storage
from .engine import StopRuleError, run_backtest, stop_loss_pnl, trade_ticks
from .models import RESOLUTION_SECONDS, ExecutionModel, Resolution, StrategyBlueprint
from .presets import load_presets
from .results import BacktestResult, TickRecord, Trade
from .synthetic import SyntheticQuoteGenerator

router = APIRouter(prefix="/api")

MAX_RANGE_DAYS = 62
MAX_RUNS = 50
_providers: dict[int, SyntheticQuoteGenerator] = {}
_runs: OrderedDict[str, "_Run"] = OrderedDict()
_trade_index: dict[str, tuple[str, Trade]] = {}
_run_counter = itertools.count(1)
_lock = Lock()


def _provider(seed: int) -> SyntheticQuoteGenerator:
    if seed not in _providers:
        if len(_providers) >= 8:
            _providers.pop(next(iter(_providers)))
        _providers[seed] = SyntheticQuoteGenerator(seed=seed)
    return _providers[seed]


@dataclass
class _Run:
    blueprint: StrategyBlueprint
    execution_model: ExecutionModel
    seed: int


# --- strategies --------------------------------------------------------------


class StrategyEntry(BaseModel):
    source: Literal["preset", "saved"]
    blueprint: StrategyBlueprint


@router.get("/strategies")
def list_strategies() -> list[StrategyEntry]:
    presets = [StrategyEntry(source="preset", blueprint=b) for b in load_presets()]
    saved = [StrategyEntry(source="saved", blueprint=b) for b in storage.list_saved()]
    return presets + saved


@router.post("/strategies", status_code=201)
def save_strategy(blueprint: StrategyBlueprint) -> StrategyEntry:
    """Validates (422 on a bad blueprint) and saves a new or edited strategy."""
    try:
        storage.save_strategy(blueprint)
    except storage.PresetConflict:
        raise HTTPException(409, f"'{blueprint.id}' is a built-in preset; choose another id")
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return StrategyEntry(source="saved", blueprint=blueprint)


# --- backtest ----------------------------------------------------------------


class BacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_id: str | None = None
    blueprint: StrategyBlueprint | None = None
    start_date: date
    end_date: date
    resolution: Resolution = "1s"
    execution_model: ExecutionModel | None = None  # overrides the blueprint's
    seed: int = 42  # synthetic market seed

    @model_validator(mode="after")
    def _check(self) -> BacktestRequest:
        if (self.strategy_id is None) == (self.blueprint is None):
            raise ValueError("provide exactly one of 'strategy_id' or 'blueprint'")
        if self.end_date < self.start_date:
            raise ValueError("end_date must not be before start_date")
        if (self.end_date - self.start_date).days >= MAX_RANGE_DAYS:
            raise ValueError(f"date range is limited to {MAX_RANGE_DAYS} days")
        return self


class BacktestResponse(BacktestResult):
    run_id: str


@router.post("/backtest")
def backtest(req: BacktestRequest) -> BacktestResponse:
    if req.strategy_id is not None:
        bp = storage.get_strategy(req.strategy_id)
        if bp is None:
            raise HTTPException(404, f"unknown strategy '{req.strategy_id}'")
    else:
        bp = req.blueprint
    em = req.execution_model or bp.execution_model
    try:
        result = run_backtest(
            bp, _provider(req.seed), req.start_date, req.end_date, req.resolution, em,
            keep_ticks=False,
        )
    except StopRuleError as exc:
        raise HTTPException(422, str(exc))
    with _lock:
        run_id = f"run{next(_run_counter)}"
        for t in result.trades:
            t.id = f"{run_id}-{t.id}"
            _trade_index[t.id] = (run_id, t)
        _runs[run_id] = _Run(bp, em, req.seed)
        while len(_runs) > MAX_RUNS:
            old, _ = _runs.popitem(last=False)
            for tid in [k for k, (r, _) in _trade_index.items() if r == old]:
                del _trade_index[tid]
    return BacktestResponse(**result.model_dump(), run_id=run_id)


# --- ticks -------------------------------------------------------------------


class TicksResponse(BaseModel):
    trade_id: str
    resolution: Resolution
    resolution_seconds: int
    coarse_data_warning: bool
    pricing_mode: str
    entry_price: float
    take_profit_price: float | None  # spread price at which the TP fires
    stop_loss_price: float | None
    ticks: list[TickRecord]


@router.get("/trades/{trade_id}/ticks")
def get_ticks(trade_id: str, resolution: Resolution = Query("1s")) -> TicksResponse:
    with _lock:
        found = _trade_index.get(trade_id)
        run = _runs.get(found[0]) if found else None
    if not found or run is None:
        raise HTTPException(404, f"unknown trade '{trade_id}' (runs are kept in memory)")
    trade = found[1]
    em, rules = run.execution_model, run.blueprint.exit_rules
    ticks = trade_ticks(trade, _provider(run.seed), resolution, em)
    basis = abs(trade.entry_price)
    tp = trade.entry_price + rules.take_profit_pct * basis if rules.take_profit_pct else None
    sl_pnl = stop_loss_pnl(rules, trade.entry_price)
    sl = None if sl_pnl is None else trade.entry_price + sl_pnl
    return TicksResponse(
        trade_id=trade_id,
        resolution=resolution,
        resolution_seconds=RESOLUTION_SECONDS[resolution],
        coarse_data_warning=RESOLUTION_SECONDS[resolution] > 1,
        pricing_mode=em.pricing_mode,
        entry_price=trade.entry_price,
        take_profit_price=None if tp is None else round(tp, 4),
        stop_loss_price=None if sl is None else round(sl, 4),
        ticks=ticks,
    )

"""Event-driven two-phase backtest engine.

Scan phase: step through each day's entry window at the chosen resolution,
resolve the blueprint's legs against the chain, and enter when the entry rules
pass. Position phase: stream *only* the open contracts until an exit rule
fires. Positions are intraday: any position still open at the last tick of the
entry day is closed there (``end_of_data``).

Exit semantics, with B = |entry price| (the credit received or debit paid):
* take profit  - P&L >= take_profit_pct * B
* stop loss    - credit: P&L <= -(credit_stop_loss_multiple - 1) * B (close at N x the
                 credit); debit: P&L <= -debit_stop_loss_pct * B
* time stop    - first valid sample at or after ``time_stop``
Stop loss wins if both are breached on the same sample. All triggers are
evaluated on the closing price in the run's pricing mode.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta

from .chain import ChainEntry, Quote
from .models import RESOLUTION_SECONDS, ExecutionModel, ExitRules, Resolution, StrategyBlueprint
from .pricing import (
    LegBook,
    PricingMode,
    SpreadPrices,
    close_prices,
    legs_valid,
    open_prices,
)
from .provider import QuoteProvider
from .resolver import ResolutionError, ResolvedLeg, required_dtes, resolve_legs
from .results import (
    BacktestResult,
    BacktestSummary,
    EquityPoint,
    ExitReason,
    LegTick,
    TickRecord,
    Trade,
    TradeLeg,
)

CONTRACT_MULTIPLIER = 100


class StopRuleError(ValueError):
    """The blueprint sets a stop-loss field that doesn't match the spread type."""


def stop_loss_pnl(ex: ExitRules, entry_price: float) -> float | None:
    """Per-share P&L (negative) at which the stop fires, or None if there is no stop.

    Entry price is negative for a credit spread. Credit spreads use
    ``credit_stop_loss_multiple`` (close at N x the credit, a loss of (N-1) x the
    credit); debit spreads use ``debit_stop_loss_pct`` (a fraction of the debit lost).
    Setting the other spread type's field is an error, not silently ignored.
    """
    basis = abs(entry_price)
    if entry_price < 0:
        if ex.debit_stop_loss_pct is not None:
            raise StopRuleError(
                "debit_stop_loss_pct is set but the entry is a credit spread; "
                "use credit_stop_loss_multiple"
            )
        n = ex.credit_stop_loss_multiple
        return None if n is None else -(n - 1) * basis
    if ex.credit_stop_loss_multiple is not None:
        raise StopRuleError(
            "credit_stop_loss_multiple is set but the entry is a debit spread; "
            "use debit_stop_loss_pct"
        )
    pct = ex.debit_stop_loss_pct
    return None if pct is None else -pct * basis


def _max_loss_per_share(resolved: list[ResolvedLeg], entry_price: float) -> float | None:
    """Worst loss at expiry per share, or None if it is unbounded (naked short call)."""
    strikes = sorted({r.strike for r in resolved})

    def value(spot: float) -> float:
        total = 0.0
        for r in resolved:
            k = r.strike
            intrinsic = max(spot - k, 0.0) if r.leg.type == "CALL" else max(k - spot, 0.0)
            total += r.signed_qty * intrinsic
        return total

    if sum(r.signed_qty for r in resolved if r.leg.type == "CALL") < 0:
        return None
    worst = min(value(s) for s in [0.0, *strikes])
    return max(0.0, entry_price - worst)


def _t(value: str) -> time:
    return time.fromisoformat(value)


def _books(resolved: list[ResolvedLeg], quotes: dict[str, Quote]) -> list[LegBook]:
    return [
        LegBook(r.signed_qty, quotes[r.contract_id].bid, quotes[r.contract_id].ask)
        for r in resolved
    ]


def run_backtest(
    blueprint: StrategyBlueprint,
    provider: QuoteProvider,
    start_date: date,
    end_date: date,
    resolution: Resolution = "1s",
    execution_model: ExecutionModel | None = None,
    multiplier: int = CONTRACT_MULTIPLIER,
    keep_ticks: bool = True,
) -> BacktestResult:
    em = execution_model or blueprint.execution_model
    res_s = RESOLUTION_SECONDS[resolution]
    trades: list[Trade] = []
    for day in provider.trading_days(start_date, end_date):
        trades.extend(
            _run_day(blueprint, provider, day, res_s, em, multiplier, keep_ticks, len(trades))
        )
    equity, curve = 0.0, []
    for tr in trades:
        equity += tr.pnl
        curve.append(EquityPoint(ts=tr.exit_ts, equity=round(equity, 2)))
    return BacktestResult(
        blueprint_id=blueprint.id,
        resolution=resolution,
        resolution_seconds=res_s,
        coarse_data_warning=res_s > 1,
        pricing_mode=em.pricing_mode,
        summary=_summarize(trades, curve),
        equity_curve=curve,
        trades=trades,
        warnings=_warnings(trades),
    )


def _warnings(trades: list[Trade]) -> list[str]:
    n = sum(t.stop_loss_unreachable for t in trades)
    if not n:
        return []
    return [
        f"The stop loss is at or beyond the maximum possible loss on {n} trade(s), "
        "so it can never fire. Tighten it or widen the spread."
    ]


def _summarize(trades: list[Trade], curve: list[EquityPoint]) -> BacktestSummary:
    n = len(trades)
    peak, max_dd = 0.0, 0.0
    for p in curve:
        peak = max(peak, p.equity)
        max_dd = max(max_dd, peak - p.equity)
    counts: dict[str, int] = {}
    for t in trades:
        counts[t.exit_reason] = counts.get(t.exit_reason, 0) + 1
    drag = sum(t.slippage_drag for t in trades)
    return BacktestSummary(
        n_trades=n,
        win_rate=round(sum(t.pnl > 0 for t in trades) / n, 4) if n else 0.0,
        net_pnl=round(sum(t.pnl for t in trades), 2),
        max_drawdown=round(max_dd, 2),
        total_slippage_drag=round(drag, 2),
        avg_slippage_drag=round(drag / n, 2) if n else 0.0,
        exit_counts=counts,
    )


# --- scan phase --------------------------------------------------------------


def _run_day(
    bp: StrategyBlueprint,
    provider: QuoteProvider,
    day: date,
    res_s: int,
    em: ExecutionModel,
    multiplier: int,
    keep_ticks: bool,
    trade_offset: int,
) -> list[Trade]:
    rules = bp.entry_rules
    session_open, session_last = provider.session_bounds(day)
    win_start = max(datetime.combine(day, _t(rules.time_window[0])), session_open)
    win_end = min(datetime.combine(day, _t(rules.time_window[1])), session_last)
    dtes = sorted(required_dtes(bp))
    trades: list[Trade] = []

    ts = win_start
    while ts <= win_end and len(trades) < rules.max_trades_per_day:
        open_now = sum(1 for t in trades if t.exit_ts > ts)
        if open_now < rules.max_concurrent_positions:
            trade = _try_enter(
                bp, provider, ts, session_last, dtes, res_s, em, multiplier, keep_ticks,
                trade_id=f"{bp.id}-{trade_offset + len(trades) + 1}",
            )
            if trade is not None:
                trades.append(trade)
        ts += timedelta(seconds=res_s)
    return trades


def _try_enter(
    bp: StrategyBlueprint,
    provider: QuoteProvider,
    ts: datetime,
    session_last: datetime,
    dtes: list[int],
    res_s: int,
    em: ExecutionModel,
    multiplier: int,
    keep_ticks: bool,
    trade_id: str,
) -> Trade | None:
    chain: list[ChainEntry] = []
    for dte in dtes:
        chain.extend(provider.get_chain(ts, dte))
    try:
        resolved = resolve_legs(bp, chain)
    except ResolutionError:
        return None
    books = [LegBook(r.signed_qty, r.entry.quote.bid, r.entry.quote.ask) for r in resolved]
    sq = em.stale_quote_filter
    if sq and sq.ignore_zero_bid and not legs_valid(books):
        return None
    entry_open = open_prices(books, em.slippage_pct_of_spread)
    min_credit = bp.entry_rules.min_credit
    if min_credit is not None and -entry_open.get(em.pricing_mode) < min_credit:
        return None
    return _run_position(
        bp, provider, resolved, ts, session_last, res_s, em, multiplier, keep_ticks,
        trade_id, entry_open,
    )


def _tick_record(
    ts: datetime,
    quotes: dict[str, Quote],
    specs: list[tuple[str, str]],
    cp: SpreadPrices,
    pnl: float,
    valid: bool,
) -> TickRecord:
    return TickRecord(
        ts=ts,
        underlying_price=quotes[specs[0][1]].underlying_price,
        mid=round(cp.mid, 4),
        natural=round(cp.natural, 4),
        modeled=round(cp.modeled, 4),
        pnl=round(pnl, 2),
        valid=valid,
        legs=[
            LegTick(leg_id=leg_id, bid=quotes[cid].bid, ask=quotes[cid].ask)
            for leg_id, cid in specs
        ],
    )


def trade_ticks(
    trade: Trade,
    provider: QuoteProvider,
    resolution: Resolution,
    em: ExecutionModel,
    multiplier: int = CONTRACT_MULTIPLIER,
) -> list[TickRecord]:
    """Re-sample an existing trade's open contracts at any resolution.

    Uses the trade's own entry price, so the last tick at the trade's own
    resolution reproduces its exit P&L.
    """
    res_s = RESOLUTION_SECONDS[resolution]
    ids = [l.contract_id for l in trade.legs]
    specs = [(l.leg_id, l.contract_id) for l in trade.legs]
    qty = {l.contract_id: (l.qty if l.action == "BUY" else -l.qty) for l in trade.legs}
    samples = _sample_quotes(provider, ids, trade.entry_ts, trade.exit_ts, res_s, [trade.exit_ts])
    out = []
    for ts, quotes in samples:
        books = [LegBook(qty[c], quotes[c].bid, quotes[c].ask) for c in ids]
        cp = close_prices(books, em.slippage_pct_of_spread)
        pnl = (cp.get(em.pricing_mode) - trade.entry_price) * multiplier
        out.append(_tick_record(ts, quotes, specs, cp, pnl, legs_valid(books)))
    return out


# --- position phase ----------------------------------------------------------


def _sample_quotes(
    provider: QuoteProvider,
    ids: list[str],
    start: datetime,
    last: datetime,
    res_s: int,
    extra: list[datetime],
) -> list[tuple[datetime, dict[str, Quote]]]:
    """Quotes at the resolution grid, plus the clock-rule timestamps (time stop,
    last tick) so deterministic exits are honoured at any resolution."""
    by_ts: dict[datetime, dict[str, Quote]] = {}
    grid = provider.get_leg_quotes(start, last, ids, res_s)
    for cid, qs in grid.items():
        for q in qs:
            by_ts.setdefault(q.ts, {})[cid] = q
    for ts in extra:
        if start <= ts <= last and ts not in by_ts:
            for cid, qs in provider.get_leg_quotes(ts, ts, ids, 1).items():
                by_ts.setdefault(ts, {})[cid] = qs[0]
    return sorted(by_ts.items())


def _run_position(
    bp: StrategyBlueprint,
    provider: QuoteProvider,
    resolved: list[ResolvedLeg],
    entry_ts: datetime,
    session_last: datetime,
    res_s: int,
    em: ExecutionModel,
    multiplier: int,
    keep_ticks: bool,
    trade_id: str,
    entry_open: SpreadPrices,
) -> Trade:
    mode: PricingMode = em.pricing_mode
    slip = em.slippage_pct_of_spread
    ex = bp.exit_rules
    time_stop = datetime.combine(entry_ts.date(), _t(ex.time_stop)) if ex.time_stop else None

    ids = [r.contract_id for r in resolved]
    specs = [(r.leg.id, r.contract_id) for r in resolved]
    samples = _sample_quotes(
        provider, ids, entry_ts, session_last, res_s,
        extra=[t for t in (time_stop, session_last) if t is not None],
    )

    entry_price = entry_open.get(mode)
    basis = abs(entry_price)
    tp_level = ex.take_profit_pct * basis * multiplier if ex.take_profit_pct else None
    sl_pnl = stop_loss_pnl(ex, entry_price)
    sl_level = None if sl_pnl is None else sl_pnl * multiplier
    max_loss = _max_loss_per_share(resolved, entry_price)
    sl_unreachable = sl_pnl is not None and max_loss is not None and -sl_pnl >= max_loss

    sq = em.stale_quote_filter
    ignore_invalid = bool(sq and sq.ignore_zero_bid)
    required = max(1, math.ceil(sq.min_persistence_seconds / res_s)) if sq else 1

    ticks: list[TickRecord] = []
    prices_at = []
    tp_streak = sl_streak = 0
    exit_idx: int | None = None
    exit_reason: ExitReason = "end_of_data"

    for i, (ts, quotes) in enumerate(samples):
        books = _books(resolved, quotes)
        cp = close_prices(books, slip)
        pnl = (cp.get(mode) - entry_price) * multiplier
        valid = legs_valid(books)
        prices_at.append((cp, pnl, valid))
        if keep_ticks:
            ticks.append(_tick_record(ts, quotes, specs, cp, pnl, valid))
        if i == 0 or exit_idx is not None:
            continue  # the entry sample is never an exit
        if time_stop and ts >= time_stop and (valid or not ignore_invalid):
            exit_idx, exit_reason = i, "time_stop"
            continue
        if ignore_invalid and not valid:
            continue  # stale sample: neither extends nor resets a streak
        tp_streak = tp_streak + 1 if tp_level is not None and pnl >= tp_level else 0
        sl_streak = sl_streak + 1 if sl_level is not None and pnl <= sl_level else 0
        if sl_streak >= required:
            exit_idx, exit_reason = i, "stop_loss"
        elif tp_streak >= required:
            exit_idx, exit_reason = i, "take_profit"

    if exit_idx is None:  # forced close: last usable sample of the day
        usable = [i for i, (_, _, v) in enumerate(prices_at) if v or not ignore_invalid]
        exit_idx = usable[-1] if usable and usable[-1] > 0 else len(samples) - 1
    if keep_ticks:
        ticks = ticks[: exit_idx + 1]

    exit_ts = samples[exit_idx][0]
    cp, pnl, _ = prices_at[exit_idx]
    pnl_mid = (cp.mid - entry_open.mid) * multiplier
    return Trade(
        id=trade_id,
        entry_ts=entry_ts,
        exit_ts=exit_ts,
        exit_reason=exit_reason,
        legs=[
            TradeLeg(
                leg_id=r.leg.id, contract_id=r.contract_id, action=r.leg.action,
                type=r.leg.type, strike=r.strike, qty=r.leg.qty,
            )
            for r in resolved
        ],
        entry_price=entry_price,
        exit_price=cp.get(mode),
        entry_credit=-entry_price,
        pnl=round(pnl, 2),
        pnl_mid=round(pnl_mid, 2),
        slippage_drag=round(pnl_mid - pnl, 2),
        stop_loss_unreachable=sl_unreachable,
        ticks=ticks,
    )

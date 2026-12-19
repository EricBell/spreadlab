"""Engine tests against scripted quotes with hand-computed expectations.

Fixture: put credit spread, short 5800P and long 5795P, entering at 09:35:00.
Base book: short 3.00/3.20, long 1.00/1.20 -> credit 2.00 at mid, 1.95 modeled
(25% slip), 1.80 natural. A constant market therefore has P&L of 0 at mid,
-$10 modeled and -$40 natural.
"""

from datetime import date, datetime, timedelta

import pytest

from spreadlab.chain import ChainEntry, Contract, Quote
from spreadlab.engine import StopRuleError, run_backtest
from spreadlab.models import StrategyBlueprint
from spreadlab.presets import load_presets
from spreadlab.synthetic import SyntheticQuoteGenerator

D1, D2 = date(2026, 1, 5), date(2026, 1, 6)
OPEN = (9, 30, 0)
SHORT, LONG = "SPX_P_5800", "SPX_P_5795"

BASE = {SHORT: (3.00, 3.20), LONG: (1.00, 1.20)}


def sec(h, m, s=0):
    return (h - 9) * 3600 + (m - 30) * 60 + s


class Stub:
    """Provider whose quotes come from ``script(day, idx) -> {cid: (bid, ask)}``."""

    def __init__(self, script):
        self.script = script
        self.contracts = {
            SHORT: Contract(id=SHORT, underlying="SPX", expiration=D1, strike=5800, type="PUT"),
            LONG: Contract(id=LONG, underlying="SPX", expiration=D1, strike=5795, type="PUT"),
        }

    def _day_ts(self, day, idx):
        return datetime(day.year, day.month, day.day, 9, 30) + timedelta(seconds=idx)

    def trading_days(self, start, end):
        return [d for d in (D1, D2) if start <= d <= end]

    def session_bounds(self, day):
        return self._day_ts(day, 0), self._day_ts(day, 23_399)

    def _quote(self, ts, cid):
        idx = int((ts - datetime(ts.year, ts.month, ts.day, 9, 30)).total_seconds())
        bid, ask = self.script(ts.date(), idx)[cid]
        return Quote(ts=ts, contract_id=cid, bid=bid, ask=ask, underlying_price=5810.0)

    def get_chain(self, ts, dte=0):
        return [
            ChainEntry(contract=c, quote=self._quote(ts, cid), delta=-0.1, dte=0)
            for cid, c in self.contracts.items()
        ]

    def get_leg_quotes(self, start_ts, end_ts, contract_ids, resolution_seconds=1):
        out = {cid: [] for cid in contract_ids}
        ts = start_ts
        while ts <= end_ts:
            for cid in contract_ids:
                out[cid].append(self._quote(ts, cid))
            ts += timedelta(seconds=resolution_seconds)
        return out


def blueprint(*, tp=None, sl=None, time_stop="15:45:00", min_credit=None, mode="mid",
              stale=None, per_day=1):
    return StrategyBlueprint.model_validate({
        "id": "t", "name": "t", "underlying": "SPX",
        "entry_rules": {"time_window": ["09:35:00", "09:35:00"], "min_credit": min_credit,
                        "max_trades_per_day": per_day},
        "legs": [
            {"id": "short", "action": "SELL", "type": "PUT", "selector": {"by": "fixed_strike", "value": 5800}},
            {"id": "long", "action": "BUY", "type": "PUT", "selector": {"by": "fixed_strike", "value": 5795}},
        ],
        "exit_rules": {"take_profit_pct": tp, "credit_stop_loss_multiple": sl, "time_stop": time_stop},
        "execution_model": {"pricing_mode": mode, "slippage_pct_of_spread": 0.25,
                            "stale_quote_filter": stale},
    })


def run(script, bp, res="1s", end=D1):
    return run_backtest(bp, Stub(script), D1, end, res)


def constant(day, idx):
    return BASE


def test_constant_market_pnl_by_pricing_mode_and_time_stop():
    for mode, expected_pnl in (("mid", 0.0), ("modeled", -10.0), ("natural", -40.0)):
        r = run(constant, blueprint(mode=mode))
        (t,) = r.trades
        assert t.exit_reason == "time_stop"
        assert t.exit_ts == datetime(2026, 1, 5, 15, 45)
        assert t.pnl == pytest.approx(expected_pnl)
    r = run(constant, blueprint(mode="modeled"))
    t = r.trades[0]
    assert (t.entry_price, t.entry_credit, t.exit_price) == pytest.approx((-1.95, 1.95, -2.05))
    assert t.pnl_mid == 0 and t.slippage_drag == pytest.approx(10.0)
    assert r.summary.total_slippage_drag == pytest.approx(10.0)


def test_take_profit_fires_on_exact_second():
    # Credit 2.00; TP at 50% = $100. From 09:36:00 mid -> -0.90 => P&L +$110.
    def script(day, idx):
        if idx >= sec(9, 36):
            return {SHORT: (0.90, 1.10), LONG: (0.05, 0.15)}
        return BASE
    r = run(script, blueprint(tp=0.5, sl=3.0))
    (t,) = r.trades
    assert t.exit_reason == "take_profit"
    assert t.exit_ts == datetime(2026, 1, 5, 9, 36, 0)
    assert t.pnl == pytest.approx(110.0)
    assert r.summary.exit_counts == {"take_profit": 1}


def test_stop_loss_and_sl_beats_tp_priority():
    # Mid -> -5.00: P&L = (-5 + 2) * 100 = -$300 <= -1.0 * $200.
    def script(day, idx):
        if idx >= sec(9, 40):
            return {SHORT: (6.0, 6.2), LONG: (1.0, 1.2)}
        return BASE
    (t,) = run(script, blueprint(tp=0.5, sl=2.0)).trades
    assert (t.exit_reason, t.pnl) == ("stop_loss", pytest.approx(-300.0))
    assert t.exit_ts == datetime(2026, 1, 5, 9, 40, 0)


def spike(seconds, start=sec(9, 40), bid=(6.0, 6.2)):
    """A stop-loss-sized spike that lasts ``seconds`` seconds, then recovers."""
    def script(day, idx):
        if start <= idx < start + seconds:
            return {SHORT: bid, LONG: (1.0, 1.2)}
        return BASE
    return script


def test_persistence_blocks_short_spike_but_not_sustained_one():
    stale = {"ignore_zero_bid": False, "min_persistence_seconds": 3}
    short = run(spike(2), blueprint(sl=2.0, stale=stale)).trades[0]
    assert short.exit_reason == "time_stop"            # 2s < 3s: ignored
    sustained = run(spike(5), blueprint(sl=2.0, stale=stale)).trades[0]
    assert sustained.exit_reason == "stop_loss"
    assert sustained.exit_ts == datetime(2026, 1, 5, 9, 40, 2)  # third consecutive second
    no_filter = run(spike(1), blueprint(sl=2.0)).trades[0]
    assert no_filter.exit_reason == "stop_loss"        # one glitchy tick is enough


def test_persistence_counts_samples_at_coarse_resolution():
    # At 1m resolution 3 seconds rounds up to one sample.
    stale = {"ignore_zero_bid": False, "min_persistence_seconds": 3}
    t = run(spike(120), blueprint(sl=2.0, stale=stale), res="1m").trades[0]
    assert t.exit_reason == "stop_loss"


def test_zero_bid_ticks_are_ignored_only_when_filter_on():
    # A bad print: the short leg quotes bid 0 and a huge ask for one second, which
    # would read as a large loss if taken at face value.
    def glitch(day, idx):
        if idx == sec(9, 40):
            return {SHORT: (0.0, 12.0), LONG: (1.0, 1.2)}  # mid 6.0 -> P&L -$290
        return BASE
    on = {"ignore_zero_bid": True, "min_persistence_seconds": 1}
    assert run(glitch, blueprint(sl=2.0, stale=on)).trades[0].exit_reason == "time_stop"
    assert run(glitch, blueprint(sl=2.0)).trades[0].exit_reason == "stop_loss"


def test_stale_quote_at_entry_skips_that_scan():
    def stale_entry(day, idx):
        return {SHORT: (0.0, 3.2), LONG: BASE[LONG]} if idx == sec(9, 35) else BASE
    on = {"ignore_zero_bid": True, "min_persistence_seconds": 1}
    assert run(stale_entry, blueprint(stale=on)).trades == []  # window is one second wide


def test_min_credit_gates_entry_by_pricing_mode():
    assert run(constant, blueprint(min_credit=2.5)).summary.n_trades == 0
    assert run(constant, blueprint(min_credit=1.9, mode="modeled")).summary.n_trades == 1
    # Natural credit is 1.80, below 1.9.
    assert run(constant, blueprint(min_credit=1.9, mode="natural")).summary.n_trades == 0


def test_time_stop_is_honoured_at_every_resolution():
    for res in ("1s", "15s", "1m", "5m", "1d"):
        (t,) = run(constant, blueprint(), res=res).trades
        assert t.exit_ts == datetime(2026, 1, 5, 15, 45), res
        assert t.exit_reason == "time_stop"


def test_coarse_resolution_hides_a_brief_spike():
    # A 20s stop-loss spike is caught at 1s but missed entirely at 5m sampling.
    script = spike(20, start=sec(10, 3, 7))
    fine = run(script, blueprint(sl=2.0), res="1s")
    coarse = run(script, blueprint(sl=2.0), res="5m")
    assert fine.trades[0].exit_reason == "stop_loss" and not fine.coarse_data_warning
    assert coarse.trades[0].exit_reason == "time_stop" and coarse.coarse_data_warning


def test_resolution_metadata():
    expect = {"1s": (1, False), "15s": (15, True), "1m": (60, True), "5m": (300, True), "1d": (86400, True)}
    for res, (secs, warn) in expect.items():
        r = run(constant, blueprint(), res=res)
        assert (r.resolution, r.resolution_seconds, r.coarse_data_warning) == (res, secs, warn)


def test_end_of_data_when_no_time_stop():
    (t,) = run(constant, blueprint(time_stop=None)).trades
    assert t.exit_reason == "end_of_data"
    assert t.exit_ts == datetime(2026, 1, 5, 15, 59, 59)


def test_summary_stats_across_days():
    # Day 1: take profit (+$110). Day 2: stop loss (-$300). Net -190, drawdown 300.
    def script(day, idx):
        if idx >= sec(9, 40):
            return {SHORT: (0.90, 1.10), LONG: (0.05, 0.15)} if day == D1 else \
                   {SHORT: (6.0, 6.2), LONG: (1.0, 1.2)}
        return BASE
    r = run(script, blueprint(tp=0.5, sl=2.0), end=D2)
    s = r.summary
    assert (s.n_trades, s.win_rate, s.net_pnl, s.max_drawdown) == (2, 0.5, -190.0, 300.0)
    assert [p.equity for p in r.equity_curve] == [110.0, -190.0]
    assert s.exit_counts == {"take_profit": 1, "stop_loss": 1}
    assert [t.id for t in r.trades] == ["t-1", "t-2"]


def test_max_trades_per_day_and_reentry():
    bp = blueprint(tp=0.5, per_day=2)
    bp.entry_rules.time_window = ("09:35:00", "09:50:00")
    def script(day, idx):
        return {SHORT: (0.90, 1.10), LONG: (0.05, 0.15)} if idx >= sec(9, 36) else BASE
    r = run(script, bp)
    assert r.summary.n_trades == 2     # re-enters after the first exit, then capped


def test_ticks_recorded_up_to_exit_with_leg_quotes():
    def script(day, idx):
        return {SHORT: (0.90, 1.10), LONG: (0.05, 0.15)} if idx >= sec(9, 36) else BASE
    (t,) = run(script, blueprint(tp=0.5)).trades
    assert t.ticks[0].ts == t.entry_ts and t.ticks[-1].ts == t.exit_ts
    assert len(t.ticks) == 61
    assert t.ticks[0].legs[0].leg_id == "short" and t.ticks[0].legs[0].bid == 3.00
    assert t.ticks[0].mid == pytest.approx(-2.0) and t.ticks[-1].pnl == pytest.approx(110.0)


# --- integration with the synthetic market -----------------------------------


@pytest.fixture(scope="module")
def ic():
    return next(p for p in load_presets() if p.id == "spx_0dte_ic")


def test_synthetic_backtest_runs_all_presets_and_is_deterministic(ic):
    for bp in load_presets():
        a = run_backtest(bp, SyntheticQuoteGenerator(seed=5), D1, date(2026, 1, 9), "5m", keep_ticks=False)
        b = run_backtest(bp, SyntheticQuoteGenerator(seed=5), D1, date(2026, 1, 9), "5m", keep_ticks=False)
        assert a == b and a.coarse_data_warning
        assert all(t.slippage_drag >= -1e-9 for t in a.trades)


def test_same_blueprint_runs_at_1s_and_5m(ic):
    gen = SyntheticQuoteGenerator(seed=5)
    fine = run_backtest(ic, gen, D1, D1, "1s", keep_ticks=False)
    coarse = run_backtest(ic, gen, D1, D1, "5m", keep_ticks=False)
    assert not fine.coarse_data_warning and coarse.coarse_data_warning
    assert fine.summary.n_trades == coarse.summary.n_trades == 1
    assert [l.contract_id for l in fine.trades[0].legs] == [l.contract_id for l in coarse.trades[0].legs]


def test_weekends_are_skipped(ic):
    r = run_backtest(ic, SyntheticQuoteGenerator(seed=5), date(2026, 1, 9), date(2026, 1, 12), "5m", keep_ticks=False)
    assert {t.entry_ts.date() for t in r.trades} == {date(2026, 1, 9), date(2026, 1, 12)}


# --- stop-loss conventions (issue #12) -------------------------------------------


def custom(exit_rules, *, buy_high=False, width_legs=None):
    """The fixture spread with arbitrary exit rules; buy_high makes it a debit spread."""
    bp = blueprint()
    data = bp.model_dump()
    data["exit_rules"] = {"time_stop": "15:45:00", **exit_rules}
    if buy_high:
        data["legs"][0]["action"], data["legs"][1]["action"] = "BUY", "SELL"
    return StrategyBlueprint.model_validate(data)


def drop_at_940(day, idx):
    if idx >= sec(9, 40):
        return {SHORT: (2.0, 2.2), LONG: (1.0, 1.2)}   # mid spread 3.10-1.10 -> 1.00
    return BASE


def test_credit_stop_closes_at_n_times_the_credit():
    # Credit 2.00 (mid), N = 1.4: stop when the buyback reaches 2.80 (a $80 loss);
    # the scripted move takes it to 3.00, so the trade closes with a $100 loss.
    def script(day, idx):
        if idx >= sec(9, 40):
            return {SHORT: (4.0, 4.2), LONG: (1.0, 1.2)}   # buyback 3.10 - 1.10 = 3.00
        return BASE
    (t,) = run(script, custom({"credit_stop_loss_multiple": 1.4})).trades
    assert (t.exit_reason, t.pnl) == ("stop_loss", pytest.approx(-100.0))
    # N = 2.0 needs a buyback of 4.00, so the same move does not stop it out.
    (t,) = run(script, custom({"credit_stop_loss_multiple": 2.0})).trades
    assert t.exit_reason == "time_stop"


def test_debit_stop_closes_after_losing_a_fraction_of_the_debit():
    # Debit 2.00 at mid; a 40% stop fires at a $80 loss; the move takes it to 1.00 ($100 loss).
    (t,) = run(drop_at_940, custom({"debit_stop_loss_pct": 0.4}, buy_high=True)).trades
    assert t.entry_price == pytest.approx(2.0)
    assert (t.exit_reason, t.pnl) == ("stop_loss", pytest.approx(-100.0))
    (t,) = run(drop_at_940, custom({"debit_stop_loss_pct": 0.8}, buy_high=True)).trades
    assert t.exit_reason == "time_stop"


def test_wrong_stop_field_for_the_spread_type_is_an_error():
    with pytest.raises(StopRuleError, match="debit spread"):
        run(constant, custom({"credit_stop_loss_multiple": 2.0}, buy_high=True))
    with pytest.raises(StopRuleError, match="credit spread"):
        run(constant, custom({"debit_stop_loss_pct": 0.5}))


def test_stop_field_bounds():
    for bad in ({"credit_stop_loss_multiple": 1.0}, {"debit_stop_loss_pct": 1.5},
                {"debit_stop_loss_pct": 0}, {"stop_loss_multiple": 2.0}):
        with pytest.raises(ValueError):
            custom(bad)


def test_unreachable_stop_warns():
    # Width 5, credit 2.00 -> max loss 3.00. N = 4.0 would need a $6.00 loss.
    r = run(constant, custom({"credit_stop_loss_multiple": 4.0}))
    assert r.trades[0].stop_loss_unreachable and len(r.warnings) == 1
    r = run(constant, custom({"credit_stop_loss_multiple": 2.0}))
    assert not r.trades[0].stop_loss_unreachable and r.warnings == []

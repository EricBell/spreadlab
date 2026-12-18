from datetime import datetime

import pytest

from spreadlab.synthetic import SESSION_SECONDS, SyntheticQuoteGenerator

OPEN = datetime(2026, 1, 5, 9, 30, 0)
NOON = datetime(2026, 1, 5, 12, 0, 0)


def test_same_seed_is_deterministic():
    a, b = SyntheticQuoteGenerator(seed=7), SyntheticQuoteGenerator(seed=7)
    assert a.get_chain(NOON) == b.get_chain(NOON)


def test_different_seed_differs():
    a, b = SyntheticQuoteGenerator(seed=7), SyntheticQuoteGenerator(seed=8)
    assert a.underlying_price(NOON) != b.underlying_price(NOON)


def test_chain_shape_and_delta_sanity():
    gen = SyntheticQuoteGenerator()
    chain = gen.get_chain(NOON)
    assert len(chain) == 2 * len(gen.strikes())
    calls = sorted((e for e in chain if e.contract.type == "CALL"), key=lambda e: e.contract.strike)
    assert all(0 <= e.delta <= 1 for e in calls)
    assert calls[0].delta > calls[-1].delta  # deltas fall as strikes rise
    assert all(e.quote.ask >= e.quote.bid for e in chain)


def test_ids_are_unique_and_parse_back():
    gen = SyntheticQuoteGenerator()
    chain = gen.get_chain(NOON, dte=1)
    ids = [e.contract.id for e in chain]
    assert len(set(ids)) == len(ids)
    assert all(e.dte == 1 for e in chain)
    contract, dte = gen._parse_contract(ids[10], NOON.date())
    assert contract == chain[10].contract and dte == 1


def test_leg_quotes_resolution_sampling():
    gen = SyntheticQuoteGenerator()
    cid = gen.get_chain(NOON)[0].contract.id
    end = datetime(2026, 1, 5, 12, 5, 0)
    one = gen.get_leg_quotes(NOON, end, [cid], 1)[cid]
    sixty = gen.get_leg_quotes(NOON, end, [cid], 60)[cid]
    assert len(one) == 301 and len(sixty) == 6
    assert sixty[1] == one[60]  # coarse bars are samples of the same 1s path


def test_spread_widens_and_stale_bids_occur():
    gen = SyntheticQuoteGenerator(seed=3, stale_bid_prob=0.01)
    peak = max(range(SESSION_SECONDS), key=gen.stress)
    calm = min(range(SESSION_SECONDS), key=gen.stress)
    ts = lambda i: datetime(2026, 1, 5, 9, 30) + (datetime(2026, 1, 5, 9, 30, 1) - OPEN) * i
    atm = gen.get_chain(ts(calm))
    cid = min(atm, key=lambda e: abs(e.contract.strike - e.quote.underlying_price)).contract.id
    q_peak = gen.get_leg_quotes(ts(peak), ts(peak), [cid])[cid][0]
    q_calm = gen.get_leg_quotes(ts(calm), ts(calm), [cid])[cid][0]
    assert (q_peak.ask - q_peak.bid) > (q_calm.ask - q_calm.bid)

    quotes = gen.get_leg_quotes(NOON, datetime(2026, 1, 5, 13, 0), [cid])[cid]
    zero = sum(q.bid == 0 for q in quotes)
    assert 0 < zero < len(quotes) * 0.05


def test_out_of_session_and_bad_ids_rejected():
    gen = SyntheticQuoteGenerator()
    with pytest.raises(ValueError):
        gen.get_chain(datetime(2026, 1, 5, 17, 0))
    with pytest.raises(KeyError):
        gen.get_leg_quotes(NOON, NOON, ["bogus"])

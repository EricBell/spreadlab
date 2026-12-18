from datetime import datetime

import pytest

from spreadlab.models import StrategyBlueprint
from spreadlab.presets import load_presets
from spreadlab.resolver import ResolutionError, resolve_legs
from spreadlab.synthetic import SyntheticQuoteGenerator

NOON = datetime(2026, 1, 5, 12, 0, 0)


@pytest.fixture(scope="module")
def chain():
    return SyntheticQuoteGenerator(seed=11).get_chain(NOON)


def bp(legs):
    return StrategyBlueprint.model_validate(
        {"id": "t", "name": "t", "underlying": "SPX", "legs": legs}
    )


def test_delta_selector_is_closest_to_target(chain):
    (r,) = resolve_legs(
        bp([{"id": "a", "action": "SELL", "type": "PUT", "selector": {"by": "delta", "value": -0.15}}]),
        chain,
    )
    puts = [e for e in chain if e.contract.type == "PUT"]
    best = min(abs(e.delta + 0.15) for e in puts)
    assert abs(r.entry.delta + 0.15) == best


def test_atm_selector_is_closest_strike(chain):
    (r,) = resolve_legs(
        bp([{"id": "a", "action": "BUY", "type": "CALL", "selector": {"by": "atm"}}]), chain
    )
    spot = chain[0].quote.underlying_price
    assert abs(r.strike - spot) <= 2.5  # strike step is 5


def test_fixed_strike_selector(chain):
    (r,) = resolve_legs(
        bp([{"id": "a", "action": "BUY", "type": "CALL", "selector": {"by": "fixed_strike", "value": 5800}}]),
        chain,
    )
    assert r.strike == 5800 and r.contract_id.endswith("_C_00580000")


def test_fixed_strike_missing_raises(chain):
    with pytest.raises(ResolutionError):
        resolve_legs(
            bp([{"id": "a", "action": "BUY", "type": "CALL", "selector": {"by": "fixed_strike", "value": 1}}]),
            chain,
        )


def test_offset_by_strikes_and_by_width(chain):
    legs = [
        {"id": "base", "action": "SELL", "type": "PUT", "selector": {"by": "fixed_strike", "value": 5800}},
        {"id": "n", "action": "BUY", "type": "PUT",
         "selector": {"by": "offset_from_leg", "ref": "base", "strikes": -5}},
        {"id": "w", "action": "BUY", "type": "PUT",
         "selector": {"by": "offset_from_leg", "ref": "base", "width": -20}},
        {"id": "x", "action": "BUY", "type": "CALL",
         "selector": {"by": "offset_from_leg", "ref": "base", "strikes": 0}},
    ]
    base, n, w, x = resolve_legs(bp(legs), chain)
    assert n.strike == 5775 and w.strike == 5780 and x.strike == 5800
    assert x.entry.contract.type == "CALL"  # offset works across option types


def test_offset_off_chain_raises(chain):
    legs = [
        {"id": "a", "action": "BUY", "type": "CALL", "selector": {"by": "atm"}},
        {"id": "b", "action": "SELL", "type": "CALL",
         "selector": {"by": "offset_from_leg", "ref": "a", "strikes": 1000}},
    ]
    with pytest.raises(ResolutionError):
        resolve_legs(bp(legs), chain)


def test_offset_leg_declared_before_its_ref(chain):
    legs = [
        {"id": "b", "action": "SELL", "type": "CALL",
         "selector": {"by": "offset_from_leg", "ref": "a", "strikes": 2}},
        {"id": "a", "action": "BUY", "type": "CALL", "selector": {"by": "atm"}},
    ]
    b, a = resolve_legs(bp(legs), chain)
    assert b.strike == a.strike + 10


def test_dte_override_and_inheritance():
    gen = SyntheticQuoteGenerator(seed=11)
    chain = gen.get_chain(NOON, dte=0) + gen.get_chain(NOON, dte=7)
    legs = [
        {"id": "far", "action": "BUY", "type": "CALL", "dte": 7, "selector": {"by": "atm"}},
        {"id": "child", "action": "SELL", "type": "CALL",
         "selector": {"by": "offset_from_leg", "ref": "far", "strikes": 1}},
        {"id": "near", "action": "SELL", "type": "CALL", "dte": 0, "selector": {"by": "atm"}},
    ]
    far, child, near = resolve_legs(bp(legs), chain)
    assert (far.dte, child.dte, near.dte) == (7, 7, 0)  # calendar-style legs
    assert near.entry.contract.expiration < far.entry.contract.expiration


def test_missing_dte_raises(chain):
    with pytest.raises(ResolutionError, match="dte=3"):
        resolve_legs(
            bp([{"id": "a", "action": "BUY", "type": "CALL", "dte": 3, "selector": {"by": "atm"}}]), chain
        )


@pytest.mark.parametrize("preset", load_presets(), ids=lambda p: p.id)
def test_every_preset_resolves(preset, chain):
    resolved = resolve_legs(preset, chain)
    assert len(resolved) == len(preset.legs)
    assert len({r.contract_id for r in resolved}) == len(resolved)


def test_iron_condor_structure(chain):
    ic = next(p for p in load_presets() if p.id == "spx_0dte_ic")
    r = {x.leg.id: x for x in resolve_legs(ic, chain)}
    assert r["long_put"].strike < r["short_put"].strike < r["short_call"].strike < r["long_call"].strike
    assert r["short_put"].strike == r["long_put"].strike + 25

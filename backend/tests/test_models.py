import copy
import json

import pytest
from pydantic import ValidationError

from spreadlab.models import StrategyBlueprint
from spreadlab.presets import PRESET_DIR, load_presets

IC = json.loads((PRESET_DIR / "iron_condor.json").read_text())


def test_all_presets_validate():
    names = {p.name for p in load_presets()}
    assert names == {
        "Put Credit Spread",
        "Call Debit Spread",
        "SPX 0DTE Iron Condor",
        "SPX 0DTE Iron Butterfly",
    }


def test_blueprint_roundtrips_json():
    bp = StrategyBlueprint.model_validate(IC)
    assert StrategyBlueprint.model_validate_json(bp.model_dump_json()) == bp


def test_signed_qty():
    bp = StrategyBlueprint.model_validate(IC)
    assert {leg.id: leg.signed_qty for leg in bp.legs} == {
        "short_put": -1, "long_put": 1, "short_call": -1, "long_call": 1,
    }


def _with(**changes):
    data = copy.deepcopy(IC)
    data.update(changes)
    return data


def test_duplicate_leg_ids_rejected():
    legs = copy.deepcopy(IC["legs"])
    legs[1]["id"] = legs[0]["id"]
    with pytest.raises(ValidationError, match="unique"):
        StrategyBlueprint.model_validate(_with(legs=legs))


def test_unknown_ref_rejected():
    legs = copy.deepcopy(IC["legs"])
    legs[1]["selector"]["ref"] = "nope"
    with pytest.raises(ValidationError, match="unknown leg"):
        StrategyBlueprint.model_validate(_with(legs=legs))


def test_ref_cycle_rejected():
    legs = [
        {"id": "a", "action": "BUY", "type": "CALL",
         "selector": {"by": "offset_from_leg", "ref": "b", "strikes": 1}},
        {"id": "b", "action": "SELL", "type": "CALL",
         "selector": {"by": "offset_from_leg", "ref": "a", "strikes": 1}},
    ]
    with pytest.raises(ValidationError, match="cycle"):
        StrategyBlueprint.model_validate(_with(legs=legs))


def test_self_ref_rejected():
    legs = [{"id": "a", "action": "BUY", "type": "CALL",
             "selector": {"by": "offset_from_leg", "ref": "a", "strikes": 1}}]
    with pytest.raises(ValidationError, match="cycle"):
        StrategyBlueprint.model_validate(_with(legs=legs))


@pytest.mark.parametrize("extra", [{}, {"strikes": 1, "width": 5.0}])
def test_offset_needs_exactly_one_of_strikes_or_width(extra):
    legs = [
        {"id": "a", "action": "BUY", "type": "CALL", "selector": {"by": "atm"}},
        {"id": "b", "action": "SELL", "type": "CALL",
         "selector": {"by": "offset_from_leg", "ref": "a", **extra}},
    ]
    with pytest.raises(ValidationError, match="exactly one"):
        StrategyBlueprint.model_validate(_with(legs=legs))


def test_unknown_selector_and_extra_fields_rejected():
    legs = copy.deepcopy(IC["legs"])
    legs[0]["selector"] = {"by": "magic"}
    with pytest.raises(ValidationError):
        StrategyBlueprint.model_validate(_with(legs=legs))
    with pytest.raises(ValidationError):
        StrategyBlueprint.model_validate(_with(bogus=1))

import copy
import json

import pytest
from fastapi.testclient import TestClient

from spreadlab.main import app
from spreadlab.presets import PRESET_DIR

client = TestClient(app)
IC = json.loads((PRESET_DIR / "iron_condor.json").read_text())
RANGE = {"start_date": "2026-01-05", "end_date": "2026-01-06"}


@pytest.fixture(autouse=True)
def strategy_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("SPREADLAB_STRATEGY_DIR", str(tmp_path / "strategies"))


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


# --- strategies ---------------------------------------------------------------


def test_list_has_four_presets():
    entries = client.get("/api/strategies").json()
    assert {e["blueprint"]["name"] for e in entries if e["source"] == "preset"} == {
        "Put Credit Spread", "Call Debit Spread", "SPX 0DTE Iron Condor", "SPX 0DTE Iron Butterfly",
    }


def test_save_then_list_roundtrip():
    bp = {**IC, "id": "my_ic", "name": "Mine"}
    r = client.post("/api/strategies", json=bp)
    assert r.status_code == 201 and r.json()["source"] == "saved"
    saved = [e for e in client.get("/api/strategies").json() if e["source"] == "saved"]
    assert [e["blueprint"]["id"] for e in saved] == ["my_ic"]
    # Saving the same id again edits it.
    client.post("/api/strategies", json={**bp, "name": "Renamed"})
    saved = [e for e in client.get("/api/strategies").json() if e["source"] == "saved"]
    assert [e["blueprint"]["name"] for e in saved] == ["Renamed"]


def test_save_rejects_invalid_blueprints():
    bad = copy.deepcopy(IC)
    bad["legs"][1]["selector"]["ref"] = "ghost"
    assert client.post("/api/strategies", json={**bad, "id": "x"}).status_code == 422
    assert client.post("/api/strategies", json={**IC, "id": "../evil"}).status_code == 422
    assert client.post("/api/strategies", json={**IC, "id": "a b"}).status_code == 422


def test_cannot_overwrite_a_preset():
    assert client.post("/api/strategies", json=IC).status_code == 409


# --- backtest -----------------------------------------------------------------


def run(**kw):
    return client.post("/api/backtest", json={"strategy_id": "spx_0dte_ic", **RANGE, "resolution": "5m", **kw})


def test_backtest_by_strategy_id():
    r = run()
    assert r.status_code == 200
    body = r.json()
    assert body["resolution"] == "5m" and body["coarse_data_warning"] is True
    assert body["summary"]["n_trades"] == 2 == len(body["trades"]) == len(body["equity_curve"])
    assert all(t["ticks"] == [] for t in body["trades"])  # ticks come from their own endpoint
    assert body["trades"][0]["id"].startswith(body["run_id"])


def test_backtest_by_inline_blueprint_and_execution_override():
    mid = client.post("/api/backtest", json={
        "blueprint": IC, **RANGE, "resolution": "5m",
        "execution_model": {"pricing_mode": "mid"},
    }).json()
    natural = client.post("/api/backtest", json={
        "blueprint": IC, **RANGE, "resolution": "5m",
        "execution_model": {"pricing_mode": "natural"},
    }).json()
    assert mid["pricing_mode"] == "mid" and natural["pricing_mode"] == "natural"
    assert mid["summary"]["total_slippage_drag"] == 0
    assert natural["summary"]["total_slippage_drag"] > 0


def test_backtest_1s_is_not_coarse():
    body = client.post("/api/backtest", json={
        "strategy_id": "spx_0dte_ic", "start_date": "2026-01-05", "end_date": "2026-01-05",
        "resolution": "1s",
    }).json()
    assert body["coarse_data_warning"] is False


def test_seed_changes_the_market_and_is_deterministic():
    a, b, c = run(seed=1).json(), run(seed=1).json(), run(seed=2).json()
    strip = lambda x: [(t["entry_ts"], t["pnl"]) for t in x["trades"]]
    assert strip(a) == strip(b) and strip(a) != strip(c)


@pytest.mark.parametrize("body, status", [
    ({"strategy_id": "nope", **RANGE}, 404),
    ({**RANGE}, 422),                                           # neither
    ({"strategy_id": "spx_0dte_ic", "blueprint": IC, **RANGE}, 422),  # both
    ({"strategy_id": "spx_0dte_ic", "start_date": "2026-01-06", "end_date": "2026-01-05"}, 422),
    ({"strategy_id": "spx_0dte_ic", "start_date": "2026-01-01", "end_date": "2026-06-01"}, 422),
    ({"strategy_id": "spx_0dte_ic", **RANGE, "resolution": "2m"}, 422),
    ({"blueprint": {**IC, "legs": []}, **RANGE}, 422),
])
def test_backtest_validation(body, status):
    assert client.post("/api/backtest", json=body).status_code == status


def test_saved_strategy_can_be_run_by_id():
    client.post("/api/strategies", json={**IC, "id": "mine"})
    r = client.post("/api/backtest", json={"strategy_id": "mine", **RANGE, "resolution": "5m"})
    assert r.status_code == 200 and r.json()["blueprint_id"] == "mine"


# --- ticks --------------------------------------------------------------------


def first_trade(resolution="1m"):
    body = run(resolution=resolution).json()
    return body["trades"][0]


def test_ticks_at_run_resolution_end_at_trade_pnl():
    t = first_trade("1m")
    r = client.get(f"/api/trades/{t['id']}/ticks", params={"resolution": "1m"})
    assert r.status_code == 200
    body = r.json()
    assert body["ticks"][0]["ts"] == t["entry_ts"] and body["ticks"][-1]["ts"] == t["exit_ts"]
    assert body["ticks"][-1]["pnl"] == pytest.approx(t["pnl"])
    assert body["ticks"][0]["pnl"] <= 0  # same quotes: you can only lose the open-to-close spread
    assert body["coarse_data_warning"] is True
    leg_ids = {leg["leg_id"] for leg in body["ticks"][0]["legs"]}
    assert leg_ids == {"short_put", "long_put", "short_call", "long_call"}


def test_ticks_finer_resolution_has_more_points_and_same_endpoints():
    t = first_trade("5m")
    coarse = client.get(f"/api/trades/{t['id']}/ticks", params={"resolution": "5m"}).json()
    fine = client.get(f"/api/trades/{t['id']}/ticks", params={"resolution": "1s"}).json()
    assert len(fine["ticks"]) > len(coarse["ticks"])
    assert fine["ticks"][0]["ts"] == coarse["ticks"][0]["ts"]
    assert fine["ticks"][-1]["ts"] == coarse["ticks"][-1]["ts"]
    assert fine["coarse_data_warning"] is False


def test_tp_sl_price_lines():
    t = first_trade("5m")
    body = client.get(f"/api/trades/{t['id']}/ticks", params={"resolution": "5m"}).json()
    credit = -body["entry_price"]
    # Preset: TP 50%, SL closes at 2.0x the credit (a loss of 1x the credit).
    assert body["take_profit_price"] == pytest.approx(body["entry_price"] + 0.5 * credit, abs=1e-3)
    assert body["stop_loss_price"] == pytest.approx(-2.0 * credit, abs=1e-3)


def test_wrong_stop_field_for_spread_type_is_422():
    ic = copy.deepcopy(IC)
    ic["exit_rules"] = {"debit_stop_loss_pct": 0.5, "time_stop": "15:45:00"}
    r = client.post("/api/backtest", json={"blueprint": ic, **RANGE, "resolution": "5m"})
    assert r.status_code == 422 and "credit spread" in r.json()["detail"]


def test_ticks_unknown_trade_and_bad_resolution():
    assert client.get("/api/trades/nope/ticks").status_code == 404
    t = first_trade()
    assert client.get(f"/api/trades/{t['id']}/ticks", params={"resolution": "9m"}).status_code == 422

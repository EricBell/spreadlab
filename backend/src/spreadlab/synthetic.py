"""Deterministic 1-second synthetic options quote generator.

Everything is a pure function of ``(seed, contract, timestamp)``, so the same
seed always reproduces the same market and any second can be queried directly.

Realism features:
* Random-walk underlying with a few seeded volatility spikes.
* Bid-ask spread widens (and IV rises) during spikes.
* Occasional stale quotes: ``bid == 0.00`` on a small fraction of seconds.
"""

from __future__ import annotations

import math
import random
import zlib
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from .chain import ChainEntry, Contract, Quote

SESSION_OPEN = time(9, 30)
SESSION_CLOSE = time(16, 0)
SESSION_SECONDS = 6 * 3600 + 30 * 60  # 23,400
SECONDS_PER_YEAR = 252 * SESSION_SECONDS
RISK_FREE = 0.04
TICK = 0.05


def _norm_cdf(x: float) -> float:
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def black_scholes(
    spot: float, strike: float, kind: str, t_years: float, iv: float, r: float = RISK_FREE
) -> tuple[float, float]:
    """Return (price, delta) for a European option."""
    t_years = max(t_years, 1e-9)
    vol_t = iv * math.sqrt(t_years)
    d1 = (math.log(spot / strike) + (r + 0.5 * iv * iv) * t_years) / vol_t
    d2 = d1 - vol_t
    disc = math.exp(-r * t_years)
    if kind == "CALL":
        return spot * _norm_cdf(d1) - strike * disc * _norm_cdf(d2), _norm_cdf(d1)
    return strike * disc * _norm_cdf(-d2) - spot * _norm_cdf(-d1), _norm_cdf(d1) - 1.0


@dataclass(frozen=True)
class _Session:
    path: list[float]
    spikes: list[tuple[float, float, float, float]]


class SyntheticQuoteGenerator:
    def __init__(
        self,
        seed: int = 42,
        underlying: str = "SPX",
        session_date: date = date(2026, 1, 5),
        base_price: float = 5800.0,
        strike_step: float = 5.0,
        strikes_each_side: int = 40,
        base_iv: float = 0.16,
        n_spikes: int = 3,
        stale_bid_prob: float = 0.004,
    ) -> None:
        self.seed = seed
        self.underlying = underlying
        self.session_date = session_date
        self.base_price = base_price
        self.strike_step = strike_step
        self.strikes_each_side = strikes_each_side
        self.base_iv = base_iv
        self.stale_bid_prob = stale_bid_prob

        self.n_spikes = n_spikes
        self._sessions: dict[date, _Session] = {}

    def _session(self, day: date) -> "_Session":
        if day not in self._sessions:
            self._sessions[day] = self._build_session(day)
        return self._sessions[day]

    def _build_session(self, day: date) -> "_Session":
        rng = random.Random(f"{self.seed}:{day.isoformat()}")
        # Underlying path: seeded random walk with mild mean reversion.
        spot, path = self.base_price, []
        for _ in range(SESSION_SECONDS):
            spot += rng.gauss(0, 0.45) + (self.base_price - spot) * 0.0005
            path.append(spot)
        # Volatility spikes: (center second, width, price shock, intensity).
        spikes = [
            (
                rng.randrange(600, SESSION_SECONDS - 600),
                rng.uniform(10, 30),
                rng.choice([-1, 1]) * rng.uniform(6, 18),
                rng.uniform(0.5, 1.0),
            )
            for _ in range(self.n_spikes)
        ]
        path = [
            p + sum(shock * math.exp(-0.5 * ((i - c) / w) ** 2) for c, w, shock, _ in spikes)
            for i, p in enumerate(path)
        ]
        return _Session(path=path, spikes=spikes)

    # -- time helpers ---------------------------------------------------------

    def _second_index(self, ts: datetime) -> int:
        open_dt = datetime.combine(ts.date(), SESSION_OPEN)
        idx = int((ts - open_dt).total_seconds())
        if ts.weekday() >= 5 or not 0 <= idx < SESSION_SECONDS:
            raise ValueError(f"{ts} is outside the regular session")
        return idx

    def _ts(self, day: date, idx: int) -> datetime:
        return datetime.combine(day, SESSION_OPEN) + timedelta(seconds=idx)

    def trading_days(self, start: date, end: date) -> list[date]:
        """Weekdays in [start, end]; the synthetic market has no holidays."""
        days = (start + timedelta(days=i) for i in range((end - start).days + 1))
        return [d for d in days if d.weekday() < 5]

    def session_bounds(self, day: date) -> tuple[datetime, datetime]:
        """First and last 1-second timestamps of the day's regular session."""
        return self._ts(day, 0), self._ts(day, SESSION_SECONDS - 1)

    # -- market state ---------------------------------------------------------

    def underlying_price(self, ts: datetime) -> float:
        return round(self._session(ts.date()).path[self._second_index(ts)], 2)

    def stress(self, idx: int, day: date | None = None) -> float:
        """0 in calm markets, up to ~1 at the peak of a spike."""
        spikes = self._session(day or self.session_date).spikes
        return min(1.0, sum(k * math.exp(-0.5 * ((idx - c) / w) ** 2) for c, w, _, k in spikes))

    def _hash_unit(self, *parts: object) -> float:
        key = ":".join(str(p) for p in (self.seed, *parts)).encode()
        return zlib.crc32(key) / 2**32

    # -- contracts and quotes -------------------------------------------------

    def contract(self, dte: int, strike: float, kind: str, day: date | None = None) -> Contract:
        exp = (day or self.session_date) + timedelta(days=dte)
        code = "C" if kind == "CALL" else "P"
        return Contract(
            id=f"{self.underlying}_{exp:%Y%m%d}_{code}_{int(round(strike * 100)):08d}",
            underlying=self.underlying,
            expiration=exp,
            strike=strike,
            type=kind,  # type: ignore[arg-type]
        )

    def strikes(self) -> list[float]:
        center = round(self.base_price / self.strike_step) * self.strike_step
        n = self.strikes_each_side
        return [center + i * self.strike_step for i in range(-n, n + 1)]

    def _quote(self, contract: Contract, dte: int, ts: datetime, idx: int) -> tuple[Quote, float]:
        day = ts.date()
        spot = self._session(day).path[idx]
        stress = self.stress(idx, day)
        t_years = (dte * SESSION_SECONDS + (SESSION_SECONDS - idx)) / SECONDS_PER_YEAR
        moneyness = math.log(contract.strike / spot)
        # Mild skew (puts richer) plus a stress-driven IV bump.
        iv = self.base_iv * (1 - 0.8 * moneyness) * (1 + 0.6 * stress)
        iv = max(0.05, iv)
        mid, delta = black_scholes(spot, contract.strike, contract.type, t_years, iv)
        mid = max(mid, TICK)
        half = max(TICK, (0.03 * mid**0.5 + 0.05) * (1 + 3.0 * stress)) / 2
        bid = max(TICK, round((mid - half) / TICK) * TICK)
        ask = max(bid + TICK, round((mid + half) / TICK) * TICK)
        if self._hash_unit("stale", contract.id, idx) < self.stale_bid_prob:
            bid = 0.0
        quote = Quote(
            ts=ts,
            contract_id=contract.id,
            bid=round(bid, 2),
            ask=round(ask, 2),
            underlying_price=round(spot, 2),
        )
        return quote, delta

    # -- public, provider-shaped API -----------------------------------------

    def get_chain(self, ts: datetime, dte: int = 0) -> list[ChainEntry]:
        idx = self._second_index(ts)
        entries = []
        for strike in self.strikes():
            for kind in ("CALL", "PUT"):
                contract = self.contract(dte, strike, kind, ts.date())
                quote, delta = self._quote(contract, dte, ts, idx)
                entries.append(ChainEntry(contract=contract, quote=quote, delta=delta, dte=dte))
        return entries

    def get_leg_quotes(
        self,
        start_ts: datetime,
        end_ts: datetime,
        contract_ids: list[str],
        resolution_seconds: int = 1,
    ) -> dict[str, list[Quote]]:
        """Quotes for the given contracts, sampled every ``resolution_seconds``."""
        day = start_ts.date()
        by_id = {cid: self._parse_contract(cid, day) for cid in contract_ids}
        start, end = self._second_index(start_ts), self._second_index(end_ts)
        out: dict[str, list[Quote]] = {cid: [] for cid in contract_ids}
        for idx in range(start, end + 1, resolution_seconds):
            ts = self._ts(day, idx)
            for cid in contract_ids:
                contract, dte = by_id[cid]
                out[cid].append(self._quote(contract, dte, ts, idx)[0])
        return out

    def _parse_contract(self, contract_id: str, day: date) -> tuple[Contract, int]:
        try:
            underlying, exp_s, code, strike_s = contract_id.split("_")
            exp = datetime.strptime(exp_s, "%Y%m%d").date()
            strike = int(strike_s) / 100
            kind = {"C": "CALL", "P": "PUT"}[code]
        except (ValueError, KeyError) as exc:
            raise KeyError(f"malformed contract id: {contract_id}") from exc
        dte = (exp - day).days
        if underlying != self.underlying or dte < 0 or strike not in self.strikes():
            raise KeyError(f"unknown contract id: {contract_id}")
        return self.contract(dte, strike, kind, day), dte

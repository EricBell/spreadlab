"""Multi-price evaluation for any list of signed legs.

Sign convention (spec §4): BUY = +qty, SELL = -qty. A *price* is the signed
sum over legs, so a positive price is a net debit and a negative price a net
credit. All values are per share; multiply by the contract multiplier for $.

* ``mid``       sum(q * (bid+ask)/2)
* ``natural``   worst case. Opening: pay ask on longs, hit bid on shorts.
                Closing: sell longs at bid, buy shorts back at ask.
* ``modeled``   mid + slippage_pct * (natural - mid)

Cost basis of a position is its *open* price; its value is the *close* price,
so P&L per share = close_price - open_price.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

PricingMode = Literal["mid", "modeled", "natural"]


@dataclass(frozen=True)
class LegBook:
    """One leg's signed quantity and top-of-book."""

    signed_qty: int
    bid: float
    ask: float

    @property
    def valid(self) -> bool:
        """A usable two-sided quote: positive bid and ask above bid."""
        return self.bid > 0 and self.ask > self.bid


@dataclass(frozen=True)
class SpreadPrices:
    mid: float
    natural: float
    modeled: float

    def get(self, mode: PricingMode) -> float:
        return {"mid": self.mid, "natural": self.natural, "modeled": self.modeled}[mode]


def mid_price(legs: Sequence[LegBook]) -> float:
    return sum(l.signed_qty * (l.bid + l.ask) / 2 for l in legs)


def open_natural(legs: Sequence[LegBook]) -> float:
    return sum(l.signed_qty * (l.ask if l.signed_qty > 0 else l.bid) for l in legs)


def close_natural(legs: Sequence[LegBook]) -> float:
    return sum(l.signed_qty * (l.bid if l.signed_qty > 0 else l.ask) for l in legs)


def _prices(mid: float, natural: float, slippage_pct: float) -> SpreadPrices:
    return SpreadPrices(mid=mid, natural=natural, modeled=mid + slippage_pct * (natural - mid))


def open_prices(legs: Sequence[LegBook], slippage_pct: float) -> SpreadPrices:
    return _prices(mid_price(legs), open_natural(legs), slippage_pct)


def close_prices(legs: Sequence[LegBook], slippage_pct: float) -> SpreadPrices:
    return _prices(mid_price(legs), close_natural(legs), slippage_pct)


def legs_valid(legs: Sequence[LegBook]) -> bool:
    return all(l.valid for l in legs)

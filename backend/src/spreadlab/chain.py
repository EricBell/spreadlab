"""Market-data value types shared by data providers and the resolver."""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Contract(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str  # e.g. "SPX_20260105_C_05800"
    underlying: str
    expiration: date
    strike: float
    type: Literal["CALL", "PUT"]


class Quote(BaseModel):
    model_config = ConfigDict(frozen=True)

    ts: datetime
    contract_id: str
    bid: float
    ask: float
    underlying_price: float

    @property
    def mid(self) -> float:
        return (self.bid + self.ask) / 2


class ChainEntry(BaseModel):
    """One contract's quote and delta at a single timestamp."""

    model_config = ConfigDict(frozen=True)

    contract: Contract
    quote: Quote
    delta: float
    dte: int

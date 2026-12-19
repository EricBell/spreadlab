"""The data interface the backtest engine depends on.

``SyntheticQuoteGenerator`` implements it today. Other sources (for example a
real underlying price series, see issue #16) would plug in behind the same shape.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Protocol

from .chain import ChainEntry, Quote


class QuoteProvider(Protocol):
    def trading_days(self, start: date, end: date) -> list[date]: ...

    def session_bounds(self, day: date) -> tuple[datetime, datetime]:
        """First and last 1-second timestamps of the day's session."""
        ...

    def get_chain(self, ts: datetime, dte: int = 0) -> list[ChainEntry]: ...

    def get_leg_quotes(
        self,
        start_ts: datetime,
        end_ts: datetime,
        contract_ids: list[str],
        resolution_seconds: int = 1,
    ) -> dict[str, list[Quote]]: ...

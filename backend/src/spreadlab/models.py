"""Declarative strategy blueprint models.

There are deliberately no strategy-specific classes (no ``IronCondor``).
Every spread is an instance of :class:`StrategyBlueprint`.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- Leg selectors -----------------------------------------------------------


class DeltaSelector(_Model):
    by: Literal["delta"]
    value: float = Field(ge=-1.0, le=1.0)


class AtmSelector(_Model):
    by: Literal["atm"]


class FixedStrikeSelector(_Model):
    by: Literal["fixed_strike"]
    value: float = Field(gt=0)


class OffsetFromLegSelector(_Model):
    """Strike relative to another leg: N strikes on the grid, or a $ width."""

    by: Literal["offset_from_leg"]
    ref: str
    strikes: int | None = None
    width: float | None = None

    @model_validator(mode="after")
    def _exactly_one_offset(self) -> OffsetFromLegSelector:
        if (self.strikes is None) == (self.width is None):
            raise ValueError("offset_from_leg needs exactly one of 'strikes' or 'width'")
        return self


Selector = Annotated[
    DeltaSelector | AtmSelector | FixedStrikeSelector | OffsetFromLegSelector,
    Field(discriminator="by"),
]


# --- Legs --------------------------------------------------------------------


class Leg(_Model):
    id: str
    action: Literal["BUY", "SELL"]
    type: Literal["CALL", "PUT"]
    qty: int = Field(default=1, gt=0)
    selector: Selector
    # Days to expiration. If omitted, an offset leg inherits its ref leg's DTE,
    # otherwise 0.
    dte: int | None = Field(default=None, ge=0)

    @property
    def signed_qty(self) -> int:
        """BUY = +qty, SELL = -qty."""
        return self.qty if self.action == "BUY" else -self.qty


# --- Rules -------------------------------------------------------------------


class EntryRules(_Model):
    time_window: tuple[str, str] = ("09:35:00", "14:00:00")
    max_concurrent_positions: int = Field(default=1, ge=1)
    # Cap on entries per trading day (an extension to the spec's example
    # schema; stops a 1-position strategy re-entering every second after an exit).
    max_trades_per_day: int = Field(default=1, ge=1)
    min_credit: float | None = None


class ExitRules(_Model):
    take_profit_pct: float | None = Field(default=None, gt=0)
    # Credit spreads only: close when the spread costs N x the credit to buy back
    # (a loss of (N-1) x the credit), so N must exceed 1.
    credit_stop_loss_multiple: float | None = Field(default=None, gt=1)
    # Debit spreads only: close after losing this fraction of the debit paid.
    debit_stop_loss_pct: float | None = Field(default=None, gt=0, le=1)
    time_stop: str | None = None


class StaleQuoteFilter(_Model):
    ignore_zero_bid: bool = True
    min_persistence_seconds: int = Field(default=3, ge=1)


class ExecutionModel(_Model):
    pricing_mode: Literal["mid", "modeled", "natural"] = "modeled"
    slippage_pct_of_spread: float = Field(default=0.25, ge=0, le=1)
    stale_quote_filter: StaleQuoteFilter | None = None


# --- Blueprint ---------------------------------------------------------------


class StrategyBlueprint(_Model):
    id: str
    name: str
    underlying: str
    entry_rules: EntryRules = Field(default_factory=EntryRules)
    legs: list[Leg] = Field(min_length=1)
    exit_rules: ExitRules = Field(default_factory=ExitRules)
    execution_model: ExecutionModel = Field(default_factory=ExecutionModel)

    @model_validator(mode="after")
    def _validate_leg_graph(self) -> StrategyBlueprint:
        ids = [leg.id for leg in self.legs]
        if len(set(ids)) != len(ids):
            raise ValueError("leg ids must be unique")
        refs = {
            leg.id: leg.selector.ref
            for leg in self.legs
            if isinstance(leg.selector, OffsetFromLegSelector)
        }
        for leg_id, ref in refs.items():
            if ref not in ids:
                raise ValueError(f"leg '{leg_id}' references unknown leg '{ref}'")
        # Reject reference cycles (including self-reference).
        for start in refs:
            seen, cur = {start}, refs[start]
            while cur in refs:
                if cur in seen:
                    raise ValueError(f"offset_from_leg cycle involving leg '{start}'")
                seen.add(cur)
                cur = refs[cur]
        return self


# --- Resolutions -------------------------------------------------------------

Resolution = Literal["1s", "15s", "1m", "5m", "1d"]

RESOLUTION_SECONDS: dict[str, int] = {"1s": 1, "15s": 15, "1m": 60, "5m": 300, "1d": 86_400}

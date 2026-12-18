"""Resolve a blueprint's declarative legs into concrete contracts."""

from __future__ import annotations

from dataclasses import dataclass

from .chain import ChainEntry
from .models import (
    AtmSelector,
    DeltaSelector,
    FixedStrikeSelector,
    Leg,
    OffsetFromLegSelector,
    StrategyBlueprint,
)


class ResolutionError(ValueError):
    """A leg could not be mapped to a contract in the given chain."""


@dataclass(frozen=True)
class ResolvedLeg:
    leg: Leg
    entry: ChainEntry
    dte: int

    @property
    def contract_id(self) -> str:
        return self.entry.contract.id

    @property
    def strike(self) -> float:
        return self.entry.contract.strike

    @property
    def signed_qty(self) -> int:
        return self.leg.signed_qty


def _candidates(chain: list[ChainEntry], kind: str, dte: int) -> list[ChainEntry]:
    found = [e for e in chain if e.contract.type == kind and e.dte == dte]
    if not found:
        raise ResolutionError(f"no {kind} contracts at dte={dte} in chain")
    return sorted(found, key=lambda e: e.contract.strike)


def resolve_legs(blueprint: StrategyBlueprint, chain: list[ChainEntry]) -> list[ResolvedLeg]:
    """Resolve every leg, in blueprint order, against a chain snapshot."""
    by_id = {leg.id: leg for leg in blueprint.legs}
    resolved: dict[str, ResolvedLeg] = {}

    def resolve(leg_id: str) -> ResolvedLeg:
        if leg_id in resolved:
            return resolved[leg_id]
        leg = by_id[leg_id]
        sel = leg.selector

        if isinstance(sel, OffsetFromLegSelector):
            ref = resolve(sel.ref)
            dte = leg.dte if leg.dte is not None else ref.dte
            cands = _candidates(chain, leg.type, dte)
            if sel.strikes is not None:
                # Step along the strike grid from the reference strike.
                grid = [e.contract.strike for e in cands]
                nearest = min(range(len(grid)), key=lambda i: abs(grid[i] - ref.strike))
                idx = nearest + sel.strikes
                if not 0 <= idx < len(cands):
                    raise ResolutionError(
                        f"leg '{leg.id}': {sel.strikes:+d} strikes from '{sel.ref}' is off the chain"
                    )
                entry = cands[idx]
            else:
                target = ref.strike + sel.width
                entry = min(cands, key=lambda e: abs(e.contract.strike - target))
        else:
            dte = leg.dte if leg.dte is not None else 0
            cands = _candidates(chain, leg.type, dte)
            if isinstance(sel, DeltaSelector):
                entry = min(cands, key=lambda e: abs(e.delta - sel.value))
            elif isinstance(sel, AtmSelector):
                spot = cands[0].quote.underlying_price
                entry = min(cands, key=lambda e: abs(e.contract.strike - spot))
            elif isinstance(sel, FixedStrikeSelector):
                matches = [e for e in cands if e.contract.strike == sel.value]
                if not matches:
                    raise ResolutionError(f"leg '{leg.id}': no strike {sel.value} at dte={dte}")
                entry = matches[0]
            else:  # pragma: no cover - exhaustive over the Selector union
                raise ResolutionError(f"unsupported selector on leg '{leg.id}'")

        resolved[leg_id] = ResolvedLeg(leg=leg, entry=entry, dte=dte)
        return resolved[leg_id]

    return [resolve(leg.id) for leg in blueprint.legs]


def required_dtes(blueprint: StrategyBlueprint) -> set[int]:
    """Every DTE a blueprint touches, so callers know which chains to load."""
    by_id = {leg.id: leg for leg in blueprint.legs}

    def dte_of(leg: Leg) -> int:
        if leg.dte is not None:
            return leg.dte
        if isinstance(leg.selector, OffsetFromLegSelector):
            return dte_of(by_id[leg.selector.ref])
        return 0

    return {dte_of(leg) for leg in blueprint.legs}

import type { Blueprint, Leg, Selector, SelectorBy } from "./types";

export function defaultSelector(by: SelectorBy, legs: Leg[], selfId: string): Selector {
  switch (by) {
    case "delta":
      return { by, value: 0.15 };
    case "atm":
      return { by };
    case "fixed_strike":
      return { by, value: 5800 };
    case "offset_from_leg":
      return { by, ref: legs.find((l) => l.id !== selfId)?.id ?? "", strikes: 1 };
  }
}

export function newLeg(legs: Leg[]): Leg {
  let n = legs.length + 1;
  while (legs.some((l) => l.id === `leg_${n}`)) n++;
  return { id: `leg_${n}`, action: "BUY", type: "CALL", qty: 1, selector: { by: "atm" }, dte: 0 };
}

/** Rename a leg and keep offset_from_leg references pointing at it. */
export function renameLeg(bp: Blueprint, oldId: string, newId: string): Blueprint {
  return {
    ...bp,
    legs: bp.legs.map((l) => {
      const next = l.id === oldId ? { ...l, id: newId } : l;
      return next.selector.by === "offset_from_leg" && next.selector.ref === oldId
        ? { ...next, selector: { ...next.selector, ref: newId } }
        : next;
    }),
  };
}

/** Remove a leg; offset legs that referenced it are re-pointed at another leg. */
export function removeLeg(bp: Blueprint, id: string): Blueprint {
  const legs = bp.legs.filter((l) => l.id !== id);
  return {
    ...bp,
    legs: legs.map((l) => {
      if (l.selector.by !== "offset_from_leg" || l.selector.ref !== id) return l;
      const ref = legs.find((o) => o.id !== l.id)?.id ?? "";
      return { ...l, selector: { ...l.selector, ref } };
    }),
  };
}

/** Light structural check for the JSON editor; the server does the full validation. */
export function looksLikeBlueprint(v: unknown): v is Blueprint {
  if (typeof v !== "object" || v === null) return false;
  const o = v as Record<string, unknown>;
  return (
    typeof o.id === "string" &&
    Array.isArray(o.legs) &&
    typeof o.entry_rules === "object" &&
    typeof o.exit_rules === "object" &&
    typeof o.execution_model === "object"
  );
}

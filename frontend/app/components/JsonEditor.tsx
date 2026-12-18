"use client";

import { useEffect, useRef, useState } from "react";
import { looksLikeBlueprint } from "../lib/blueprint";
import type { Blueprint } from "../lib/types";

interface Props {
  blueprint: Blueprint;
  onChange: (bp: Blueprint) => void;
}

/**
 * Raw JSON view of the blueprint, kept in sync both ways. While the text is
 * not valid JSON the last good blueprint stays in effect and the error shows.
 */
export default function JsonEditor({ blueprint, onChange }: Props) {
  const canonical = JSON.stringify(blueprint, null, 2);
  const [text, setText] = useState(canonical);
  const [error, setError] = useState<string | null>(null);
  const emitted = useRef(canonical);

  // Builder edits (or a loaded preset) replace the text.
  useEffect(() => {
    if (canonical !== emitted.current) {
      emitted.current = canonical;
      setText(canonical);
      setError(null);
    }
  }, [canonical]);

  const edit = (next: string) => {
    setText(next);
    let parsed: unknown;
    try {
      parsed = JSON.parse(next);
    } catch (e) {
      setError((e as Error).message);
      return;
    }
    if (!looksLikeBlueprint(parsed)) {
      setError("Not a blueprint: needs id, legs, entry_rules, exit_rules and execution_model.");
      return;
    }
    setError(null);
    emitted.current = JSON.stringify(parsed, null, 2);
    onChange(parsed);
  };

  return (
    <div className="flex flex-col gap-1.5">
      <textarea
        value={text}
        onChange={(e) => edit(e.target.value)}
        spellCheck={false}
        aria-label="Blueprint JSON"
        aria-invalid={error != null}
        className="h-72 w-full resize-y rounded-lg border border-border bg-base p-2.5 font-mono text-[11px] leading-relaxed text-emerald-300/90 focus:border-accent focus:outline-none"
      />
      {error && <p className="font-mono text-[11px] text-loss">{error}</p>}
    </div>
  );
}

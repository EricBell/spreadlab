"use client";

import { useEffect, useRef, useState } from "react";

export interface Series {
  name: string;
  points: { x: number; y: number }[];
  color: string;
  dashed?: boolean;
  width?: number;
  opacity?: number;
}

export interface HLine {
  y: number;
  color: string;
  label: string;
}

interface Props {
  series: Series[];
  hlines?: HLine[];
  cursorX?: number | null;
  height?: number;
  label: string;
  xFormat: (x: number) => string;
  yFormat: (y: number) => string;
  onScrub?: (x: number) => void;
}

const M = { l: 58, r: 14, t: 12, b: 26 };

/** Keep each pixel column's min and max so spikes survive thinning. */
function decimate(pts: { x: number; y: number }[], buckets: number) {
  if (pts.length <= buckets * 2) return pts;
  const x0 = pts[0].x;
  const span = pts[pts.length - 1].x - x0 || 1;
  const out: { x: number; y: number }[] = [];
  let i = 0;
  for (let b = 0; b < buckets; b++) {
    const end = x0 + (span * (b + 1)) / buckets;
    let lo = pts[i];
    let hi = pts[i];
    while (i < pts.length && (pts[i].x <= end || b === buckets - 1)) {
      if (pts[i].y < lo.y) lo = pts[i];
      if (pts[i].y > hi.y) hi = pts[i];
      i++;
    }
    out.push(...(lo.x <= hi.x ? [lo, hi] : [hi, lo]));
  }
  return out;
}

export default function Chart({
  series,
  hlines = [],
  cursorX,
  height = 320,
  label,
  xFormat,
  yFormat,
  onScrub,
}: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(720);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => setWidth(Math.max(280, e.contentRect.width)));
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const all = series.flatMap((s) => s.points);
  if (all.length === 0) {
    return (
      <div ref={ref} style={{ height }} className="flex items-center justify-center text-sm text-slate-500">
        No data
      </div>
    );
  }

  const pw = width - M.l - M.r;
  const ph = height - M.t - M.b;
  let xMin = Infinity;
  let xMax = -Infinity;
  let yMin = Infinity;
  let yMax = -Infinity;
  for (const p of all) {
    xMin = Math.min(xMin, p.x);
    xMax = Math.max(xMax, p.x);
    yMin = Math.min(yMin, p.y);
    yMax = Math.max(yMax, p.y);
  }
  for (const h of hlines) {
    yMin = Math.min(yMin, h.y);
    yMax = Math.max(yMax, h.y);
  }
  if (xMax === xMin) xMax = xMin + 1;
  if (yMax === yMin) yMax = yMin + 1;
  const pad = (yMax - yMin) * 0.06;
  yMin -= pad;
  yMax += pad;

  const sx = (x: number) => M.l + ((x - xMin) / (xMax - xMin)) * pw;
  const sy = (y: number) => M.t + (1 - (y - yMin) / (yMax - yMin)) * ph;
  const path = (pts: { x: number; y: number }[]) =>
    decimate(pts, Math.floor(pw))
      .map((p, i) => `${i ? "L" : "M"}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`)
      .join("");

  const yTicks = Array.from({ length: 5 }, (_, i) => yMin + ((yMax - yMin) * i) / 4);
  const xTicks = Array.from({ length: 5 }, (_, i) => xMin + ((xMax - xMin) * i) / 4);

  const scrub = (e: React.PointerEvent<SVGSVGElement>) => {
    if (!onScrub) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const frac = (e.clientX - rect.left - M.l) / pw;
    onScrub(xMin + Math.min(1, Math.max(0, frac)) * (xMax - xMin));
  };

  return (
    <div ref={ref} className="w-full">
      <svg
        width={width}
        height={height}
        role="img"
        aria-label={label}
        onPointerMove={(e) => e.buttons === 1 && scrub(e)}
        onPointerDown={scrub}
        className="touch-none select-none"
      >
        {yTicks.map((t) => (
          <g key={t}>
            <line x1={M.l} x2={width - M.r} y1={sy(t)} y2={sy(t)} stroke="#232f44" strokeWidth={1} />
            <text x={M.l - 8} y={sy(t) + 4} textAnchor="end" className="fill-slate-400 font-mono text-[10px]">
              {yFormat(t)}
            </text>
          </g>
        ))}
        {xTicks.map((t, i) => (
          <text
            key={t}
            x={sx(t)}
            y={height - 8}
            textAnchor={i === 0 ? "start" : i === xTicks.length - 1 ? "end" : "middle"}
            className="fill-slate-400 font-mono text-[10px]"
          >
            {xFormat(t)}
          </text>
        ))}
        {hlines.map((h) => (
          <g key={h.label}>
            <line
              x1={M.l} x2={width - M.r} y1={sy(h.y)} y2={sy(h.y)}
              stroke={h.color} strokeWidth={1.25} strokeDasharray="5 4"
            />
            <text x={width - M.r - 4} y={sy(h.y) - 4} textAnchor="end" fill={h.color} className="font-mono text-[10px]">
              {h.label} {yFormat(h.y)}
            </text>
          </g>
        ))}
        {series.map((s) => (
          <path
            key={s.name}
            d={path(s.points)}
            fill="none"
            stroke={s.color}
            strokeWidth={s.width ?? 1.6}
            strokeDasharray={s.dashed ? "4 3" : undefined}
            opacity={s.opacity ?? 1}
            strokeLinejoin="round"
          />
        ))}
        {cursorX != null && cursorX >= xMin && cursorX <= xMax && (
          <line x1={sx(cursorX)} x2={sx(cursorX)} y1={M.t} y2={M.t + ph} stroke="#38bdf8" strokeWidth={1.5} />
        )}
      </svg>
    </div>
  );
}

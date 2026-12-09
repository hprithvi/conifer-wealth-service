import { useMemo } from "react";

/**
 * Many simulated paths drawn faintly, with the worst-10%, middle and best-10% lines on top and
 * the spread of final outcomes along the right edge. Seeded, so it draws the same every time.
 * Defaults reproduce the sample report's 3-month figures (13.4% annual volatility).
 */
interface Props { days?: number; dailyDrift?: number; dailyVol?: number; paths?: number; shown?: number; seed?: number; compact?: boolean }

function mulberry32(a: number) {
  return () => {
    a |= 0; a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

export function simulatePaths({ days = 63, dailyDrift = 0.0006, dailyVol = 0.0084, paths = 400, seed = 7 }: Props) {
  const rnd = mulberry32(seed);
  const gauss = () => Math.sqrt(-2 * Math.log(1 - rnd())) * Math.cos(2 * Math.PI * rnd());
  return Array.from({ length: paths }, () => {
    let v = 0;
    const p = [0];
    for (let d = 0; d < days; d++) { v = (1 + v) * Math.exp(dailyDrift + dailyVol * gauss()) - 1; p.push(v); }
    return p;
  });
}

export function percentileAt(all: number[][], day: number, q: number) {
  const s = all.map((p) => p[day]).sort((a, b) => a - b);
  return s[Math.min(s.length - 1, Math.floor(q * s.length))];
}

export function OutcomePaths({ shown = 70, compact = false, ...rest }: Props) {
  const W = 320, H = 200, PAD_R = compact ? 34 : 70, top = 8, bottom = 16;
  const { lines, bands, hist, yOf, ends } = useMemo(() => {
    const all = simulatePaths(rest);
    const days = all[0].length - 1;
    const finals = all.map((p) => p[days]);
    const lo = Math.min(...finals, -0.02), hi = Math.max(...finals, 0.02);
    const x = (d: number) => (d / days) * (W - PAD_R);
    const y = (v: number) => top + ((hi - v) / (hi - lo)) * (H - top - bottom);
    const path = (p: number[]) => p.map((v, d) => `${d ? "L" : "M"}${x(d).toFixed(1)} ${y(v).toFixed(1)}`).join("");
    const q = (k: number) => Array.from({ length: days + 1 }, (_, d) => percentileAt(all, d, k));
    const bandsOut = { p10: path(q(0.1)), p50: path(q(0.5)), p90: path(q(0.9)) };
    const bins = 24, counts = new Array(bins).fill(0);
    finals.forEach((f) => counts[Math.min(bins - 1, Math.floor(((f - lo) / (hi - lo)) * bins))]++);
    const max = Math.max(...counts);
    const bh = (H - top - bottom) / bins;
    const histOut = counts.map((c, i) => ({ y: top + (bins - 1 - i) * bh, h: bh - 1, w: (c / max) * (compact ? 26 : 30) }));
    return {
      lines: all.slice(0, shown).map(path), bands: bandsOut, hist: histOut, yOf: y,
      ends: { p10: percentileAt(all, days, 0.1), p50: percentileAt(all, days, 0.5), p90: percentileAt(all, days, 0.9) },
    };
  }, [shown, compact, rest.days, rest.dailyDrift, rest.dailyVol, rest.paths, rest.seed]);

  const fmt = (v: number) => `${v >= 0 ? "+" : "−"}${Math.abs(v * 100).toFixed(1)}%`;
  const x0 = W - PAD_R;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="paths" role="img"
      aria-label={`Simulated outcomes: worst 10% ${fmt(ends.p10)}, middle ${fmt(ends.p50)}, best 10% ${fmt(ends.p90)}`}>
      <line x1="0" x2={x0} y1={yOf(0)} y2={yOf(0)} className="zero" />
      <g className="spag">{lines.map((d, i) => <path key={i} d={d} />)}</g>
      <path d={bands.p90} className="q q90" />
      <path d={bands.p10} className="q q10" />
      <path d={bands.p50} className="q q50" />
      <g className="hist">{hist.map((b, i) => <rect key={i} x={x0 + 2} y={b.y} width={b.w} height={b.h} />)}</g>
      {!compact && (
        <g className="lbl">
          <text x={x0 + 36} y={yOf(ends.p90) + 4}>best 10%</text>
          <text x={x0 + 36} y={yOf(ends.p50) + 4} className="strong">middle</text>
          <text x={x0 + 36} y={yOf(ends.p10) + 4}>worst 10%</text>
        </g>
      )}
    </svg>
  );
}

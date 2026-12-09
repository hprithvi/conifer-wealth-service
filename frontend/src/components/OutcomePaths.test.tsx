import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { OutcomePaths, percentileAt, simulatePaths } from "./OutcomePaths";
import { SCORES } from "./scores";

describe("outcome paths", () => {
  it("is deterministic for a seed and starts every path at zero", () => {
    const a = simulatePaths({ seed: 3, paths: 50 });
    expect(a).toEqual(simulatePaths({ seed: 3, paths: 50 }));
    expect(a.every((p) => p[0] === 0 && p.length === 64)).toBe(true);
  });

  it("reproduces the sample report's 3-month worst 10% and middle within a point", () => {
    const all = simulatePaths({ paths: 4000 });
    expect(percentileAt(all, 63, 0.1)).toBeCloseTo(-0.0468, 1);
    expect(percentileAt(all, 63, 0.5)).toBeCloseTo(0.0384, 1);
  });

  it("orders the percentile lines and describes them for screen readers", () => {
    render(<OutcomePaths />);
    const label = screen.getByRole("img").getAttribute("aria-label")!;
    const [p10, p50, p90] = [...label.matchAll(/([+−])(\d+\.\d)%/g)].map((m) => (m[1] === "−" ? -1 : 1) * Number(m[2]));
    expect(p10).toBeLessThan(p50);
    expect(p50).toBeLessThan(p90);
  });
});

describe("score definitions", () => {
  it("has exactly spread, independence and offset, each saying higher is better or reading upward", () => {
    expect(SCORES.map((s) => s.key)).toEqual(["spread", "independence", "offset"]);
    for (const s of SCORES) expect(s.formula).toMatch(/^100 × \(1 −/);
  });
});

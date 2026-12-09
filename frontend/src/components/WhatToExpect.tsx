import type { ReactNode } from "react";

/**
 * A tour of the report, one card per section. The drawings are illustrative placeholders:
 * when the sample report from the current Streamlit app arrives, set `image` on each section
 * to its screenshot (import it from src/assets/sample-report/) and the drawing is replaced.
 */
interface Section { key: string; title: string; body: string; image?: string; art: ReactNode }

const Bars = ({ v }: { v: number[] }) => (
  <svg viewBox="0 0 120 60" aria-hidden="true">
    {v.map((h, i) => <rect key={i} x={6 + i * 19} y={56 - h} width="13" height={h} rx="2" className={i === 0 ? "a" : "b"} />)}
  </svg>
);

const SECTIONS: Section[] = [
  {
    key: "scores", title: "Diversification scores",
    body: "Three scores out of 100: how concentrated your money is, how much your holdings offset each other's swings, and how closely they move together.",
    art: <div className="art-scores">{[["Spread", 72], ["Offset", 58], ["Overlap", 64]].map(([l, v]) => <div key={l}><b>{v}</b><span>{l}</span><i style={{ width: `${v}%` }} /></div>)}</div>,
  },
  {
    key: "sectors", title: "Sector and category mix",
    body: "Stocks by NSE industry and funds by category, with their weights, so you can see where your money really sits.",
    art: <Bars v={[48, 34, 26, 18, 12, 8]} />,
  },
  {
    key: "range", title: "Range of returns",
    body: "Thousands of simulated paths from real history give a likely range: the bad case (worst 10%), the middle, and the good case (best 10%), for 1 month to 5 years.",
    art: <svg viewBox="0 0 120 60" aria-hidden="true"><path d="M4 44 L116 6 L116 40 Z" className="band" /><path d="M4 44 L116 22" className="mid" /><text x="116" y="5" textAnchor="end">best 10%</text><text x="116" y="52" textAnchor="end">worst 10%</text></svg>,
  },
  {
    key: "sharpe", title: "Return for the risk taken",
    body: "A projected Sharpe ratio: how much return the middle outcome offers above a risk-free rate, for each unit of risk.",
    art: <div className="art-big"><b>0.84</b><span>projected Sharpe</span></div>,
  },
  {
    key: "compare", title: "Current vs model, side by side",
    body: "Put any two portfolios next to each other: scores, sector mix and the range of returns, line by line.",
    art: <div className="art-vs"><div><span>Current</span><b>68</b></div><div className="m"><span>Model</span><b>81</b></div></div>,
  },
  {
    key: "verdict", title: "More, less or equally risky",
    body: "A plain-language verdict built from fixed rules on volatility, the worst 10% outcome, drawdown and diversification. Analysis only, not advice.",
    art: <div className="art-verdict">The model is <b>less risky</b> than your current portfolio on 3 of 4 measures.</div>,
  },
  {
    key: "pdf", title: "Download and save",
    body: "Save each portfolio under your own name and label, and download the full report as a PDF.",
    art: <div className="art-pdf"><span>PDF</span><i /><i /><i className="s" /></div>,
  },
];

export function WhatToExpect() {
  return (
    <section aria-labelledby="expect-title" className="band expect" id="expect">
      <div className="inner">
        <h2 id="expect-title">What to expect in your report</h2>
        <p className="hint">Illustrative figures. A real sample report replaces these drawings soon.</p>
        <ol className="tour">
          {SECTIONS.map((s) => (
            <li key={s.key} className="tcard">
              <div className="art">{s.image ? <img src={s.image} alt={`Sample report: ${s.title}`} /> : s.art}</div>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}

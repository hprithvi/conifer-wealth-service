import type { ReactNode } from "react";

import { OutcomePaths } from "./OutcomePaths";
import { SCORES } from "./scores";

/**
 * A tour of the report, built on the sample report from the current Streamlit app: four HDFC
 * funds at 25% each. Figures marked "estimated" or "illustrative" are not in that report.
 */
interface Section { key: string; title: string; body: string; art: ReactNode }

const SAMPLE_SCORES = { spread: 75, independence: 57, offset: 21 };
const MIX = [["Gold", 25], ["Large cap", 25], ["Mid cap", 25], ["Small cap", 25]] as const;

const SECTIONS: Section[] = [
  {
    key: "scores", title: "Three diversification scores",
    body: "Each runs from 0 to 100, and higher is always better. See how to read them below.",
    art: (
      <div className="art-scores">
        {SCORES.map((s) => (
          <div key={s.key}><b>{SAMPLE_SCORES[s.key]}</b><span>{s.name}{s.key === "offset" ? " (estimated)" : ""}</span><i style={{ width: `${SAMPLE_SCORES[s.key]}%` }} /></div>
        ))}
      </div>
    ),
  },
  {
    key: "mix", title: "Category and sector mix",
    body: "Funds by category and stocks by NSE industry, with their weights. This sample is evenly split across four categories.",
    art: <div className="art-mix">{MIX.map(([l, v]) => <div key={l}><span>{l}</span><i style={{ width: `${v * 3}%` }} /><b>{v}%</b></div>)}</div>,
  },
  {
    key: "range", title: "Range of returns",
    body: "Each faint line is one possible path, re-sampled from real history. In 3 months the sample's worst 10% of paths end at −4.7% or lower, and the middle outcome is +3.8%.",
    art: <OutcomePaths compact shown={45} />,
  },
  {
    key: "risk", title: "Risk in plain numbers",
    body: "How much the portfolio swings in a year, its worst fall from a peak, and how much return it earned for each unit of risk.",
    art: (
      <div className="art-stats">
        <div><b>13.4%</b><span>yearly swing</span></div>
        <div><b>−22.9%</b><span>worst fall</span></div>
        <div><b>1.16</b><span>Sharpe ratio</span></div>
      </div>
    ),
  },
  {
    key: "compare", title: "Current vs model, side by side",
    body: "Put any two portfolios next to each other: scores, mix and range of returns, line by line. Illustrative figures.",
    art: <div className="art-vs"><div><span>Current</span><b>57</b><span>Independence</span></div><div className="m"><span>Model</span><b>71</b><span>Independence</span></div></div>,
  },
  {
    key: "verdict", title: "More, less or equally risky",
    body: "A plain-language verdict from fixed rules on swing, worst 10% outcome, worst fall and diversification. Analysis only, not advice.",
    art: <div className="art-verdict">The model is <b>less risky</b> than your current portfolio on 3 of 4 measures. <span className="hint">(illustrative)</span></div>,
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
        <p className="hint">Sample portfolio from our current app: HDFC Gold ETF Fund of Fund, Large Cap, Mid Cap and Small Cap funds, 25% each.</p>
        <ol className="tour">
          {SECTIONS.map((s) => (
            <li key={s.key} className="tcard">
              <div className="art">{s.art}</div>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
            </li>
          ))}
        </ol>
        <h3 className="scores-h" id="scores">How to read the scores</h3>
        <dl className="score-defs">
          {SCORES.map((s) => (
            <div key={s.key}>
              <dt>{s.name} <b>{SAMPLE_SCORES[s.key]}</b></dt>
              <dd>
                <p><strong>{s.question}</strong></p>
                <p>{s.reading}</p>
                <p className="hint">Think of it as: {s.analogy.charAt(0).toLowerCase() + s.analogy.slice(1)}</p>
                <p className="formula">{s.formula}</p>
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}

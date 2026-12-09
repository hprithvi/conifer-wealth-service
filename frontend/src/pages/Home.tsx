import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";

import { CasGuide } from "../components/CasGuide";
import { HowItWorks } from "../components/HowItWorks";
import { OutcomePaths } from "../components/OutcomePaths";
import { WhatToExpect } from "../components/WhatToExpect";

export function Home() {
  const { hash } = useLocation();
  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView?.();
  }, [hash]);

  return (
    <>
      <section className="band hero">
        <div className="inner hero-grid">
          <div>
            <p className="brand">Conifer</p>
            <h1>How diversified is your portfolio, really?</h1>
            <p className="lede">Upload your CAS and see your diversification scores, sector mix and a realistic range of returns. Then build a model portfolio and compare the two.</p>
            <div className="row">
              <Link className="button big" to="/login">Log in to get started</Link>
              <a href="#how" className="ghost">How it works</a>
            </div>
            <p className="hint">Analysis only, not investment advice. Your statement is read in memory and never stored.</p>
          </div>
          <figure className="hero-art" aria-hidden="true">
            <OutcomePaths />
            <figcaption className="hint">Each line is one possible 3-month path for a sample portfolio.</figcaption>
          </figure>
        </div>
      </section>
      <HowItWorks />
      <CasGuide />
      <WhatToExpect />
      <section className="band closing">
        <div className="inner">
          <h2>See your own numbers in two minutes</h2>
          <Link className="button big" to="/login">Log in with your email</Link>
        </div>
      </section>
    </>
  );
}

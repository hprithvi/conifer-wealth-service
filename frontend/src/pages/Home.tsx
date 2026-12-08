import { Link } from "react-router-dom";

import { CasGuide } from "../components/CasGuide";
import { HowItWorks } from "../components/HowItWorks";

export function Home() {
  return (
    <main>
      <section className="hero">
        <h1>How diversified is your portfolio, really?</h1>
        <p>Upload your CAS and see your diversification scores, sector mix and a realistic range of returns, then compare it with a model portfolio.</p>
        <Link className="button" to="/login">Log in to get started</Link>
        <p className="hint">Analysis only, not investment advice. Your statement is never stored.</p>
      </section>
      <HowItWorks />
      <CasGuide />
      <section aria-labelledby="sample-title" className="card">
        <h2 id="sample-title">A tour of the report</h2>
        <p>A short walkthrough of a sample report, section by section, is coming here.</p>
      </section>
    </main>
  );
}

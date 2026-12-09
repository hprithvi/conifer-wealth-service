import { useEffect, useState } from "react";

/**
 * "How it works" as a short animated walkthrough: a phone that plays each screen in turn.
 * Tap a step to jump to it. Stops auto-playing for people who prefer reduced motion.
 */
const STEPS = [
  { n: 1, title: "Download your CAS", body: "Request it from CAMS or KFintech, or use the monthly NSDL or CDSL email." },
  { n: 2, title: "Upload it here", body: "We read it in memory and keep only your holdings. PAN and contact details are discarded." },
  { n: 3, title: "Confirm your holdings", body: "Check every fund and stock we found, and fix anything we couldn't match." },
  { n: 4, title: "See your report", body: "Diversification scores, sector mix and a range of possible returns." },
  { n: 5, title: "Build a model portfolio", body: "Start from your current one, adjust it, and compare the two side by side." },
];

function Screen({ step }: { step: number }) {
  switch (step) {
    case 0:
      return (
        <div className="scr">
          <p className="scr-h">Inbox</p>
          <div className="mail"><b>Consolidated Account Statement</b><span>Your CAS for Nov 2026 is attached</span></div>
          <div className="pdf"><span>PDF</span>CAS_Nov2026.pdf</div>
          <p className="scr-note">Password-protected</p>
        </div>
      );
    case 1:
      return (
        <div className="scr">
          <p className="scr-h">Upload your CAS</p>
          <div className="pdf on"><span>PDF</span>CAS_Nov2026.pdf</div>
          <div className="field">••••••••••</div>
          <div className="bar"><i /></div>
          <p className="scr-note">Reading your statement…</p>
        </div>
      );
    case 2:
      return (
        <div className="scr">
          <p className="scr-h">Check your holdings</p>
          {["Flexi cap fund", "Nifty 50 index fund", "Small cap fund", "Corporate bond fund", "HDFC Bank"].map((n, i) => (
            <div className="line" key={n}><i className="tick" />{n}<em>{[34, 25, 15, 13, 8][i]}%</em></div>
          ))}
          <div className="cta">Looks right</div>
        </div>
      );
    case 3:
      return (
        <div className="scr">
          <p className="scr-h">Your report</p>
          <div className="dial"><svg viewBox="0 0 100 56" aria-hidden="true"><path d="M8 52a42 42 0 0 1 84 0" className="trk" /><path d="M8 52a42 42 0 0 1 70-31" className="val" /></svg><b>68</b><span>Diversification</span></div>
          <svg viewBox="0 0 120 50" className="fan" aria-hidden="true"><path d="M0 40 L120 6 L120 30 Z" className="band" /><path d="M0 40 L120 18" className="mid" /></svg>
          <p className="scr-note">Range of outcomes, 3 years</p>
        </div>
      );
    default:
      return (
        <div className="scr">
          <p className="scr-h">Current vs model</p>
          <div className="vs"><div><span>Current</span><b>68</b></div><div className="m"><span>Model</span><b>81</b></div></div>
          <div className="pair"><span>Volatility</span><i style={{ width: "70%" }} /><i className="m" style={{ width: "55%" }} /></div>
          <div className="pair"><span>Worst 10%</span><i style={{ width: "62%" }} /><i className="m" style={{ width: "48%" }} /></div>
          <p className="scr-note">The model is less risky</p>
        </div>
      );
  }
}

export function HowItWorks() {
  const [active, setActive] = useState(0);
  const [playing, setPlaying] = useState(
    () => !(typeof window !== "undefined" && window.matchMedia?.("(prefers-reduced-motion: reduce)").matches),
  );
  useEffect(() => {
    if (!playing) return;
    const t = setTimeout(() => setActive((a) => (a + 1) % STEPS.length), 3200);
    return () => clearTimeout(t);
  }, [active, playing]);

  return (
    <section aria-labelledby="how-title" className="band how" id="how">
      <div className="inner how-grid">
        <div>
          <h2 id="how-title">How it works</h2>
          <ol className="steps">
            {STEPS.map((s, i) => (
              <li key={s.n} className={`step${i === active ? " active" : ""}`}>
                <button className="step-btn" aria-current={i === active ? "step" : undefined}
                  onClick={() => { setActive(i); setPlaying(false); }}>
                  <span className="step-n" aria-hidden="true">{s.n}</span>
                  <span><strong>{s.title}</strong><span className="block">{s.body}</span></span>
                </button>
              </li>
            ))}
          </ol>
          <button className="link" onClick={() => setPlaying((p) => !p)}>{playing ? "Pause walkthrough" : "Play walkthrough"}</button>
        </div>
        <div className="phone" aria-hidden="true">
          <div className="notch" />
          <div key={active} className="phone-screen"><Screen step={active} /></div>
          <div className="dots">{STEPS.map((s, i) => <i key={s.n} className={i === active ? "on" : ""} />)}</div>
        </div>
      </div>
    </section>
  );
}

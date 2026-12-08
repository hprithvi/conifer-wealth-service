const STEPS = [
  { n: 1, title: "Download your CAS", body: "Get your Consolidated Account Statement from CAMS, KFintech, CDSL or NSDL." },
  { n: 2, title: "Upload it here", body: "We read it in memory and keep only your holdings. Your PAN and contact details are discarded." },
  { n: 3, title: "Confirm your holdings", body: "Check every fund and stock we found, and fix anything we couldn't match." },
  { n: 4, title: "See your report", body: "Diversification scores, sector mix and a range of possible returns against NIFTY 50 and BSE 500." },
  { n: 5, title: "Build a model portfolio", body: "Start from your current one, adjust it, and compare the two side by side." },
];

export function HowItWorks() {
  return (
    <section aria-labelledby="how-title" className="how">
      <h2 id="how-title">How it works</h2>
      <ol className="steps">
        {STEPS.map((s) => (
          <li key={s.n} className="step">
            <span className="step-n" aria-hidden="true">{s.n}</span>
            <h3>{s.title}</h3>
            <p>{s.body}</p>
          </li>
        ))}
      </ol>
    </section>
  );
}

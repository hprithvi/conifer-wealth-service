import { useState } from "react";

/** Step-by-step guide per issuer. Screen recordings replace the text steps once recorded. */
const GUIDES: Record<string, { label: string; password: string; steps: string[] }> = {
  cdsl: {
    label: "CDSL",
    password: "Your PAN in capital letters",
    steps: ["Open the CDSL CAS email or log in to CDSL's investor portal.", "Download the monthly CAS PDF.", "Upload it here with your PAN as the password."],
  },
  nsdl: {
    label: "NSDL",
    password: "Your 8-digit NSDL client ID",
    steps: ["Open the NSDL CAS email or log in to NSDL's investor portal.", "Download the CAS PDF.", "Upload it here with your client ID as the password."],
  },
  cams: {
    label: "CAMS / KFintech (mutual funds)",
    password: "The password you set when requesting it",
    steps: ["Request a detailed CAS on the CAMS or KFintech website, choosing a password.", "Open the email and download the PDF.", "Upload it here with the password you chose."],
  },
};

export function CasGuide() {
  const [tab, setTab] = useState<keyof typeof GUIDES>("cdsl");
  const g = GUIDES[tab];
  return (
    <section aria-labelledby="cas-title" className="card">
      <h2 id="cas-title">How to get your CAS</h2>
      <div role="tablist" aria-label="Statement issuer" className="tabs">
        {Object.entries(GUIDES).map(([key, v]) => (
          <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>{v.label}</button>
        ))}
      </div>
      <ol>{g.steps.map((s) => <li key={s}>{s}</li>)}</ol>
      <p className="hint"><strong>Password:</strong> {g.password}</p>
    </section>
  );
}

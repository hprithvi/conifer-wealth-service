import { useState } from "react";

/**
 * How to get a CAS, as swipeable step cards per route. Sources: AMFI's CAS page lists the CAMS
 * and KFintech request URLs; depository e-CAS opens with the PAN in capitals.
 */
interface Guide { label: string; best: string; password: string; link?: { href: string; text: string }; steps: { title: string; body: string; mock: string[] }[] }

const GUIDES: Record<string, Guide> = {
  rta: {
    label: "Mutual funds (CAMS / KFintech)",
    best: "Best if you hold mostly mutual funds. Arrives by email in a few minutes.",
    password: "The password you choose on the request form",
    link: { href: "https://www.camsonline.com/Investors/Statements/Consolidated-Account-Statement", text: "Open the CAMS request page" },
    steps: [
      { title: "Open the request page", body: "Use the CAMS link below, or KFintech's. Either covers funds serviced by both.", mock: ["CAS – CAMS + KFintech", "Request statement"] },
      { title: "Choose Detailed", body: "Statement type Detailed, period from the earliest date to today, with zero-balance folios.", mock: ["◉ Detailed", "○ Summary", "From 01-Jan-1990"] },
      { title: "Enter email, PAN and a password", body: "Use the email registered with your funds. Pick a password you'll remember: the email won't remind you.", mock: ["Email", "PAN", "Password ••••••"] },
      { title: "Open the email, save the PDF", body: "Save the attachment to your phone's Files, then upload it here with the same password.", mock: ["CAS.pdf · attachment", "Save to Files"] },
    ],
  },
  depository: {
    label: "Stocks and funds (NSDL / CDSL)",
    best: "Best if you hold stocks or ETFs in a demat account. Sent every month you have activity.",
    password: "Your PAN in capital letters",
    steps: [
      { title: "Find the monthly email", body: "Search your inbox for 'Consolidated Account Statement' from NSDL or CDSL.", mock: ["Search: CAS", "NSDL e-CAS · Nov 2026"] },
      { title: "Save the PDF", body: "Save the attachment to your phone's Files app.", mock: ["eCAS.pdf · attachment", "Save to Files"] },
      { title: "Upload it here", body: "Use your PAN in capitals as the password, for example ABCDE1234F.", mock: ["Password", "ABCDE1234F"] },
    ],
  },
};

export function CasGuide() {
  const [tab, setTab] = useState<keyof typeof GUIDES>("rta");
  const g = GUIDES[tab];
  return (
    <section aria-labelledby="cas-title" className="band cas" id="cas">
      <div className="inner">
        <h2 id="cas-title">How to get your CAS</h2>
        <p>Your Consolidated Account Statement lists every fund and stock under your PAN. Pick the route that fits you.</p>
        <div role="tablist" aria-label="Where to get it" className="tabs">
          {Object.entries(GUIDES).map(([key, v]) => (
            <button key={key} role="tab" aria-selected={tab === key} onClick={() => setTab(key)}>{v.label}</button>
          ))}
        </div>
        <p className="hint">{g.best}</p>
        <ol className="cards" aria-label={`${g.label} steps`}>
          {g.steps.map((s, i) => (
            <li key={s.title} className="gcard">
              <div className="mini" aria-hidden="true">{s.mock.map((m) => <span key={m}>{m}</span>)}</div>
              <p className="gstep">Step {i + 1} of {g.steps.length}</p>
              <h3>{s.title}</h3>
              <p>{s.body}</p>
            </li>
          ))}
        </ol>
        <p className="pw"><strong>Password:</strong> {g.password}</p>
        {g.link && <p><a href={g.link.href} target="_blank" rel="noreferrer">{g.link.text}</a> · or <a href="https://mfs.kfintech.com/investor/General/ConsolidatedAccountStatement" target="_blank" rel="noreferrer">KFintech's</a></p>}
      </div>
    </section>
  );
}

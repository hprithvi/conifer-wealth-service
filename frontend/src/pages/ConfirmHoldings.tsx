import { useMemo, useState } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";

import { track } from "../analytics";
import type { Holding, UnmatchedLine } from "../cas/types";
import { inr, pct, usePortfolios } from "../portfolio/PortfolioStore";

const KIND_LABEL = { mutual_fund: "Fund", stock: "Stock", etf: "ETF" } as const;

export function ConfirmHoldings() {
  const { draft, setDraft, save } = usePortfolios();
  const navigate = useNavigate();
  const [rows, setRows] = useState<Holding[]>(() => draft?.holdings ?? []);
  const [pending, setPending] = useState<UnmatchedLine[]>(() => draft?.unmatched ?? []);
  const [name, setName] = useState("My portfolio");
  const [saved, setSaved] = useState(false);

  const total = useMemo(() => rows.filter((r) => r.included).reduce((s, r) => s + r.value, 0), [rows]);
  // Clearing the draft re-renders this page before navigation lands; don't bounce to upload.
  if (saved) return <Navigate to="/app" replace />;
  if (!draft) return <Navigate to="/app/upload" replace />;

  const update = (id: string, patch: Partial<Holding>) =>
    setRows((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));

  function resolve(line: UnmatchedLine, pick: number | null) {
    setPending((p) => p.filter((l) => l.id !== line.id));
    if (pick === null) return;
    setRows((rs) => [...rs, { ...line.candidates[pick], id: line.id, value: line.value, included: true }]);
  }

  function confirm() {
    save({ name: name.trim() || "My portfolio", label: "Current", source: "cas", holdings: rows.filter((r) => r.included) });
    track("holdings_confirmed");
    setSaved(true);
    setDraft(null);
    navigate("/app");
  }

  const included = rows.filter((r) => r.included).length;
  return (
    <main className="narrow wide">
      <p><Link to="/app/upload">← Upload a different file</Link></p>
      <h1>Check your holdings</h1>
      <p>Statement as of {draft.statementDate}. Untick anything you don't want analysed, and fix values if they're out of date.</p>

      {pending.length > 0 && (
        <section className="notice" aria-labelledby="fix-title">
          <h2 id="fix-title">{pending.length} {pending.length === 1 ? "line needs" : "lines need"} your help</h2>
          {pending.map((l) => (
            <div key={l.id} className="fix">
              <p><strong>{l.raw}</strong> · {inr(l.value)}</p>
              {l.reason === "plan_or_option_missing" ? (
                <>
                  <p className="hint">The statement doesn't say which option you hold, and we never guess. Which is it?</p>
                  <div className="row">
                    {l.candidates.map((c, i) => (
                      <button key={c.variant} className="secondary" onClick={() => resolve(l, i)}>{c.variant}</button>
                    ))}
                    <button className="link" onClick={() => resolve(l, null)}>Leave it out</button>
                  </div>
                </>
              ) : (
                <>
                  <p className="hint">We couldn't match this to a listed fund or stock. It may have merged or closed.</p>
                  <button className="link" onClick={() => resolve(l, null)}>Leave it out</button>
                </>
              )}
            </div>
          ))}
        </section>
      )}

      <ul className="holdings" aria-label="Holdings">
        {rows.map((r) => (
          <li key={r.id} className={r.included ? "" : "off"}>
            <label className="check">
              <input type="checkbox" checked={r.included} onChange={(e) => update(r.id, { included: e.target.checked })}
                aria-label={`Include ${r.name}`} />
              <span>
                <strong>{r.name}</strong>
                <span className="hint block">{KIND_LABEL[r.kind]}{r.variant ? ` · ${r.variant}` : ""} · {r.group}</span>
              </span>
            </label>
            <div className="amt">
              <input aria-label={`Value of ${r.name}`} inputMode="numeric" value={String(r.value)}
                onChange={(e) => update(r.id, { value: Number(e.target.value.replace(/\D/g, "")) || 0 })} />
              <span className="hint">{r.included && total ? pct(r.value / total) : "—"}</span>
            </div>
          </li>
        ))}
      </ul>

      <div className="sticky-bar">
        <div>
          <strong>{inr(total)}</strong>
          <span className="hint block">{included} holdings{pending.length ? ` · ${pending.length} to sort out` : ""}</span>
        </div>
        <label className="visually-hidden" htmlFor="pf-name">Portfolio name</label>
        <input id="pf-name" value={name} onChange={(e) => setName(e.target.value)} maxLength={60} />
        <button onClick={confirm} disabled={included === 0 || pending.length > 0}>Looks right</button>
      </div>
    </main>
  );
}

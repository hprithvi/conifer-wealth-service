import { useState, type FormEvent } from "react";
import { Link, useNavigate } from "react-router-dom";

import { track } from "../analytics";
import { useCasService } from "../cas/CasServiceContext";
import { CAS_ERROR_TEXT, CasError, precheck, type CasErrorKind } from "../cas/types";
import { usePortfolios } from "../portfolio/PortfolioStore";

export function UploadCas() {
  const cas = useCasService();
  const { setDraft } = usePortfolios();
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [show, setShow] = useState(false);
  const [error, setError] = useState<CasErrorKind | "GENERIC" | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!file) return;
    const pre = precheck(file);
    if (pre) {
      setError(pre);
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const parsed = await cas.parse(file, password);
      track("cas_uploaded");
      setDraft(parsed);
      navigate("/app/confirm");
    } catch (err) {
      const kind = err instanceof CasError ? err.kind : "GENERIC";
      track("cas_upload_failed", { error_kind: kind });
      setError(kind);
    } finally {
      setBusy(false);
    }
  }

  const msg = error && error !== "GENERIC" ? CAS_ERROR_TEXT[error] : null;
  return (
    <main className="narrow">
      <p><Link to="/app">← Your portfolios</Link></p>
      <h1>Upload your CAS</h1>
      <p>We read the statement in memory, keep only your holdings, and discard your PAN, name, address and transactions.</p>
      <form onSubmit={submit} noValidate>
        <label htmlFor="cas-file" className="drop">
          <span className="drop-icon" aria-hidden="true">PDF</span>
          <span>{file ? file.name : "Choose your CAS PDF"}</span>
          <span className="hint">{file ? `${(file.size / 1024).toFixed(0)} KB · tap to change` : "From your email or Files app, up to 10 MB"}</span>
          <input id="cas-file" type="file" accept="application/pdf,.pdf" className="visually-hidden"
            onChange={(e) => { setFile(e.target.files?.[0] ?? null); setError(null); }} />
        </label>
        <label htmlFor="cas-password">PDF password</label>
        <div className="row nowrap">
          <input id="cas-password" type={show ? "text" : "password"} autoComplete="off" value={password}
            onChange={(e) => setPassword(e.target.value)} className="grow" />
          <button type="button" className="secondary" onClick={() => setShow((s) => !s)}>{show ? "Hide" : "Show"}</button>
        </div>
        <p className="hint">CAMS or KFintech: the password you chose. NSDL or CDSL monthly statement: your PAN in capitals.</p>
        <button type="submit" disabled={!file || busy}>{busy ? "Reading your statement…" : "Read my statement"}</button>
      </form>
      {error && (
        <div role="alert" className="notice error-box">
          <strong>{msg ? msg.title : "Something went wrong"}</strong>
          <p>{msg ? msg.help : "Please try again in a minute."}</p>
          <Link to="/app">Enter holdings by hand instead</Link>
        </div>
      )}
    </main>
  );
}

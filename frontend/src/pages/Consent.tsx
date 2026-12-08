import { useState, type FormEvent } from "react";
import { Navigate, useNavigate } from "react-router-dom";

import { enableAnalytics } from "../analytics";
import { useAuth } from "../auth/AuthProvider";
import { CONSENT_VERSION } from "../config";
import { getAnalyticsSender } from "../analyticsSender";

export function Consent() {
  const { client, user, hasConsented, refresh } = useAuth();
  const navigate = useNavigate();
  const [terms, setTerms] = useState(false);
  const [adult, setAdult] = useState(false);
  const [analytics, setAnalytics] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!user) return <Navigate to="/login" replace />;
  if (hasConsented) return <Navigate to="/app" replace />;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!terms || !adult) {
      setError("Please confirm both required items to continue.");
      return;
    }
    setBusy(true);
    const { error: err } = await client.updateMetadata({
      consent_version: CONSENT_VERSION,
      adult_confirmed: true,
      analytics_consent: analytics,
      consented_at: new Date().toISOString(),
    });
    setBusy(false);
    if (err) {
      setError(err);
      return;
    }
    if (analytics) enableAnalytics(getAnalyticsSender());
    await refresh();
    navigate("/app", { replace: true });
  }

  return (
    <main className="auth">
      <h1>Before you start</h1>
      <p>Conifer analyses your portfolio. It does not give investment advice.</p>
      <form onSubmit={submit} noValidate>
        <label className="check">
          <input type="checkbox" checked={terms} onChange={(e) => setTerms(e.target.checked)} />
          <span>I agree to the <a href="/terms">terms</a> and the <a href="/privacy">privacy notice</a>, and to Conifer processing my portfolio data to produce my reports. (Required)</span>
        </label>
        <label className="check">
          <input type="checkbox" checked={adult} onChange={(e) => setAdult(e.target.checked)} />
          <span>I am 18 or older. (Required)</span>
        </label>
        <label className="check">
          <input type="checkbox" checked={analytics} onChange={(e) => setAnalytics(e.target.checked)} />
          <span>Help improve Conifer by sharing how I use the site: pages and buttons only, never my portfolio. (Optional)</span>
        </label>
        <button type="submit" disabled={busy}>{busy ? "Saving…" : "Continue"}</button>
      </form>
      {error && <p role="alert" className="error">{error}</p>}
      <p className="hint">You can withdraw consent or delete your account and data at any time in Settings.</p>
    </main>
  );
}

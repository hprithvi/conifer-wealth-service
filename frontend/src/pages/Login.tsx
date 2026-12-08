import { useState, type FormEvent } from "react";
import { Navigate } from "react-router-dom";

import { track } from "../analytics";
import { useAuth } from "../auth/AuthProvider";
import { useCooldown } from "../auth/useCooldown";
import { OTP_LENGTH, OTP_RESEND_COOLDOWN_SECONDS } from "../config";

const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export function Login() {
  const { client, user, refresh } = useAuth();
  const [step, setStep] = useState<"email" | "code">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const cooldown = useCooldown(OTP_RESEND_COOLDOWN_SECONDS);

  if (user) return <Navigate to="/app" replace />;

  async function send(e?: FormEvent) {
    e?.preventDefault();
    const trimmed = email.trim().toLowerCase();
    if (!EMAIL_RE.test(trimmed)) {
      setError("Enter a valid email address.");
      return;
    }
    setBusy(true);
    setError(null);
    const { error: err } = await client.sendCode(trimmed);
    setBusy(false);
    if (err) {
      setError(err);
      return;
    }
    setEmail(trimmed);
    setStep("code");
    cooldown.start();
  }

  async function verify(e: FormEvent) {
    e.preventDefault();
    if (!new RegExp(`^\\d{${OTP_LENGTH}}$`).test(code)) {
      setError(`Enter the ${OTP_LENGTH}-digit code from your email.`);
      return;
    }
    setBusy(true);
    setError(null);
    const { error: err } = await client.verifyCode(email, code);
    setBusy(false);
    if (err) {
      setError(err);
      return;
    }
    track("login");
    await refresh();
  }

  return (
    <main className="auth">
      <h1>Log in to Conifer</h1>
      {step === "email" ? (
        <form onSubmit={send} noValidate>
          <label htmlFor="email">Email address</label>
          <input id="email" type="email" autoComplete="email" inputMode="email" value={email}
            onChange={(e) => setEmail(e.target.value)} required />
          <p className="hint">We'll email you a {OTP_LENGTH}-digit code. No password needed.</p>
          <button type="submit" disabled={busy}>{busy ? "Sending…" : "Send code"}</button>
        </form>
      ) : (
        <form onSubmit={verify} noValidate>
          <p>We sent a code to <strong>{email}</strong>. It expires in 10 minutes.</p>
          <label htmlFor="code">Code</label>
          <input id="code" inputMode="numeric" autoComplete="one-time-code" maxLength={OTP_LENGTH}
            value={code} onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))} required />
          <button type="submit" disabled={busy}>{busy ? "Checking…" : "Log in"}</button>
          <div className="row">
            <button type="button" className="link" disabled={!cooldown.ready || busy} onClick={() => send()}>
              {cooldown.ready ? "Resend code" : `Resend in ${cooldown.remaining}s`}
            </button>
            <button type="button" className="link" onClick={() => { setStep("email"); setCode(""); setError(null); }}>
              Use a different email
            </button>
          </div>
        </form>
      )}
      {error && <p role="alert" className="error">{error}</p>}
    </main>
  );
}

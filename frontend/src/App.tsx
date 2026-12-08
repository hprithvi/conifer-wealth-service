import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "./auth/AuthProvider";
import { FeedbackButton } from "./components/FeedbackButton";
import { IdleWarning } from "./components/IdleWarning";
import { Consent } from "./pages/Consent";
import { Dashboard } from "./pages/Dashboard";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";

/** Logged-in and consented users only; everyone else is sent to the right step. */
function Protected({ children }: { children: ReactNode }) {
  const { user, loading, hasConsented } = useAuth();
  if (loading) return <p className="hint">Loading…</p>;
  if (!user) return <Navigate to="/login" replace />;
  if (!hasConsented) return <Navigate to="/consent" replace />;
  return <>{children}</>;
}

export function App() {
  return (
    <>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/login" element={<Login />} />
        <Route path="/consent" element={<Consent />} />
        <Route path="/app" element={<Protected><Dashboard /></Protected>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      <IdleWarning />
      <footer><FeedbackButton /></footer>
    </>
  );
}

import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import { useAuth } from "./auth/AuthProvider";
import { CasServiceProvider, unavailableCasService } from "./cas/CasServiceContext";
import type { CasService } from "./cas/types";
import { FeedbackButton } from "./components/FeedbackButton";
import { IdleWarning } from "./components/IdleWarning";
import { ConfirmHoldings } from "./pages/ConfirmHoldings";
import { Consent } from "./pages/Consent";
import { Dashboard } from "./pages/Dashboard";
import { Home } from "./pages/Home";
import { Login } from "./pages/Login";
import { UploadCas } from "./pages/UploadCas";
import { PortfolioProvider } from "./portfolio/PortfolioStore";

/** Logged-in and consented users only; everyone else is sent to the right step. */
function Protected({ children }: { children: ReactNode }) {
  const { user, loading, hasConsented } = useAuth();
  if (loading) return <p className="hint">Loading…</p>;
  if (!user) return <Navigate to="/login" replace />;
  if (!hasConsented) return <Navigate to="/consent" replace />;
  return <>{children}</>;
}

export function App({ cas = unavailableCasService, demo = false }: { cas?: CasService; demo?: boolean }) {
  return (
    <CasServiceProvider service={cas}>
      <PortfolioProvider>
        {demo && (
          <p className="demo-banner" role="note">
            Demo: use any email and the code <strong>123456</strong>. Nothing is sent or stored.
          </p>
        )}
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/login" element={<Login />} />
          <Route path="/consent" element={<Consent />} />
          <Route path="/app" element={<Protected><Dashboard /></Protected>} />
          <Route path="/app/upload" element={<Protected><UploadCas /></Protected>} />
          <Route path="/app/confirm" element={<Protected><ConfirmHoldings /></Protected>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        <IdleWarning />
        <footer><FeedbackButton /></footer>
      </PortfolioProvider>
    </CasServiceProvider>
  );
}

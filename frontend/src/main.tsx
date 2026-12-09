import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, MemoryRouter } from "react-router-dom";

import { App } from "./App";
import { AuthProvider } from "./auth/AuthProvider";
import type { AuthClient } from "./auth/authClient";
import { createSupabaseAuthClient } from "./auth/authClient";
import { unavailableCasService } from "./cas/CasServiceContext";
import { createHttpCasService } from "./cas/httpCasService";
import type { CasService } from "./cas/types";
import "./styles.css";

// MODE is replaced at build time, so a production bundle drops the demo branch and never
// includes the demo modules. CI fails if demo code shows up in the production bundle.
const DEMO = import.meta.env.MODE === "demo";

async function boot() {
  let client: AuthClient;
  let cas: CasService = unavailableCasService;
  if (DEMO) {
    const { createDemoAuthClient } = await import("./demo/demoAuth");
    const { createDemoCasService } = await import("./demo/demoCas");
    client = createDemoAuthClient();
    cas = createDemoCasService();
  } else {
    client = createSupabaseAuthClient(import.meta.env.VITE_SUPABASE_URL, import.meta.env.VITE_SUPABASE_ANON_KEY);
    const api = import.meta.env.VITE_API_BASE_URL;
    if (api) cas = createHttpCasService(api, () => client.getAccessToken());
  }
  // The demo is hosted where only the page itself is served, so it keeps routes in memory.
  const Router = DEMO ? MemoryRouter : BrowserRouter;
  createRoot(document.getElementById("root")!).render(
    <StrictMode>
      <Router>
        <AuthProvider client={client}>
          <App cas={cas} demo={DEMO} />
        </AuthProvider>
      </Router>
    </StrictMode>,
  );
}

void boot();

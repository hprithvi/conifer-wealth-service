import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { AuthProvider } from "./auth/AuthProvider";
import { createSupabaseAuthClient } from "./auth/authClient";
import "./styles.css";

const client = createSupabaseAuthClient(import.meta.env.VITE_SUPABASE_URL, import.meta.env.VITE_SUPABASE_ANON_KEY);

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <AuthProvider client={client}>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </StrictMode>,
);

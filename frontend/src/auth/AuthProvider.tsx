import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

import { disableAnalytics, enableAnalytics, track } from "../analytics";
import { getAnalyticsSender } from "../analyticsSender";
import { CONSENT_VERSION, IDLE_TIMEOUT_MS, IDLE_WARNING_MS } from "../config";
import type { AppUser, AuthClient } from "./authClient";
import { useIdleTimeout } from "./useIdleTimeout";

interface AuthState {
  client: AuthClient;
  user: AppUser | null;
  loading: boolean;
  hasConsented: boolean;
  idleWarning: boolean;
  stayActive: () => void;
  signOut: (reason?: "user" | "timeout") => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthState | null>(null);

export function hasCurrentConsent(user: AppUser | null): boolean {
  return Boolean(user && user.metadata["consent_version"] === CONSENT_VERSION && user.metadata["adult_confirmed"] === true);
}

export function AuthProvider({ client, children }: { client: AuthClient; children: ReactNode }) {
  const [user, setUser] = useState<AppUser | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = useCallback(async () => setUser(await client.getUser()), [client]);

  useEffect(() => {
    let active = true;
    client.getUser().then((u) => {
      if (active) {
        setUser(u);
        setLoading(false);
      }
    });
    const unsubscribe = client.onChange((u) => setUser(u));
    return () => {
      active = false;
      unsubscribe();
    };
  }, [client]);

  // Analytics runs only for users who opted in, and stops when they sign out.
  useEffect(() => {
    if (user?.metadata["analytics_consent"] === true) enableAnalytics(getAnalyticsSender());
    else disableAnalytics();
  }, [user]);

  const signOut = useCallback(
    async (reason: "user" | "timeout" = "user") => {
      track(reason === "timeout" ? "session_timeout" : "logout");
      disableAnalytics();
      await client.signOut();
      setUser(null);
    },
    [client],
  );

  const { warning, stayActive } = useIdleTimeout({
    enabled: user !== null,
    timeoutMs: IDLE_TIMEOUT_MS,
    warningMs: IDLE_WARNING_MS,
    onTimeout: () => void signOut("timeout"),
  });

  const value = useMemo<AuthState>(
    () => ({ client, user, loading, hasConsented: hasCurrentConsent(user), idleWarning: warning, stayActive, signOut, refresh }),
    [client, user, loading, warning, stayActive, signOut, refresh],
  );
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}

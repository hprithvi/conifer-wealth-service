import { vi } from "vitest";

import type { AppUser, AuthClient } from "../auth/authClient";
import { CONSENT_VERSION } from "../config";

export const CONSENTED = { consent_version: CONSENT_VERSION, adult_confirmed: true, analytics_consent: false };

/** An in-memory AuthClient. Code "123456" is the only valid code. */
export function fakeAuth(initial: AppUser | null = null) {
  let user = initial;
  const listeners = new Set<(u: AppUser | null) => void>();
  const emit = () => listeners.forEach((l) => l(user));
  const client: AuthClient = {
    sendCode: vi.fn(async () => ({ error: null })),
    verifyCode: vi.fn(async (email: string, code: string) => {
      if (code !== "123456") return { error: "That code isn't right. Check it and try again." };
      user = { id: "u1", email, metadata: {} };
      emit();
      return { error: null };
    }),
    getUser: vi.fn(async () => user),
    getAccessToken: vi.fn(async () => (user ? "test-token" : null)),
    updateMetadata: vi.fn(async (data: Record<string, unknown>) => {
      if (user) user = { ...user, metadata: { ...user.metadata, ...data } };
      emit();
      return { error: null };
    }),
    signOut: vi.fn(async () => {
      user = null;
      emit();
    }),
    onChange: (cb) => {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
  };
  return client;
}

export const consentedUser: AppUser = { id: "u1", email: "a@example.com", metadata: CONSENTED };
export const newUser: AppUser = { id: "u2", email: "b@example.com", metadata: {} };

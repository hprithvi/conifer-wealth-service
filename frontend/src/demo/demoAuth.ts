/**
 * In-memory login for the demo build only (vite --mode demo). It is imported dynamically
 * from main.tsx behind import.meta.env.MODE === "demo", so production bundles never contain
 * it, and vite.config.ts refuses to build a production bundle with demo mode switched on.
 */
import type { AppUser, AuthClient } from "../auth/authClient";

export const DEMO_CODE = "123456";

export function createDemoAuthClient(): AuthClient {
  let user: AppUser | null = null;
  const listeners = new Set<(u: AppUser | null) => void>();
  const emit = () => listeners.forEach((l) => l(user));
  const wait = (ms: number) => new Promise((r) => setTimeout(r, ms));
  return {
    async sendCode() {
      await wait(400);
      return { error: null };
    },
    async verifyCode(email, code) {
      await wait(300);
      if (code !== DEMO_CODE) return { error: "That code isn't right. Check it and try again." };
      user = { id: "demo-user", email, metadata: {} };
      emit();
      return { error: null };
    },
    async getUser() {
      return user;
    },
    async getAccessToken() {
      return user ? "demo-token" : null;
    },
    async updateMetadata(data) {
      if (user) user = { ...user, metadata: { ...user.metadata, ...data } };
      emit();
      return { error: null };
    },
    async signOut() {
      user = null;
      emit();
    },
    onChange(cb) {
      listeners.add(cb);
      return () => listeners.delete(cb);
    },
  };
}

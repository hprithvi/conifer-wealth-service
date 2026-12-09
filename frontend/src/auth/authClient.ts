/**
 * The small slice of Supabase Auth the app uses. Pages depend on this interface, not on
 * Supabase directly, so tests can pass a fake and the provider can be swapped later.
 */
import { createClient } from "@supabase/supabase-js";

export interface AppUser {
  id: string;
  email: string;
  metadata: Record<string, unknown>;
}

export interface AuthResult {
  error: string | null;
}

export interface AuthClient {
  sendCode(email: string): Promise<AuthResult>;
  verifyCode(email: string, code: string): Promise<AuthResult>;
  getUser(): Promise<AppUser | null>;
  /** Bearer token for the Conifer API, or null when logged out. */
  getAccessToken(): Promise<string | null>;
  updateMetadata(data: Record<string, unknown>): Promise<AuthResult>;
  signOut(): Promise<void>;
  onChange(callback: (user: AppUser | null) => void): () => void;
}

function toAppUser(u: { id: string; email?: string; user_metadata?: Record<string, unknown> } | null) {
  return u ? { id: u.id, email: u.email ?? "", metadata: u.user_metadata ?? {} } : null;
}

export function createSupabaseAuthClient(url: string, anonKey: string): AuthClient {
  if (!url || !anonKey) {
    throw new Error("VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY must be set");
  }
  const supabase = createClient(url, anonKey);
  return {
    async sendCode(email) {
      // shouldCreateUser: first login creates the account. The email template must send
      // {{ .Token }} (a code), not a magic link: see docs/auth-setup.md.
      const { error } = await supabase.auth.signInWithOtp({ email, options: { shouldCreateUser: true } });
      return { error: error ? friendlyError(error.message) : null };
    },
    async verifyCode(email, code) {
      const { error } = await supabase.auth.verifyOtp({ email, token: code, type: "email" });
      return { error: error ? friendlyError(error.message) : null };
    },
    async getUser() {
      const { data } = await supabase.auth.getUser();
      return toAppUser(data.user);
    },
    async getAccessToken() {
      const { data } = await supabase.auth.getSession();
      return data.session?.access_token ?? null;
    },
    async updateMetadata(data) {
      const { error } = await supabase.auth.updateUser({ data });
      return { error: error ? friendlyError(error.message) : null };
    },
    async signOut() {
      await supabase.auth.signOut();
    },
    onChange(callback) {
      const { data } = supabase.auth.onAuthStateChange((_event, session) => {
        callback(toAppUser(session?.user ?? null));
      });
      return () => data.subscription.unsubscribe();
    },
  };
}

/** Never show raw provider errors; they can leak details and confuse users. */
export function friendlyError(message: string): string {
  const m = message.toLowerCase();
  if (m.includes("expired")) return "That code has expired. Request a new one.";
  if (m.includes("invalid") || m.includes("token")) return "That code isn't right. Check it and try again.";
  if (m.includes("rate") || m.includes("too many")) return "Too many attempts. Wait a minute and try again.";
  return "Something went wrong. Please try again.";
}

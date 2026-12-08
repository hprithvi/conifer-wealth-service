import type { buildEvent } from "./analytics";

/**
 * Where validated analytics events go. Events are posted to our own backend, which re-checks the
 * allow-list before forwarding to PostHog; the browser never talks to the analytics vendor
 * directly. Until that endpoint exists this is a no-op.
 */
export function getAnalyticsSender(): (payload: ReturnType<typeof buildEvent>) => void {
  return () => {};
}

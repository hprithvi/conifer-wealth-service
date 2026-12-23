/**
 * Behaviour-only analytics. Mirrors backend/conifer/analytics.py: only listed events and
 * properties can be sent, and nothing about a portfolio or a person's identity.
 */
export const ALLOWED_EVENTS = [
  "login", "logout", "session_timeout", "page_view", "element_click", "cas_uploaded",
  "cas_upload_failed", "holdings_confirmed", "manual_portfolio_created", "model_portfolio_run",
  "comparison_viewed", "report_downloaded", "portfolio_saved", "feedback_opened", "sample_report_viewed",
  "access_request_clicked", "access_request_sent",
] as const;
export type AnalyticsEvent = (typeof ALLOWED_EVENTS)[number];

export const ALLOWED_PROPERTIES = [
  "page", "element", "device_type", "duration_seconds", "error_kind", "horizon_months",
  "audience", "campaign", "variant",
] as const;
type Prop = (typeof ALLOWED_PROPERTIES)[number];
export type Props = Partial<Record<Prop, string | number | boolean>>;

export const FORBIDDEN_HINTS = ["isin", "fund", "scheme", "amount", "value", "weight", "units",
  "pan", "email", "phone", "return", "score", "holding", "name"];

export function deviceType(width = window.innerWidth): "mobile" | "tablet" | "desktop" {
  if (width < 640) return "mobile";
  if (width < 1024) return "tablet";
  return "desktop";
}

export function buildEvent(event: string, props: Record<string, unknown> = {}) {
  if (!(ALLOWED_EVENTS as readonly string[]).includes(event)) throw new Error(`event not allowed: ${event}`);
  for (const [k, v] of Object.entries(props)) {
    if (!(ALLOWED_PROPERTIES as readonly string[]).includes(k)) throw new Error(`property not allowed: ${k}`);
    if (!["string", "number", "boolean"].includes(typeof v)) throw new Error(`property ${k} must be a scalar`);
    if (typeof v === "string" && v.length > 64) throw new Error(`property ${k} is too long`);
  }
  return { event, properties: { device_type: deviceType(), ...props } };
}

type Sender = (payload: ReturnType<typeof buildEvent>) => void;
let sender: Sender | null = null;
let consented = false;

/** Called once the user has given analytics consent; until then nothing is sent. */
export function enableAnalytics(send: Sender) {
  sender = send;
  consented = true;
}

export function disableAnalytics() {
  sender = null;
  consented = false;
}

export function track(event: AnalyticsEvent, props: Props = {}) {
  const payload = buildEvent(event, props);
  if (consented && sender) sender(payload);
  return payload;
}

/** Session and login policy. Mirrors backend/conifer/config.py defaults. */
export const OTP_RESEND_COOLDOWN_SECONDS = 60;
export const OTP_LENGTH = 6;
export const IDLE_TIMEOUT_MS = 60 * 60 * 1000; // log out after 1 hour of inactivity
export const IDLE_WARNING_MS = 5 * 60 * 1000; // warn 5 minutes before
export const FEEDBACK_EMAIL = "contact@coniferwealth.in";
export const CONSENT_VERSION = "2026-12-v1";

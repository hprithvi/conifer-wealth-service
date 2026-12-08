import { useCallback, useEffect, useRef, useState } from "react";

const ACTIVITY_EVENTS = ["mousedown", "keydown", "scroll", "touchstart", "pointermove"] as const;

/**
 * Signs the user out after `timeoutMs` without activity, and flags a warning `warningMs` before.
 * Any activity, or stayActive(), resets the clock.
 */
export function useIdleTimeout(opts: {
  enabled: boolean;
  timeoutMs: number;
  warningMs: number;
  onTimeout: () => void;
}) {
  const { enabled, timeoutMs, warningMs, onTimeout } = opts;
  const [warning, setWarning] = useState(false);
  const warnTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const outTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const onTimeoutRef = useRef(onTimeout);
  onTimeoutRef.current = onTimeout;
  const warnShowing = useRef(false);
  warnShowing.current = warning;

  const clear = () => {
    clearTimeout(warnTimer.current);
    clearTimeout(outTimer.current);
  };

  const reset = useCallback(() => {
    clear();
    setWarning(false);
    warnTimer.current = setTimeout(() => setWarning(true), timeoutMs - warningMs);
    outTimer.current = setTimeout(() => {
      setWarning(false);
      onTimeoutRef.current();
    }, timeoutMs);
  }, [timeoutMs, warningMs]);

  useEffect(() => {
    if (!enabled) {
      clear();
      setWarning(false);
      return;
    }
    reset();
    const onActivity = () => {
      // While the warning shows, only the explicit "Stay signed in" button extends the session,
      // so a stray mouse movement can't silently keep a walked-away session alive.
      if (!warnShowing.current) reset();
    };
    ACTIVITY_EVENTS.forEach((e) => window.addEventListener(e, onActivity, { passive: true }));
    return () => {
      clear();
      ACTIVITY_EVENTS.forEach((e) => window.removeEventListener(e, onActivity));
    };
  }, [enabled, reset]);

  return { warning, stayActive: reset };
}

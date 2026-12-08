import { useCallback, useEffect, useState } from "react";

/** Counts down from `seconds` after start(); `remaining` is 0 when an action is allowed again. */
export function useCooldown(seconds: number) {
  const [remaining, setRemaining] = useState(0);

  useEffect(() => {
    if (remaining <= 0) return;
    const id = setTimeout(() => setRemaining((r) => r - 1), 1000);
    return () => clearTimeout(id);
  }, [remaining]);

  const start = useCallback(() => setRemaining(seconds), [seconds]);
  return { remaining, start, ready: remaining <= 0 };
}

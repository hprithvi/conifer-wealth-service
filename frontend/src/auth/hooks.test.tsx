import { act, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { createSupabaseAuthClient, friendlyError } from "./authClient";
import { useCooldown } from "./useCooldown";
import { useIdleTimeout } from "./useIdleTimeout";

beforeEach(() => vi.useFakeTimers());
afterEach(() => vi.useRealTimers());

describe("useCooldown", () => {
  it("counts down from the start value and becomes ready at zero", () => {
    const { result } = renderHook(() => useCooldown(60));
    expect(result.current.ready).toBe(true);
    act(() => result.current.start());
    expect(result.current.remaining).toBe(60);
    expect(result.current.ready).toBe(false);
    for (let i = 0; i < 59; i++) act(() => void vi.advanceTimersByTime(1000));
    expect(result.current.remaining).toBe(1);
    act(() => void vi.advanceTimersByTime(1000));
    expect(result.current.ready).toBe(true);
  });
});

describe("useIdleTimeout", () => {
  const MIN = 60_000;
  const setup = (onTimeout = vi.fn()) =>
    ({ onTimeout, ...renderHook(() => useIdleTimeout({ enabled: true, timeoutMs: 60 * MIN, warningMs: 5 * MIN, onTimeout })) });

  it("warns at 55 minutes and signs out at 60", () => {
    const { result, onTimeout } = setup();
    act(() => void vi.advanceTimersByTime(55 * MIN - 1));
    expect(result.current.warning).toBe(false);
    act(() => void vi.advanceTimersByTime(1));
    expect(result.current.warning).toBe(true);
    act(() => void vi.advanceTimersByTime(5 * MIN));
    expect(onTimeout).toHaveBeenCalledTimes(1);
  });

  it("activity before the warning resets the clock", () => {
    const { result, onTimeout } = setup();
    act(() => void vi.advanceTimersByTime(50 * MIN));
    act(() => void window.dispatchEvent(new Event("keydown")));
    act(() => void vi.advanceTimersByTime(50 * MIN));
    expect(result.current.warning).toBe(false);
    expect(onTimeout).not.toHaveBeenCalled();
  });

  it("activity during the warning does not extend the session", () => {
    const { onTimeout } = setup();
    act(() => void vi.advanceTimersByTime(56 * MIN));
    act(() => void window.dispatchEvent(new Event("mousedown")));
    act(() => void vi.advanceTimersByTime(4 * MIN));
    expect(onTimeout).toHaveBeenCalledTimes(1);
  });

  it("stayActive resets the clock from the warning", () => {
    const { result, onTimeout } = setup();
    act(() => void vi.advanceTimersByTime(56 * MIN));
    act(() => result.current.stayActive());
    expect(result.current.warning).toBe(false);
    act(() => void vi.advanceTimersByTime(54 * MIN));
    expect(onTimeout).not.toHaveBeenCalled();
  });

  it("does nothing when disabled", () => {
    const onTimeout = vi.fn();
    renderHook(() => useIdleTimeout({ enabled: false, timeoutMs: 1000, warningMs: 500, onTimeout }));
    act(() => void vi.advanceTimersByTime(5000));
    expect(onTimeout).not.toHaveBeenCalled();
  });
});

describe("auth client", () => {
  it("refuses to start without Supabase settings", () => {
    expect(() => createSupabaseAuthClient("", "")).toThrow(/must be set/);
  });

  it("maps provider errors to plain messages", () => {
    expect(friendlyError("Token has expired or is invalid")).toMatch(/expired/);
    expect(friendlyError("Invalid OTP")).toMatch(/isn't right/);
    expect(friendlyError("Email rate limit exceeded")).toMatch(/Too many/);
    expect(friendlyError("database connection refused at 10.0.0.1")).toBe("Something went wrong. Please try again.");
  });
});

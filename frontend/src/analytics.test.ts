import { afterEach, describe, expect, it, vi } from "vitest";

import { ALLOWED_PROPERTIES, FORBIDDEN_HINTS, buildEvent, deviceType, disableAnalytics, enableAnalytics, track } from "./analytics";

afterEach(() => disableAnalytics());

describe("analytics allow-list", () => {
  it("accepts allowed events and adds device type", () => {
    const e = buildEvent("report_downloaded", { page: "report" });
    expect(e.event).toBe("report_downloaded");
    expect(e.properties.device_type).toMatch(/mobile|tablet|desktop/);
  });

  it("rejects unknown events", () => {
    expect(() => buildEvent("portfolio_value_changed")).toThrow();
  });

  it.each(["isin", "fund_name", "amount", "weights", "score", "pan", "email"])("rejects %s", (prop) => {
    expect(() => buildEvent("cas_uploaded", { [prop]: "x" })).toThrow();
  });

  it("allow-list contains no portfolio or identity fields", () => {
    for (const p of ALLOWED_PROPERTIES) {
      expect(FORBIDDEN_HINTS.some((h) => p.includes(h))).toBe(false);
    }
  });

  it("rejects nested and long values", () => {
    expect(() => buildEvent("page_view", { page: { holdings: [1] } })).toThrow();
    expect(() => buildEvent("page_view", { page: "x".repeat(65) })).toThrow();
  });

  it("sends nothing until the user consents", () => {
    const send = vi.fn();
    track("login");
    expect(send).not.toHaveBeenCalled();
    enableAnalytics(send);
    track("login");
    expect(send).toHaveBeenCalledTimes(1);
    disableAnalytics();
    track("logout");
    expect(send).toHaveBeenCalledTimes(1);
  });

  it("classifies device by width", () => {
    expect(deviceType(400)).toBe("mobile");
    expect(deviceType(800)).toBe("tablet");
    expect(deviceType(1400)).toBe("desktop");
  });
});

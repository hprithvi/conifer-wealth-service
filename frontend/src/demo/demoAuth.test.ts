import { describe, expect, it } from "vitest";

import { createDemoAuthClient, DEMO_CODE } from "./demoAuth";

describe("demo login", () => {
  it("accepts only the demo code and signs out cleanly", async () => {
    const c = createDemoAuthClient();
    expect((await c.verifyCode("a@b.co", "000000")).error).toMatch(/isn't right/);
    expect(await c.getUser()).toBeNull();
    expect((await c.verifyCode("a@b.co", DEMO_CODE)).error).toBeNull();
    expect((await c.getUser())?.email).toBe("a@b.co");
    await c.signOut();
    expect(await c.getUser()).toBeNull();
  });
});

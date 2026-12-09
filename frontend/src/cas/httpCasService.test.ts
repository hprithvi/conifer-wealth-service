import { describe, expect, it, vi } from "vitest";

import { SAMPLE_CAS } from "../demo/demoCas";
import { createHttpCasService } from "./httpCasService";

const pdf = new File(["%PDF"], "cas.pdf", { type: "application/pdf" });
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

describe("HTTP CAS service", () => {
  it("posts the file and password with the bearer token", async () => {
    const fetchImpl = vi.fn(async () => json(200, SAMPLE_CAS));
    const svc = createHttpCasService("https://api.example/", async () => "tok", fetchImpl);
    const out = await svc.parse(pdf, "secret");
    expect(out.holdings).toHaveLength(SAMPLE_CAS.holdings.length);
    const [url, init] = fetchImpl.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("https://api.example/v1/cas");
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer tok");
    const form = init.body as FormData;
    expect(form.get("password")).toBe("secret");
    expect((form.get("file") as File).name).toBe("cas.pdf");
  });

  it.each([
    [json(422, { detail: { error: "WRONG_PASSWORD" } }), "WRONG_PASSWORD"],
    [json(422, { detail: { error: "SOMETHING_NEW" } }), "UNREADABLE"],
    [json(401, {}), "SESSION"],
    [json(500, {}), "NETWORK"],
  ])("maps responses to explainable errors (%#)", async (res, kind) => {
    const svc = createHttpCasService("https://api", async () => "tok", async () => res);
    await expect(svc.parse(pdf, "x")).rejects.toMatchObject({ kind });
  });

  it("treats a dropped connection and a missing session as errors the user can act on", async () => {
    const offline = createHttpCasService("https://api", async () => "tok", async () => { throw new TypeError("fail"); });
    await expect(offline.parse(pdf, "x")).rejects.toMatchObject({ kind: "NETWORK" });
    const loggedOut = createHttpCasService("https://api", async () => null, vi.fn());
    await expect(loggedOut.parse(pdf, "x")).rejects.toMatchObject({ kind: "SESSION" });
  });
});

import { act, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { CasError, precheck, type CasService } from "../cas/types";
import { createDemoCasService, SAMPLE_CAS } from "../demo/demoCas";
import { consentedUser, fakeAuth } from "../test/fakeAuth";
import { renderApp } from "../test/render";

const pdf = (size = 1000) => new File([new Uint8Array(size)], "cas.pdf", { type: "application/pdf" });
const instant: CasService = { parse: vi.fn(async () => structuredClone(SAMPLE_CAS)) };

async function uploadAndConfirmPage(cas: CasService = instant) {
  renderApp(fakeAuth(consentedUser), "/app/upload", cas);
  await userEvent.upload(await screen.findByLabelText(/choose your cas pdf/i), pdf());
  await userEvent.type(screen.getByLabelText(/pdf password/i), "secret");
  await userEvent.click(screen.getByRole("button", { name: /read my statement/i }));
}

describe("precheck", () => {
  it("rejects non-PDFs and files over 10 MB before uploading", () => {
    expect(precheck(new File(["x"], "a.png", { type: "image/png" }))).toBe("NOT_PDF");
    expect(precheck(pdf(10 * 1024 * 1024 + 1))).toBe("TOO_LARGE");
    expect(precheck(pdf())).toBeNull();
  });
});

describe("CAS upload", () => {
  it("is only reachable when logged in", async () => {
    renderApp(fakeAuth(), "/app/upload", instant);
    expect(await screen.findByRole("heading", { name: /log in to conifer/i })).toBeInTheDocument();
  });

  it("keeps the read button disabled until a file is chosen", async () => {
    renderApp(fakeAuth(consentedUser), "/app/upload", instant);
    expect(await screen.findByRole("button", { name: /read my statement/i })).toBeDisabled();
  });

  it.each([
    ["WRONG_PASSWORD", /didn't open the file/],
    ["EMPTY", /didn't find any holdings/],
    ["UNSUPPORTED", /doesn't look like a CAS/],
  ] as const)("explains %s and offers manual entry", async (kind, text) => {
    await uploadAndConfirmPage({ parse: async () => { throw new CasError(kind); } });
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(text);
    expect(within(alert).getByRole("link", { name: /enter holdings by hand/i })).toBeInTheDocument();
  });

  it("passes the password to the parser and opens the confirm step", async () => {
    const cas: CasService = { parse: vi.fn(async () => structuredClone(SAMPLE_CAS)) };
    await uploadAndConfirmPage(cas);
    expect(cas.parse).toHaveBeenCalledWith(expect.any(File), "secret");
    expect(await screen.findByRole("heading", { name: /check your holdings/i })).toBeInTheDocument();
  });
});

describe("confirm holdings", () => {
  it("lists every matched holding with its weight", async () => {
    await uploadAndConfirmPage();
    const list = await screen.findByRole("list", { name: "Holdings" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(SAMPLE_CAS.holdings.length);
    expect(within(list).getByText("Parag Parikh Flexi Cap Fund")).toBeInTheDocument();
  });

  it("never guesses a fund option: the user must pick, and can't confirm until every line is sorted", async () => {
    await uploadAndConfirmPage();
    const confirm = await screen.findByRole("button", { name: /looks right/i });
    expect(confirm).toBeDisabled();
    expect(screen.getByText(/2 lines need your help/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Regular · Growth" }));
    await userEvent.click(screen.getByRole("button", { name: /leave it out/i }));
    expect(confirm).toBeEnabled();
    expect(screen.getByText("SBI Small Cap Fund")).toBeInTheDocument();
  });

  it("updates the total when a holding is unticked or its value edited", async () => {
    await uploadAndConfirmPage();
    const total = SAMPLE_CAS.holdings.reduce((s, h) => s + h.value, 0);
    const fmt = (n: number) => new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 }).format(n);
    expect(await screen.findByText(fmt(total))).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Include Infosys Ltd"));
    expect(screen.getByText(fmt(total - 71350))).toBeInTheDocument();
    const v = screen.getByLabelText("Value of HDFC Bank Ltd");
    await userEvent.clear(v);
    await userEvent.type(v, "100000");
    expect(screen.getByText(fmt(total - 71350 - 96800 + 100000))).toBeInTheDocument();
  });

  it("saves the portfolio under the chosen name and shows it on the dashboard", async () => {
    await uploadAndConfirmPage();
    await userEvent.click((await screen.findAllByRole("button", { name: /leave it out/i }))[0]);
    await userEvent.click(screen.getByRole("button", { name: /leave it out/i }));
    const name = screen.getByLabelText(/portfolio name/i);
    await userEvent.clear(name);
    await userEvent.type(name, "Family MFs");
    await userEvent.click(screen.getByRole("button", { name: /looks right/i }));
    expect(await screen.findByText("Family MFs")).toBeInTheDocument();
    expect(screen.getByText(/7 holdings/)).toBeInTheDocument();
  });

  it("sends people without a parsed statement back to upload", async () => {
    renderApp(fakeAuth(consentedUser), "/app/confirm", instant);
    expect(await screen.findByRole("heading", { name: /upload your cas/i })).toBeInTheDocument();
  });
});

describe("demo CAS service", () => {
  it("returns sample data, and the special passwords show failure states", async () => {
    vi.useFakeTimers();
    const svc = createDemoCasService();
    const ok = svc.parse(pdf(), "anything");
    const wrong = svc.parse(pdf(), "wrong").catch((e) => e);
    const empty = svc.parse(pdf(), "EMPTY").catch((e) => e);
    await act(async () => { await vi.advanceTimersByTimeAsync(1300); });
    expect((await ok).holdings).toHaveLength(7);
    expect((await wrong).kind).toBe("WRONG_PASSWORD");
    expect((await empty).kind).toBe("EMPTY");
    vi.useRealTimers();
  });
});

describe("confirm holdings: what the parser left out", () => {
  it("lists skipped bonds and NPS, shows warnings, and offers suggestions for unclear lines", async () => {
    const parsed = {
      ...structuredClone(SAMPLE_CAS),
      skipped: [{ kind: "bond" as const, count: 2, value: 200000 }, { kind: "nps" as const, count: 1, value: 75000 }],
      warnings: ["Some values in this statement didn't add up when we read it. Please check them."],
      unmatched: [{
        id: "u9", raw: "ICICI PRU BLUECHIP", value: 5000, reason: "no_match" as const,
        candidates: [{ name: "ICICI Prudential Large Cap Fund", kind: "mutual_fund" as const, variant: "Direct · Growth", group: "Large cap" }],
      }],
    };
    await uploadAndConfirmPage({ parse: async () => parsed });
    expect(await screen.findByText(/2 bonds/)).toBeInTheDocument();
    expect(screen.getByText(/1 NPS account/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent(/didn't add up/);
    await userEvent.click(screen.getByRole("button", { name: /ICICI Prudential Large Cap Fund \(Direct · Growth\)/ }));
    expect(screen.getByLabelText("Include ICICI Prudential Large Cap Fund")).toBeChecked();
  });
});

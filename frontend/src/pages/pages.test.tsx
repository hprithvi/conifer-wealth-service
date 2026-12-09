import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { CONSENT_VERSION } from "../config";
import { consentedUser, fakeAuth, newUser } from "../test/fakeAuth";
import { renderApp } from "../test/render";

describe("home page", () => {
  it("shows the pitch, a login button, five steps, the CAS guide and feedback", async () => {
    renderApp(fakeAuth());
    expect(await screen.findByRole("heading", { level: 1 })).toHaveTextContent(/diversified/i);
    expect(screen.getByRole("link", { name: /log in to get started/i })).toHaveAttribute("href", "/login");
    expect(screen.getAllByRole("listitem").filter((li) => li.classList.contains("step"))).toHaveLength(5);
    expect(screen.getByRole("heading", { name: /what to expect/i })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /how to get your cas/i })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /send feedback/i })).toHaveAttribute(
      "href", expect.stringContaining("mailto:contact@coniferwealth.in"));
  });

  it("switches CAS guide tabs and shows the right password hint", async () => {
    renderApp(fakeAuth());
    expect(await screen.findByText(/the password you choose on the request form/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /NSDL \/ CDSL/ }));
    expect(screen.getByText(/your PAN in capital letters/i)).toBeInTheDocument();
  });
});

describe("login", () => {
  it("rejects an invalid email without calling the server", async () => {
    const client = fakeAuth();
    renderApp(client, "/login");
    await userEvent.type(await screen.findByLabelText(/email address/i), "not-an-email");
    await userEvent.click(screen.getByRole("button", { name: /send code/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/valid email/i);
    expect(client.sendCode).not.toHaveBeenCalled();
  });

  it("sends a code, then logs in with the right code and goes to consent", async () => {
    const client = fakeAuth();
    renderApp(client, "/login");
    await userEvent.type(await screen.findByLabelText(/email address/i), "  New@Example.com ");
    await userEvent.click(screen.getByRole("button", { name: /send code/i }));
    expect(client.sendCode).toHaveBeenCalledWith("new@example.com");
    await userEvent.type(screen.getByLabelText(/^code$/i), "123456");
    await userEvent.click(screen.getByRole("button", { name: /log in/i }));
    expect(await screen.findByRole("heading", { name: /before you start/i })).toBeInTheDocument();
  });

  it("shows a plain error for a wrong code", async () => {
    renderApp(fakeAuth(), "/login");
    await userEvent.type(await screen.findByLabelText(/email address/i), "a@example.com");
    await userEvent.click(screen.getByRole("button", { name: /send code/i }));
    await userEvent.type(screen.getByLabelText(/^code$/i), "000000");
    await userEvent.click(screen.getByRole("button", { name: /log in/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/isn't right/);
  });

  it("requires six digits and strips non-digits", async () => {
    renderApp(fakeAuth(), "/login");
    await userEvent.type(await screen.findByLabelText(/email address/i), "a@example.com");
    await userEvent.click(screen.getByRole("button", { name: /send code/i }));
    const input = screen.getByLabelText(/^code$/i);
    await userEvent.type(input, "12a3");
    expect(input).toHaveValue("123");
    await userEvent.click(screen.getByRole("button", { name: /log in/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/6-digit/);
  });

  it("locks resend for 60 seconds", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const client = fakeAuth();
    const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime });
    renderApp(client, "/login");
    await user.type(await screen.findByLabelText(/email address/i), "a@example.com");
    await user.click(screen.getByRole("button", { name: /send code/i }));
    expect(screen.getByRole("button", { name: /resend in 60s/i })).toBeDisabled();
    for (let i = 0; i < 60; i++) await act(async () => void vi.advanceTimersByTime(1000));
    const resend = screen.getByRole("button", { name: /^resend code$/i });
    expect(resend).toBeEnabled();
    await user.click(resend);
    expect(client.sendCode).toHaveBeenCalledTimes(2);
    vi.useRealTimers();
  });
});

describe("consent and protected pages", () => {
  it("sends logged-out users from the app to login", async () => {
    renderApp(fakeAuth(), "/app");
    expect(await screen.findByRole("heading", { name: /log in to conifer/i })).toBeInTheDocument();
  });

  it("sends users who haven't consented to the consent page", async () => {
    renderApp(fakeAuth(newUser), "/app");
    expect(await screen.findByRole("heading", { name: /before you start/i })).toBeInTheDocument();
  });

  it("requires the terms and 18+ boxes; analytics is optional", async () => {
    const client = fakeAuth(newUser);
    renderApp(client, "/consent");
    await userEvent.click(await screen.findByRole("button", { name: /continue/i }));
    expect(screen.getByRole("alert")).toHaveTextContent(/both required/i);
    expect(client.updateMetadata).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("checkbox", { name: /terms/i }));
    await userEvent.click(screen.getByRole("checkbox", { name: /18 or older/i }));
    await userEvent.click(screen.getByRole("button", { name: /continue/i }));
    await waitFor(() => expect(client.updateMetadata).toHaveBeenCalled());
    const saved = vi.mocked(client.updateMetadata).mock.calls[0][0];
    expect(saved).toMatchObject({ consent_version: CONSENT_VERSION, adult_confirmed: true, analytics_consent: false });
    expect(await screen.findByRole("heading", { name: /your portfolios/i })).toBeInTheDocument();
  });

  it("shows the dashboard to consented users and logs out", async () => {
    const client = fakeAuth(consentedUser);
    renderApp(client, "/app");
    expect(await screen.findByText(/logged in as a@example.com/i)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /^log out$/i }));
    await waitFor(() => expect(client.signOut).toHaveBeenCalled());
  });

  it("asks again when the consent version changes", async () => {
    const stale = { ...consentedUser, metadata: { ...consentedUser.metadata, consent_version: "old" } };
    renderApp(fakeAuth(stale), "/app");
    expect(await screen.findByRole("heading", { name: /before you start/i })).toBeInTheDocument();
  });
});

describe("idle logout", () => {
  it("warns after 55 minutes and logs out at 60", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const client = fakeAuth(consentedUser);
    renderApp(client, "/app");
    await screen.findByText(/logged in as/i);
    await act(async () => void vi.advanceTimersByTime(55 * 60_000));
    expect(screen.getByRole("alertdialog")).toHaveTextContent(/logged out in 5 minutes/);
    await act(async () => void vi.advanceTimersByTime(5 * 60_000));
    expect(client.signOut).toHaveBeenCalled();
    vi.useRealTimers();
  });
});

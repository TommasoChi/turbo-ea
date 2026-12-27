import { renderHook, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import { normalizeContactLink, useLoginBranding } from "./useLoginBranding";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() } }));

describe("useLoginBranding", () => {
  it("shares only the public branding request before sign-in", async () => {
    vi.mocked(api.get).mockResolvedValueOnce({
      login_tagline: " Welcome ",
      login_tagline_hidden: true,
      login_help_text: " Contact support ",
      login_help_link: " help@example.com ",
      smtp_configured: true,
    });

    const first = renderHook(useLoginBranding);
    const second = renderHook(useLoginBranding);

    await waitFor(() =>
      expect(first.result.current).toEqual({
        tagline: "Welcome",
        taglineHidden: true,
        helpText: "Contact support",
        helpLink: "help@example.com",
        smtpConfigured: true,
      }),
    );
    expect(second.result.current).toEqual(first.result.current);
    expect(api.get).toHaveBeenCalledExactlyOnceWith("/settings/login-branding");
  });
});

describe("normalizeContactLink", () => {
  it("returns empty for empty input", () => {
    expect(normalizeContactLink("")).toBe("");
    expect(normalizeContactLink("   ")).toBe("");
  });

  it("preserves links that already have a scheme", () => {
    expect(normalizeContactLink("https://example.com")).toBe("https://example.com");
    expect(normalizeContactLink("http://example.com/path")).toBe("http://example.com/path");
    expect(normalizeContactLink("mailto:foo@bar.com")).toBe("mailto:foo@bar.com");
    expect(normalizeContactLink("tel:+1-555-0100")).toBe("tel:+1-555-0100");
  });

  it("prepends mailto: for bare email addresses", () => {
    expect(normalizeContactLink("support@example.com")).toBe("mailto:support@example.com");
    expect(normalizeContactLink("  it.help@company.co.uk  ")).toBe("mailto:it.help@company.co.uk");
  });

  it("returns other values as-is", () => {
    expect(normalizeContactLink("contact us")).toBe("contact us");
    expect(normalizeContactLink("/internal/help")).toBe("/internal/help");
  });
});

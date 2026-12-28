import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import "@/i18n";

import UntrustedPublisherNotice from "./UntrustedPublisherNotice";

describe("UntrustedPublisherNotice", () => {
  it("warns that previously loaded code may run until restart", () => {
    render(
      <UntrustedPublisherNotice
        extension={{
          publisher: "bob",
          enabled: true,
          status: "installed",
          publisher_trusted: false,
        }}
      />,
    );
    const alert = screen.getByRole("alert");
    expect(alert).toHaveClass("MuiAlert-colorWarning");
    expect(alert.textContent).toBe(
      "key_offIts publisher, bob, is no longer trusted on this instance. Previously loaded code may run until the backend restarts. The extension will not load at restart. Its data is kept. Trust the publisher again from the Community section, or uninstall the extension.",
    );
  });

  it.each([
    { status: "needs_restart", enabled: true },
    { status: "installed", enabled: false },
    { status: "disabled", enabled: false },
  ])("makes no runtime claim for $status with enabled=$enabled", (state) => {
    render(
      <UntrustedPublisherNotice
        extension={{ ...state, publisher: "bob", publisher_trusted: false }}
      />,
    );
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("The extension will not load at restart.");
    expect(alert).not.toHaveTextContent(/running|may run/);
    expect(alert).toHaveTextContent("Its data is kept.");
  });

  it("says an extension that is not loaded needs a restart as well", () => {
    render(
      <UntrustedPublisherNotice
        extension={{ publisher: "bob", enabled: true, status: "failed", publisher_trusted: false }}
      />,
    );
    expect(screen.getByRole("alert").textContent).toBe(
      "key_offIts publisher, bob, is not trusted on this instance, so the extension is not loaded. Its data is kept. Trust the publisher again from the Community section and restart the backend, or uninstall the extension.",
    );
  });
});

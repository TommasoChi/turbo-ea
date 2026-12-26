import { act, render, screen } from "@testing-library/react";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { describe, expect, it } from "vitest";

import i18n from "@/i18n";

import RevokedNotice from "./RevokedNotice";

describe("RevokedNotice", () => {
  it("retains the warning and reason when the translation bundle is missing", async () => {
    const empty = createInstance();
    await empty.init({ lng: "en", resources: {} });
    render(
      <I18nextProvider i18n={empty}>
        <RevokedNotice reason="Incorrect mappings." />
      </I18nextProvider>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Withdrawn from the community library. It keeps running here; consider disabling or uninstalling it. Reason: Incorrect mappings.",
    );
  });

  it("keeps the inline warning compact without doubling the message padding", () => {
    render(<RevokedNotice reason="" />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveStyle({ marginTop: "4px", paddingTop: "0px", paddingBottom: "0px" });
    // Check the scoped override, since the base Alert message also sets a padding shorthand.
    const selectors = Array.from(alert.classList, (name) => `.${name} .MuiAlert-message`);
    const override = Array.from(document.styleSheets)
      .flatMap((sheet) => Array.from(sheet.cssRules))
      .filter((rule): rule is CSSStyleRule => "selectorText" in rule)
      .find((rule) => selectors.includes(rule.selectorText));
    expect(override?.style.getPropertyValue("padding-top")).toBe("4px");
    expect(override?.style.getPropertyValue("padding-bottom")).toBe("4px");
  });

  it("says the extension was withdrawn and gives the library's reason", () => {
    render(<RevokedNotice reason="Ships a broken relation type." />);
    const alert = screen.getByRole("alert");
    expect(alert).toHaveTextContent("Withdrawn from the community library.");
    expect(alert).toHaveTextContent("Reason: Ships a broken relation type.");
  });

  it("links an address in the reason in a new tab", () => {
    render(<RevokedNotice reason="See https://example.test/notice" />);
    const link = screen.getByRole("link", { name: "https://example.test/notice" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", "noopener noreferrer");
  });

  it("leaves out the reason label when the library gives none", () => {
    render(<RevokedNotice reason="" />);
    expect(screen.getByRole("alert")).not.toHaveTextContent("Reason:");
  });

  it("separates the reason from the notice with a space", () => {
    render(<RevokedNotice reason="Ships a broken relation type." />);
    expect(screen.getByRole("alert").textContent).toBe(
      "gpp_maybeWithdrawn from the community library. It keeps running here; consider disabling or uninstalling it. Reason: Ships a broken relation type.",
    );
  });

  it("reads the notice and the reason label from the viewer's language", async () => {
    const es = i18n.getFixedT("es", "admin");
    const en = i18n.getFixedT("en", "admin");
    for (const key of ["extensions.revoked.title", "extensions.revoked.reason"]) {
      expect(es(key)).not.toBe(en(key));
    }
    await act(async () => {
      await i18n.changeLanguage("es");
    });
    try {
      render(<RevokedNotice reason="x" />);
      expect(screen.getByRole("alert").textContent).toBe(
        `gpp_maybe${es("extensions.revoked.title")} ${es("extensions.revoked.reason")} x`,
      );
    } finally {
      await act(async () => {
        await i18n.changeLanguage("en");
      });
    }
  });
});

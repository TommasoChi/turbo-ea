import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createInstance } from "i18next";
import { I18nextProvider } from "react-i18next";
import { afterEach, describe, expect, it, vi } from "vitest";

import i18n from "@/i18n";
import { communityItem } from "@/test/fixtures/community";

import type { CommunityHandlers } from "./CommunityActions";
import CommunityTile from "./CommunityTile";

function handlers(): CommunityHandlers {
  return { onInstall: vi.fn(), onTrust: vi.fn(), busyKey: null, isWorking: false };
}

afterEach(async () => {
  if (i18n.language !== "en") {
    await act(async () => {
      await i18n.changeLanguage("en");
    });
  }
});

// jsdom does not compute hover styles or the prefixed box orientation.
function tileRule(element: Element, property: string, pseudo = "") {
  const selectors = Array.from(element.classList, (name) => `.${name}${pseudo}`);
  return Array.from(document.styleSheets)
    .flatMap((sheet) => Array.from(sheet.cssRules))
    .filter((rule): rule is CSSStyleRule => "selectorText" in rule)
    .filter((rule) => selectors.includes(rule.selectorText))
    .map((rule) => rule.style.getPropertyValue(property))
    .filter(Boolean)
    .at(-1);
}

describe("CommunityTile", () => {
  it("keeps the publisher and accessible name when the translation bundle is missing", async () => {
    const empty = createInstance();
    await empty.init({ lng: "en", resources: {} });
    render(
      <I18nextProvider i18n={empty}>
        <CommunityTile item={communityItem()} handlers={handlers()} onOpen={vi.fn()} />
      </I18nextProvider>,
    );
    expect(
      screen.getByRole("button", { name: "Open details for ISO 27001 controls" }),
    ).toBeVisible();
    expect(screen.getByText("by alice · 1.2.0")).toBeVisible();
  });

  it("fills the grid row and keeps the details area aligned above the actions", () => {
    render(<CommunityTile item={communityItem()} handlers={handlers()} onOpen={vi.fn()} />);
    const details = screen.getByRole("button", { name: /Open details/ });
    const tile = details.closest(".MuiCard-root")!;
    expect(tile).toHaveStyle({ display: "flex", flexDirection: "column", height: "100%" });
    expect(tileRule(tile, "border-color", ":hover")).toBeTruthy();
    expect(details).toHaveStyle({ alignItems: "stretch", justifyContent: "flex-start" });
    expect(screen.getByText("Controls as cards.").parentElement).toHaveStyle({ height: "100%" });
  });

  it("limits the name to two lines and the summary to three on narrow tiles", () => {
    const item = communityItem({
      name: "Controls ".repeat(12).trim(),
      summary: "Annex A ".repeat(24).trim(),
    });
    render(<CommunityTile item={item} handlers={handlers()} onOpen={vi.fn()} />);
    const name = screen.getByText(item.name);
    expect(name.parentElement).toHaveStyle({ minWidth: "0" });
    for (const [text, lines] of [
      [name, "2"],
      [screen.getByText(item.summary), "3"],
    ] as const) {
      expect(text).toHaveStyle({ display: "-webkit-box", overflow: "hidden" });
      expect(tileRule(text, "-webkit-box-orient")).toBe("vertical");
      expect(tileRule(text, "-webkit-line-clamp")).toBe(lines);
    }
  });

  it("does not reserve space for actions on an up-to-date installation", () => {
    const item = communityItem({ installed_version: "1.2.0" });
    render(<CommunityTile item={item} handlers={handlers()} onOpen={vi.fn()} />);
    const details = screen.getByRole("button");
    expect(details).toHaveAccessibleName("Open details for ISO 27001 controls");
    expect(details.nextElementSibling).toHaveStyle({ display: "none" });
  });

  it("opens the entry's details by its key", async () => {
    const user = userEvent.setup();
    const onOpen = vi.fn();
    render(<CommunityTile item={communityItem()} handlers={handlers()} onOpen={onOpen} />);
    expect(screen.getByText("by alice · 1.2.0")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Open details for ISO 27001 controls" }));
    expect(onOpen).toHaveBeenCalledWith("community-alice--iso27001-controls");
  });

  it("reads its labels from the viewer's language", async () => {
    const es = i18n.getFixedT("es", "admin");
    const en = i18n.getFixedT("en", "admin");
    const item = communityItem();
    const open = es("extensions.store.openDetails", { name: item.name });
    const by = es("extensions.community.byPublisher", { publisher: item.publisher });
    expect(open).not.toBe(en("extensions.store.openDetails", { name: item.name }));
    expect(by).not.toBe(en("extensions.community.byPublisher", { publisher: item.publisher }));

    await act(async () => {
      await i18n.changeLanguage("es");
    });
    render(<CommunityTile item={item} handlers={handlers()} onOpen={vi.fn()} />);
    expect(screen.getByRole("button", { name: open })).toBeInTheDocument();
    expect(screen.getByText(`${by} · ${item.version}`)).toBeInTheDocument();
  });
});

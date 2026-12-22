import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/api/client";
import { STATUS_COLORS } from "@/theme/tokens";
import CardRunsChip from "./CardRunsChip";

vi.mock("@/api/client", () => ({ api: { get: vi.fn() }, isAbortError: () => false }));

const reply = (over: Record<string, unknown> = {}) => ({
  count: 3,
  last_state: "done",
  last_rule_name: "Costly applications",
  last_started_at: "2026-09-05T10:00:00Z",
  ...over,
});

const chip = (updatedAt?: string) => (
  <MemoryRouter>
    <CardRunsChip cardId="c1" updatedAt={updatedAt} />
  </MemoryRouter>
);

describe("CardRunsChip", () => {
  beforeEach(() => {
    vi.mocked(api.get).mockReset().mockResolvedValue(reply());
  });

  it("says how many runs the card has and links to its Activity", async () => {
    render(chip());
    const link = await screen.findByRole("link", { name: /3 automation runs/ });
    expect(link).toHaveAttribute("href", "/admin/automations/activity?card=c1");
    expect(api.get).toHaveBeenCalledWith("/automations/cards/c1/runs", expect.anything());
  });

  it("words one run in the singular", async () => {
    vi.mocked(api.get).mockResolvedValue(reply({ count: 1 }));
    render(chip());
    expect(await screen.findByRole("link", { name: /1 automation run$/ })).toBeInTheDocument();
  });

  it.each([
    ["done", "check_circle"],
    ["failed", "error"],
    ["running", "sync"],
    [null, "bolt"],
  ])("shows the %s outcome with the %s icon", async (last_state, icon) => {
    vi.mocked(api.get).mockResolvedValue(reply({ last_state }));
    render(chip());
    expect(await screen.findByRole("link")).toHaveTextContent(`${icon}3 automation runs`);
  });

  it("draws the border in the colour of the last outcome", async () => {
    vi.mocked(api.get).mockResolvedValue(reply({ last_state: "failed" }));
    render(chip());
    const link = await screen.findByRole("link");
    // jsdom drops the colour after MUI's `border` shorthand, so read the emitted rule.
    const own = [...link.classList].find((c) => c.startsWith("css-"));
    const css = [...document.querySelectorAll("style")].map((s) => s.textContent).join("");
    expect(css).toMatch(new RegExp(`\\.${own}\\{[^}]*border-color:${STATUS_COLORS.error};`));
  });

  it("tells the last rule and when in the tooltip", async () => {
    render(chip());
    await userEvent.setup().hover(await screen.findByRole("link"));
    expect(await screen.findByRole("tooltip")).toHaveTextContent(
      /Last: Costly applications, .*2026/,
    );
  });

  it("says only when if the rule's name is gone", async () => {
    vi.mocked(api.get).mockResolvedValue(reply({ last_rule_name: null }));
    render(chip());
    await userEvent.setup().hover(await screen.findByRole("link"));
    const tip = await screen.findByRole("tooltip");
    expect(tip).toHaveTextContent(/2026/);
    expect(tip).not.toHaveTextContent("Last: ,");
  });

  it("renders nothing while loading", () => {
    vi.mocked(api.get).mockReturnValue(new Promise(() => {}));
    const { container } = render(chip());
    expect(container).toBeEmptyDOMElement();
  });

  it("renders nothing without runs", async () => {
    vi.mocked(api.get).mockResolvedValue(reply({ count: 0, last_state: null }));
    const { container } = render(chip());
    // Let the answer render: before it does, the chip is empty whatever the count.
    await act(async () => {});
    expect(container).toBeEmptyDOMElement();
  });

  it("re-reads when the card changes and renders nothing if that read fails", async () => {
    const { container, rerender } = render(chip("1"));
    await screen.findByRole("link");
    vi.mocked(api.get).mockRejectedValue(new Error("nope"));
    rerender(chip("2"));
    await waitFor(() => expect(container).toBeEmptyDOMElement());
    expect(api.get).toHaveBeenCalledTimes(2);
  });
});

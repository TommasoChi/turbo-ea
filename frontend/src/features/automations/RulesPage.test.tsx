import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [
      { key: "Application", label: "Application", stakeholder_roles: [], subtypes: [] },
      { key: "ITComponent", label: "IT Component", stakeholder_roles: [], subtypes: [] },
    ],
    relationTypes: [],
    loading: false,
  }),
}));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith } from "@/test/render";
import type { AutomationRule } from "@/types";
import { vocabularyFixture } from "./vocabularyFixture";

import RulesPage from "./RulesPage";

const rule = (over: Partial<AutomationRule>): AutomationRule => ({
  id: "r1",
  name: "Rule",
  description: "",
  subject_type: "Application",
  trigger: { kind: "card.updated" },
  conditions: { mode: "all", members: [] },
  actions: [{ kind: "stop" }],
  options: { once_per_subject: true, reconcile: false },
  enabled: true,
  template_key: null,
  last_run_at: null,
  last_outcome: null,
  problems: [],
  warnings: [],
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
  ...over,
});

const RULES = [
  rule({ id: "a", name: "Application without an owner", last_outcome: "done" }),
  rule({ id: "b", name: "Owner check", enabled: false, subject_type: "ITComponent" }),
  rule({ id: "c", name: "Broken rule", problems: [{ code: "actions_required", path: "actions", params: {} }] }),
  rule({ id: "d", name: "Flaky rule", last_outcome: "failed" }),
];

function renderPage(route = "/admin/automations") {
  return renderWithProviders(<RulesPage />, {
    route,
    routes: [{ path: "/admin/automations" }],
    user: userWith("automations.view", "automations.manage"),
  });
}

const cards = () => screen.getAllByTestId("automation-rule-card");
const names = () => cards().map((c) => within(c).getByTestId("automation-rule-open").textContent);

describe("RulesPage", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", "/automations/rules", RULES);
    mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
  });

  it("renders a card per rule with its name linking to the editor and its sentence", async () => {
    renderPage();
    await screen.findByText("Application without an owner");
    expect(cards()).toHaveLength(4);
    expect(screen.getAllByTestId("automation-rule-open")[0]).toHaveAttribute(
      "href",
      "/admin/automations/rules/a",
    );
    expect(
      (await screen.findAllByText(/When a card of type Application is updated, in every case, then stop here/)).length,
    ).toBeGreaterThan(0);
  });

  it("counts every status tab and filters on it", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    expect(screen.getByRole("tab", { name: "All 4" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "On 3" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Paused 1" })).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Needs attention 2" })).toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Needs attention 2" }));
    expect(names()).toEqual(["Broken rule", "Flaky rule"]);
  });

  it("opens on the tab the status query names", async () => {
    renderPage("/admin/automations?status=paused");
    await screen.findByText("Owner check");
    expect(names()).toEqual(["Owner check"]);
  });

  it("narrows on the first character and ranks a word start above a contains match", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    await user.type(screen.getByRole("searchbox", { name: "Search rules" }), "o");
    expect(names()).toEqual(["Owner check", "Application without an owner", "Broken rule"]);
  });

  it("filters by card type", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    await user.click(screen.getByRole("combobox", { name: "Card type" }));
    await user.click(await screen.findByRole("option", { name: "IT Component" }));
    expect(names()).toEqual(["Owner check"]);
  });

  it("opens the row menu with the keyboard and asks before deleting", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    const menuButton = within(cards()[0]).getByRole("button", { name: "More actions" });
    menuButton.focus();
    await user.keyboard("{Enter}");
    const menu = await screen.findByRole("menu");
    const items = within(menu).getAllByRole("menuitem");
    ["Open", "Run now", "Duplicate", "Let it act again", "Delete"].forEach((name, i) =>
      expect(items[i]).toHaveAccessibleName(name),
    );
    expect(items).toHaveLength(5);
    await user.click(within(menu).getByRole("menuitem", { name: "Delete" }));
    expect(mockApi.calls.filter((c) => c.method === "delete")).toHaveLength(0);
    mockApi.on("delete", "/automations/rules/a", undefined);
    await user.click(await screen.findByRole("button", { name: "Delete rule" }));
    await waitFor(() =>
      expect(mockApi.calls.some((c) => c.method === "delete" && c.path === "/automations/rules/a")).toBe(true),
    );
  });

  it("asks before clearing what the rule already handled", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    await user.click(within(cards()[0]).getByRole("button", { name: "More actions" }));
    await user.click(await screen.findByRole("menuitem", { name: "Let it act again" }));
    expect(mockApi.calls.some((c) => c.path.endsWith("/holds"))).toBe(false);
    mockApi.on("delete", "/automations/rules/a/holds", { cleared: 3 });
    await user.click(await screen.findByRole("button", { name: "Let it act again" }));
    await waitFor(() => expect(mockApi.calls.some((c) => c.path === "/automations/rules/a/holds")).toBe(true));
  });

  it("offers Test it first when a paused rule is switched on", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    await user.click(within(cards()[1]).getByRole("switch"));
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByRole("button", { name: "Test it first" })).toBeInTheDocument();
    mockApi.on("post", "/automations/rules/b/enabled", rule({ id: "b", enabled: true }));
    await user.click(within(dialog).getByRole("button", { name: "Turn on now" }));
    await waitFor(() =>
      expect(mockApi.calls.some((c) => c.path === "/automations/rules/b/enabled")).toBe(true),
    );
  });

  it("says what failed when the switch is refused", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    mockApi.on("post", "/automations/rules/a/enabled", () => {
      throw new Error("nope");
    });
    await user.click(within(cards()[0]).getByRole("switch"));
    expect(await screen.findByText(/could not turn the rule off/i)).toBeInTheDocument();
  });

  it("shows an error with Try again when the load fails, then the list", async () => {
    mockApi.on("get", "/automations/rules", () => {
      throw new Error("boom");
    });
    const { user } = renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByTestId("automation-rule-card")).not.toBeInTheDocument();
    mockApi.on("get", "/automations/rules", RULES);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Owner check")).toBeInTheDocument();
  });

  it("shows the empty state with New rule when there are no rules", async () => {
    mockApi.on("get", "/automations/rules", []);
    renderPage();
    expect(await screen.findByText(/a rule watches your cards/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "New rule" })).toHaveAttribute(
      "href",
      "/admin/automations/rules/new",
    );
  });
});

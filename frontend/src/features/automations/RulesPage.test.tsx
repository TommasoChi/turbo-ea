import { act, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useLocation } from "react-router";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
const metamodel = vi.hoisted(() => ({
  types: [
    { key: "Application", label: "Application", stakeholder_roles: [], subtypes: [] },
    { key: "ITComponent", label: "IT Component", stakeholder_roles: [], subtypes: [] },
  ] as Record<string, unknown>[],
  relationTypes: [] as Record<string, unknown>[],
}));
const defaultTypes = [...metamodel.types];
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({ ...metamodel, loading: false }),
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

const UID = "11111111-aaaa-4aaa-8aaa-111111111111";
const TAG = "22222222-bbbb-4bbb-8bbb-222222222222";
const CARD_OK = "33333333-cccc-4ccc-8ccc-333333333333";
const CARD_HIDDEN = "44444444-dddd-4ddd-8ddd-444444444444";
const UUID = /[0-9a-f]{8}-[0-9a-f]{4}-/;

function Probe() {
  const { pathname, search } = useLocation();
  return <div data-testid="probe">{pathname + search}</div>;
}

function renderPage(route = "/admin/automations", ...permissions: string[]) {
  return renderWithProviders(<RulesPage />, {
    route,
    routes: [{ path: "/admin/automations" }, { path: "/admin/automations/rules/:id", element: <Probe /> }],
    user: userWith(...(permissions.length ? permissions : ["automations.view", "automations.manage"])),
  });
}

const cards = () => screen.getAllByTestId("automation-rule-card");
const names = () => cards().map((c) => within(c).getByTestId("automation-rule-open").textContent);

describe("RulesPage", () => {
  beforeEach(() => {
    mockApi.reset();
    metamodel.types = [...defaultTypes];
    metamodel.relationTypes = [];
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

  it("shows no retry notice when a rule's card type no longer exists, and keeps it for a failure", async () => {
    mockApi.fail("get", /^\/automations\/vocabulary/, 404);
    const gone = renderPage();
    await screen.findByText("Owner check");
    await waitFor(() => expect(mockApi.callsOf("get", /^\/automations\/vocabulary/).length).toBeGreaterThan(0));
    await act(async () => new Promise((r) => setTimeout(r, 20)));
    expect(screen.queryByText(/could not be loaded in full/)).not.toBeInTheDocument();
    gone.unmount();
    mockApi.fail("get", /^\/automations\/vocabulary/, 500);
    renderPage();
    expect(await screen.findByText(/could not be loaded in full/)).toBeInTheDocument();
  });

  it("lets the status tabs scroll on a narrow screen", async () => {
    const { container } = renderPage();
    await screen.findByText("Owner check");
    expect(container.querySelector(".MuiTabs-scrollableX")).not.toBeNull();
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

  it("runs a rule now from its menu, follows the run and links to its Activity", async () => {
    mockApi.on("post", "/automations/rules/a/run", { job_id: "j1", rule_id: "a", kind: "run", state: "running" });
    mockApi.on("get", "/automations/jobs/j1", {
      job_id: "j1",
      rule_id: "a",
      kind: "run",
      state: "done",
      progress: {},
      result: { scanned: 9, matched: 2, fired: 2, failed: 0, counters: { cards_updated: 2 }, reports: [], note: null, truncated: false },
      error: null,
      started_at: null,
      finished_at: null,
    });
    const { user } = renderPage();
    await screen.findByText("Owner check");
    await user.click(within(cards()[0]).getByRole("button", { name: "More actions" }));
    await user.click(await screen.findByRole("menuitem", { name: "Run now" }));
    const dialog = await screen.findByRole("dialog", { name: "Run this rule now?" });
    expect(mockApi.callsOf("post")).toHaveLength(0);
    await user.click(within(dialog).getByRole("checkbox", { name: "Include cards it already acted on" }));
    await user.click(within(dialog).getByRole("button", { name: "Run now" }));
    expect(await within(dialog).findByText("It updated 2 cards.")).toBeInTheDocument();
    expect(mockApi.callsOf("post", "/automations/rules/a/run")[0].body).toEqual({ again: true });
    expect(within(dialog).getByRole("link", { name: "See what it did in Activity" })).toHaveAttribute(
      "href",
      "/admin/automations/activity?rule=a",
    );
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
    expect(within(cards()[0]).getByRole("switch")).toBeChecked();
  });

  it("words a refusal that carries problems instead of printing the server's status line", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    mockApi.fail("post", "/automations/rules/a/enabled", 422, {
      problems: [{ code: "actions_required", path: "actions", params: {} }],
    });
    await user.click(within(cards()[0]).getByRole("switch"));
    expect(await screen.findByText("Could not turn the rule off: Add at least one action.")).toBeInTheDocument();
  });

  it.each([
    ["read_scope_restricted", "", /Some cards are hidden from you/],
    ["cost_view_required", "actions[0]", /not allowed to see costs/],
  ])("words a turn-on refused with %s and leaves the switch off", async (code, path, words) => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    mockApi.fail("post", "/automations/rules/b/enabled", 422, { problems: [{ code, path, params: {} }] });
    await user.click(within(cards()[1]).getByRole("switch"));
    await user.click(await screen.findByRole("button", { name: "Turn on now" }));
    expect(await screen.findByText(words)).toBeInTheDocument();
    await waitFor(() => expect(within(cards()[1]).getByRole("switch")).not.toBeChecked());
  });

  it("opens the editor with ?test=1 when Test it first is chosen", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    await user.click(within(cards()[1]).getByRole("switch"));
    await user.click(await screen.findByRole("button", { name: "Test it first" }));
    expect((await screen.findByTestId("probe")).textContent).toBe("/admin/automations/rules/b?test=1");
  });

  it("writes the status tab to the URL and reads it back", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    await user.click(screen.getByRole("tab", { name: "Paused 1" }));
    expect(names()).toEqual(["Owner check"]);
    expect(screen.getByRole("tab", { name: "Paused 1" })).toHaveAttribute("aria-selected", "true");
    await user.click(screen.getByRole("tab", { name: "All 4" }));
    expect(names()).toHaveLength(4);
  });

  it("names people, tags and cards in a sentence and never prints an id", async () => {
    mockApi.on("get", "/automations/rules", [
      rule({
        id: "x",
        name: "Refs",
        actions: [
          { kind: "create_todo", assignee: { kind: "user", user_id: UID }, description_template: "Fix" },
          { kind: "set_tags", mode: "add", tag_ids: [TAG] },
          { kind: "set_parent", target: { kind: "card", card_id: CARD_OK } },
          { kind: "link_relation", relation_type: "uses", target: { kind: "card", card_id: CARD_HIDDEN } },
        ],
      }),
    ]);
    mockApi.on("get", "/users", [{ id: UID, display_name: "Ada Lovelace" }]);
    mockApi.on("get", "/tag-groups", [{ id: "g", name: "G", mode: "multi", tags: [{ id: TAG, name: "Critical" }] }]);
    mockApi.on("get", /^\/cards\?/, { items: [{ id: CARD_OK, name: "Billing" }] });
    renderPage();
    const sentence = await screen.findByText(/Ada Lovelace/);
    expect(sentence.textContent).toContain("«Critical»");
    expect(sentence.textContent).toContain("«Billing»");
    expect(sentence.textContent).toContain("«a card that is not available»");
    expect(sentence.textContent).not.toMatch(UUID);
  });

  it("reads a relation by its forward verb from the source type and its reverse verb from the target type", async () => {
    metamodel.relationTypes = [
      { key: "uses", label: "uses", reverse_label: "is used by", source_type_key: "Application", target_type_key: "ITComponent" },
    ];
    const hasUses = { mode: "all", members: [{ field: "relations.uses", op: "has_any" }] };
    mockApi.on("get", "/automations/rules", [
      rule({ id: "s", name: "From source", subject_type: "Application", conditions: hasUses }),
      rule({ id: "t", name: "From target", subject_type: "ITComponent", conditions: hasUses }),
    ]);
    renderPage();
    expect(await screen.findByText(/has at least one «uses» relation/)).toBeInTheDocument();
    expect(await screen.findByText(/has at least one «is used by» relation/)).toBeInTheDocument();
  });

  it("reads the reverse verb of a relation in a target-side rule's trigger and action too", async () => {
    metamodel.relationTypes = [
      { key: "uses", label: "uses", reverse_label: "is used by", source_type_key: "Application", target_type_key: "ITComponent" },
    ];
    mockApi.on("get", "/automations/rules", [
      rule({
        id: "t",
        name: "From target",
        subject_type: "ITComponent",
        trigger: { kind: "relation.created", relation_type: "uses" },
        actions: [{ kind: "link_relation", relation_type: "uses", target: { kind: "related", relation_type: "uses" } }],
      }),
    ]);
    renderPage();
    const sentence = await screen.findByText(/When a relation \(is used by\) is added/);
    expect(sentence.textContent).toContain("add the relation «is used by» to the card related through «is used by»");
    expect(sentence.textContent).not.toContain("«uses»");
  });

  it("names a subtype by the rule's own card type when two types share its key", async () => {
    metamodel.types = [
      { key: "Application", label: "Application", stakeholder_roles: [], subtypes: [{ key: "microservice", label: "Web application" }] },
      { key: "ITComponent", label: "IT Component", stakeholder_roles: [], subtypes: [{ key: "microservice", label: "Web server" }] },
    ];
    mockApi.on("get", "/automations/rules", [
      rule({
        id: "s",
        name: "App",
        subject_type: "Application",
        conditions: { mode: "all", members: [{ field: "subtype", op: "is", value: "microservice" }] },
      }),
      rule({
        id: "t",
        name: "Component",
        subject_type: "ITComponent",
        conditions: { mode: "all", members: [{ field: "subtype", op: "is", value: "microservice" }] },
      }),
    ]);
    renderPage();
    expect(await screen.findByText(/«Web application»/)).toBeInTheDocument();
    expect(await screen.findByText(/«Web server»/)).toBeInTheDocument();
  });

  it("falls back to neutral phrases, without an error, when the people list is refused", async () => {
    mockApi.on("get", "/automations/rules", [
      rule({ id: "x", name: "Refs", actions: [{ kind: "create_todo", assignee: { kind: "user", user_id: UID } }] }),
    ]);
    mockApi.on("get", "/users", () => {
      throw new Error("forbidden");
    });
    renderPage("/admin/automations", "automations.view");
    expect(await screen.findByText(/«a person»/)).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("names an id nobody can resolve with a neutral phrase", async () => {
    mockApi.on("get", "/automations/rules", [
      rule({ id: "x", name: "Refs", actions: [{ kind: "create_todo", assignee: { kind: "user", user_id: UID } }] }),
    ]);
    mockApi.on("get", "/users", []);
    renderPage();
    const sentence = await screen.findByText(/«a person»/);
    expect(sentence.textContent).not.toMatch(UUID);
  });

  it("shows a type missing from the metamodel as a neutral phrase, not its key", async () => {
    mockApi.on("get", "/automations/rules", [rule({ id: "x", name: "Old", subject_type: "Gone" })]);
    const { user } = renderPage();
    const card = (await screen.findAllByTestId("automation-rule-card"))[0];
    expect(within(card).getByText("Unknown card type")).toBeInTheDocument();
    expect(card.textContent).not.toContain("Gone");
    await user.click(screen.getByRole("combobox", { name: "Card type" }));
    const listbox = await screen.findByRole("listbox");
    expect(within(listbox).getByRole("option", { name: "Unknown card type" })).toBeInTheDocument();
    expect(within(listbox).queryByRole("option", { name: "Gone" })).not.toBeInTheDocument();
  });

  it("says so once when a vocabulary could not be loaded", async () => {
    mockApi.on("get", /^\/automations\/vocabulary/, () => {
      throw new Error("down");
    });
    renderPage();
    expect(await screen.findByText(/could not be loaded in full/i)).toBeInTheDocument();
  });

  const duplicate = async (user: ReturnType<typeof renderPage>["user"]) => {
    await user.click(within(cards()[0]).getByRole("button", { name: "More actions" }));
    await user.click(await screen.findByRole("menuitem", { name: "Duplicate" }));
    expect((await screen.findByTestId("probe")).textContent).toBe("/admin/automations/rules/copy");
    return mockApi.calls.find((c) => c.method === "post" && c.path === "/automations/rules")?.body as {
      name: string;
      enabled: boolean;
    };
  };
  const shortLimit = { ...vocabularyFixture, limits: { ...vocabularyFixture.limits, name_length: 50 } };

  it("opens the copy of a rule, cut to the name limit the vocabulary gives", async () => {
    const long = "x".repeat(200);
    mockApi.on("get", "/automations/rules", [rule({ id: "a", name: long })]);
    mockApi.on("get", /^\/automations\/vocabulary/, shortLimit);
    mockApi.on("post", "/automations/rules", (_p, body) => ({ ...rule({ id: "copy" }), ...(body as object) }));
    const { user } = renderPage();
    await screen.findByText(long);
    const sent = await duplicate(user);
    expect(sent.name).toHaveLength(50);
    expect(sent.enabled).toBe(false);
  });

  it("asks for the limit when the vocabulary was not loaded with the list", async () => {
    const long = "x".repeat(200);
    mockApi.on("get", "/automations/rules", [rule({ id: "a", name: long })]);
    mockApi.on("get", /^\/automations\/vocabulary/, () => {
      throw new Error("down");
    });
    mockApi.on("post", "/automations/rules", (_p, body) => ({ ...rule({ id: "copy" }), ...(body as object) }));
    const { user } = renderPage();
    await screen.findByText(/could not be loaded in full/i);
    mockApi.on("get", /^\/automations\/vocabulary/, shortLimit);
    const sent = await duplicate(user);
    expect(sent.name).toHaveLength(50);
  });

  it("says one card, not '1 cards', after Let it act again", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    mockApi.on("delete", "/automations/rules/a/holds", { cleared: 1 });
    await user.click(within(cards()[0]).getByRole("button", { name: "More actions" }));
    await user.click(await screen.findByRole("menuitem", { name: "Let it act again" }));
    await user.click(await screen.findByRole("button", { name: "Let it act again" }));
    expect(await screen.findByText("The rule will act again on 1 card.")).toBeInTheDocument();
  });

  it("words a Let it act again refused because some cards are hidden from the caller", async () => {
    const { user } = renderPage();
    await screen.findByText("Owner check");
    mockApi.fail("delete", "/automations/rules/a/holds", 422, { problems: [{ code: "read_scope_restricted", path: "", params: {} }] });
    await user.click(within(cards()[0]).getByRole("button", { name: "More actions" }));
    await user.click(await screen.findByRole("menuitem", { name: "Let it act again" }));
    await user.click(await screen.findByRole("button", { name: "Let it act again" }));
    expect(await screen.findByText(/you are not allowed to do this/)).toBeInTheDocument();
  });

  it("leaves a viewer a read-only list: switch disabled, menu with Open only", async () => {
    const { user } = renderPage("/admin/automations", "automations.view");
    await screen.findByText("Owner check");
    expect(within(cards()[0]).getByRole("switch")).toBeDisabled();
    await user.click(within(cards()[0]).getByRole("button", { name: "More actions" }));
    const items = await within(await screen.findByRole("menu")).findAllByRole("menuitem");
    expect(items).toHaveLength(1);
    expect(items[0]).toHaveAccessibleName("Open");
  });

  it("offers a viewer no New rule in the empty state", async () => {
    mockApi.on("get", "/automations/rules", []);
    renderPage("/admin/automations", "automations.view");
    await screen.findByText(/a rule watches your cards/i);
    expect(screen.queryByRole("link", { name: "New rule" })).not.toBeInTheDocument();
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
    expect(screen.getByRole("link", { name: "Start from a template" })).toHaveAttribute("href", "/admin/automations/templates");
  });
});

describe("RulesPage: a rule about surveys", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", "/automations/rules", [rule({ name: "Chase answers", subject_type: "__surveys__" })]);
    mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
  });

  it("calls its subject Surveys on the chip and in the type filter", async () => {
    const { user } = renderPage();
    const card = await screen.findByTestId("automation-rule-card");
    expect(within(card).getByText("Surveys")).toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "Card type" }));
    expect(screen.getByRole("option", { name: "Surveys" })).toBeInTheDocument();
  });
});

import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { Link, useLocation } from "react-router";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [
      { key: "Application", label: "Application", stakeholder_roles: [], subtypes: [], fields_schema: [] },
      { key: "ITComponent", label: "IT Component", stakeholder_roles: [], subtypes: [], fields_schema: [] },
    ],
    relationTypes: [],
    loading: false,
  }),
}));
import { invalidateUserOptions } from "@/components/UserMultiSelect";
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith } from "@/test/render";
import type { AutomationRule } from "@/types";
import { surveyVocabularyFixture, vocabularyFixture } from "./vocabularyFixture";
import RuleEditorPage from "./RuleEditorPage";

const RULE: AutomationRule = {
  id: "r1",
  name: "Application without an owner",
  description: "",
  subject_type: "Application",
  trigger: { kind: "card.updated" },
  conditions: { mode: "all", members: [] },
  actions: [{ kind: "stop" }],
  options: { once_per_subject: true, reconcile: false },
  enabled: false,
  template_key: null,
  last_run_at: null,
  last_outcome: null,
  problems: [],
  warnings: [],
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function Probe() {
  const { pathname } = useLocation();
  return <div data-testid="probe">{pathname}</div>;
}

function StateProbe() {
  return <div data-testid="state">{JSON.stringify(useLocation().state)}</div>;
}

const EDIT = "/admin/automations/rules/r1";

function renderEditor(route = EDIT, ...permissions: string[]) {
  const page = (
    <>
      <RuleEditorPage />
      <StateProbe />
      <Link to="/elsewhere">leave</Link>
      <Link to="/admin/automations/rules/new">go-new</Link>
      <Link to="/admin/automations/rules/r2">go-r2</Link>
    </>
  );
  return renderWithProviders(page, {
    route,
    routes: [
      { path: "/admin/automations/rules/new" },
      { path: "/admin/automations/rules/:id" },
      { path: "/admin/automations/rules/r9", element: <Probe /> },
      { path: "/elsewhere", element: <div data-testid="elsewhere" /> },
    ],
    user: userWith(...(permissions.length ? permissions : ["automations.view", "automations.manage"])),
  });
}

const scrollIntoView = vi.fn();
const nameBox = () => screen.findByRole("textbox", { name: "Rule name" });

describe("RuleEditorPage", () => {
  beforeEach(() => {
    mockApi.reset();
    invalidateUserOptions();
    scrollIntoView.mockClear();
    Element.prototype.scrollIntoView = scrollIntoView;
    mockApi.on("get", "/automations/rules/r1", RULE);
    mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
    mockApi.on("get", "/tag-groups", []);
    mockApi.on("get", "/users", []);
  });

  it("loads a rule: its name, state, steps and sentence", async () => {
    renderEditor();
    expect(await nameBox()).toHaveValue("Application without an owner");
    expect(screen.getByText("Paused")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "When" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "If" })).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "Then" })).toBeInTheDocument();
    expect(
      await screen.findByText("When a card of type Application is updated, in every case, then stop here."),
    ).toBeInTheDocument();
    expect(screen.getByTestId("automation-editor")).toBeInTheDocument();
  });

  it("says so when the rule cannot be loaded", async () => {
    mockApi.fail("get", "/automations/rules/r1", 404);
    renderEditor();
    expect(await screen.findByText("The rule could not be loaded.")).toBeInTheDocument();
  });

  it("saves a new rule and moves to its own URL without asking to leave", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    mockApi.on("post", "/automations/rules", (_p, body) => ({ ...RULE, ...(body as object), id: "r9" }));
    const { user } = renderEditor("/admin/automations/rules/new");
    await user.type(await nameBox(), "My rule");
    await user.click(screen.getByRole("combobox", { name: "About" }));
    await user.click(screen.getByRole("option", { name: "Application" }));
    await user.click(screen.getByRole("button", { name: "Save" }));

    expect((await screen.findByTestId("probe")).textContent).toBe("/admin/automations/rules/r9");
    expect(mockApi.callsOf("post", "/automations/rules")[0].body).toMatchObject({
      name: "My rule",
      subject_type: "Application",
      enabled: false,
    });
    expect(confirm).not.toHaveBeenCalled();
    confirm.mockRestore();
  });

  it("keeps the actions of a rule it loaded when it saves", async () => {
    mockApi.on("put", "/automations/rules/r1", (_p, body) => ({ ...RULE, ...(body as object) }));
    const { user } = renderEditor();
    const name = await nameBox();
    await user.clear(name);
    await user.type(name, "Renamed");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("The rule was saved.");
    expect(mockApi.callsOf("put", "/automations/rules/r1")[0].body).toMatchObject({
      name: "Renamed",
      actions: [{ kind: "stop" }],
    });
  });

  it("saves a hidden card's token back unchanged after an unrelated edit", async () => {
    const hidden = { field: "parent_id", op: "is", value: "hidden:tok1" };
    mockApi.on("get", "/automations/rules/r1", { ...RULE, conditions: { mode: "all", members: [hidden] } });
    mockApi.on("get", /^\/automations\/vocabulary/, {
      ...vocabularyFixture,
      fields: [...vocabularyFixture.fields, { path: "parent_id", type: "card", group: "card", source: "builtin" }],
      operators: { ...vocabularyFixture.operators, card: ["is", "is_not"] },
    });
    mockApi.on("put", "/automations/rules/r1", (_p, body) => ({ ...RULE, ...(body as object) }));
    const { user } = renderEditor();
    expect(await screen.findByText("A card you cannot see")).toBeInTheDocument();
    await user.type(await nameBox(), "!");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("The rule was saved.");
    expect(mockApi.callsOf("put", "/automations/rules/r1")[0].body).toMatchObject({
      conditions: { mode: "all", members: [hidden] },
    });
    expect(mockApi.calls.some((c) => c.path.startsWith("/cards"))).toBe(false);
  });

  it("lists what the server refused and words it in plain language", async () => {
    mockApi.fail("put", "/automations/rules/r1", 422, {
      problems: [{ code: "cron_invalid", path: "trigger.cron", params: {} }],
    });
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("button", { name: "The schedule is not valid." })).toBeInTheDocument();
    expect(screen.getByText("1 thing to fix")).toBeInTheDocument();
  });

  it("shows a refused save that belongs to no part of the rule, with the refused notice", async () => {
    mockApi.fail("put", "/automations/rules/r1", 422, { problems: [{ code: "read_scope_restricted", path: "", params: {} }] });
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Some cards are hidden from you/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Some cards are hidden from you/ })).not.toBeInTheDocument();
    expect(screen.getByText("The rule was not saved: 1 thing to fix.")).toBeInTheDocument();
  });

  it("words a cost field a condition uses that the caller may not see", async () => {
    const row = { field: "name", op: "is", value: "x" };
    mockApi.on("get", "/automations/rules/r1", { ...RULE, conditions: { mode: "all", members: [row] } });
    mockApi.fail("put", "/automations/rules/r1", 422, { problems: [{ code: "cost_view_required", path: "conditions.members[0]", params: {} }] });
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    await user.click(screen.getByRole("button", { name: "Save" }));
    const item = await screen.findByRole("button", { name: /not allowed to see costs/ });
    expect(screen.getByText("The rule was not saved: 1 thing to fix.")).toBeInTheDocument();
    await user.click(item);
    expect(screen.getByRole("combobox", { name: "Field" })).toHaveFocus();
  });

  it("asks for the users and the tag groups once each when the editor opens", async () => {
    const USER = "11111111-aaaa-4aaa-8aaa-111111111111";
    const TAG = "22222222-bbbb-4bbb-8bbb-222222222222";
    mockApi.on("get", "/automations/rules/r1", {
      ...RULE,
      actions: [
        { kind: "create_todo", assignee: { kind: "user", user_id: USER } },
        { kind: "set_tags", mode: "add", tag_ids: [TAG] },
      ],
    });
    mockApi.on("get", "/users", [{ id: USER, display_name: "Ada", email: null }]);
    mockApi.on("get", "/tag-groups", [{ id: "g", name: "G", mode: "multi", tags: [{ id: TAG, name: "Critical" }] }]);
    renderEditor();
    await nameBox();
    await waitFor(() => expect(screen.getByTestId("automation-editor")).toHaveTextContent("Ada"));
    const gets = (path: string) => mockApi.callsOf("get", path).length;
    expect([gets("/users"), gets("/tag-groups")]).toEqual([1, 1]);
  });

  it("says the card type is gone, without a retry prompt, when its choices answer 404", async () => {
    mockApi.fail("get", /^\/automations\/vocabulary/, 404);
    renderEditor();
    expect(await screen.findByText("The card type of this rule does not exist.")).toBeInTheDocument();
    expect(screen.queryByText(/could not be loaded. Try again later/)).not.toBeInTheDocument();
  });

  it("still asks to try again later when its choices fail for any other reason", async () => {
    mockApi.fail("get", /^\/automations\/vocabulary/, 500);
    renderEditor();
    expect(await screen.findByText(/choices for this card type could not be loaded. Try again later/)).toBeInTheDocument();
  });

  it("is read-only without the manage permission", async () => {
    const hidden = { field: "name", op: "is", value: "x" };
    mockApi.on("get", "/automations/rules/r1", { ...RULE, conditions: { mode: "all", members: [hidden] } });
    const { user } = renderEditor(EDIT, "automations.view");
    const name = await nameBox();
    expect(name).toBeDisabled();
    // The If step has rendered before anything is said about what it lacks.
    expect(await screen.findByRole("group", { name: "Conditions" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Turn on" })).toBeNull();
    expect(screen.getByRole("combobox", { name: "About" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.queryByRole("button", { name: "Add condition" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Remove condition" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "More options" }));
    expect(screen.getByRole("textbox", { name: "Description" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Act once per card" })).toBeDisabled();
    expect(screen.getByRole("switch", { name: "Check again every night" })).toBeDisabled();
  });

  it("titles the page by what it does", async () => {
    const { unmount } = renderEditor();
    expect(await screen.findByRole("heading", { level: 1, name: "Edit rule" })).toBeInTheDocument();
    unmount();
    renderEditor("/admin/automations/rules/new");
    expect(await screen.findByRole("heading", { level: 1, name: "New rule" })).toBeInTheDocument();
  });

  it("keeps the problems of the parts it did not touch when something else is edited", async () => {
    mockApi.on("get", "/automations/rules/r1", {
      ...RULE,
      problems: [
        { code: "cron_invalid", path: "trigger.cron", params: {} },
        { code: "name_too_long", path: "name", params: { max: 100 } },
      ],
    });
    const { user } = renderEditor();
    expect(await screen.findByText("2 things to fix")).toBeInTheDocument();
    await user.type(await nameBox(), "!");
    expect(await screen.findByText("1 thing to fix")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "The schedule is not valid." })).toBeInTheDocument();
  });

  it("sends the conditions as field, comparison and value only", async () => {
    const row = { field: "name", op: "is", value: "a" };
    mockApi.on("get", "/automations/rules/r1", { ...RULE, conditions: { mode: "all", members: [row] } });
    mockApi.on("put", "/automations/rules/r1", (_p, body) => ({ ...RULE, ...(body as object) }));
    const { user } = renderEditor();
    await user.type(await screen.findByRole("textbox", { name: "Value" }), "b");
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByText("The rule was saved.");
    const sent = mockApi.callsOf("put", "/automations/rules/r1")[0].body as { conditions: { members: object[] } };
    expect(sent.conditions.members).toEqual([{ field: "name", op: "is", value: "ab" }]);
    expect(Object.keys(sent.conditions.members[0]).sort()).toEqual(["field", "op", "value"]);
  });

  it("opens More options and focuses the field a folded problem names", async () => {
    mockApi.on("get", "/automations/rules/r1", {
      ...RULE,
      problems: [{ code: "name_too_long", path: "description", params: { max: 5 } }],
    });
    const { user } = renderEditor();
    expect(screen.queryByRole("textbox", { name: "Description" })).toBeNull();
    await user.click(await screen.findByRole("button", { name: "The name is longer than 5 characters." }));
    expect(await screen.findByRole("textbox", { name: "Description" })).toHaveFocus();
  });

  it("falls back to the page heading for a problem nothing on the page answers to", async () => {
    mockApi.on("get", "/automations/rules/r1", {
      ...RULE,
      problems: [{ code: "rule_not_object", path: "nowhere.at.all", params: {} }],
    });
    const { user } = renderEditor();
    await user.click(await screen.findByRole("button", { name: "The rule is not written correctly." }));
    expect(screen.getByRole("heading", { level: 1 })).toHaveFocus();
  });

  it("points a refused save at the list instead of repeating the server's words", async () => {
    mockApi.fail("put", "/automations/rules/r1", 422, {
      problems: [
        { code: "cron_invalid", path: "trigger.cron", params: {} },
        { code: "name_required", path: "name", params: {} },
      ],
    });
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("The rule was not saved: 2 things to fix.")).toBeInTheDocument();
  });

  it.each([
    ["a bare list", [{ code: "cron_invalid", path: "trigger.cron", params: {} }]],
    ["a doubly nested one", { detail: { problems: [{ code: "cron_invalid", path: "trigger.cron", params: {} }] } }],
    ["a text", "boom"],
  ])("lists no problems for %s", async (_label, detail) => {
    mockApi.fail("put", "/automations/rules/r1", 422, detail);
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    await user.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText(/Could not save the rule/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "The schedule is not valid." })).toBeNull();
  });

  it("shows a blank form on /new after a rule's page, and no other rule's draft under a new id", async () => {
    const { user } = renderEditor();
    expect(await nameBox()).toHaveValue("Application without an owner");
    await user.click(screen.getByRole("link", { name: "go-new" }));
    expect(await nameBox()).toHaveValue("");
    mockApi.on("get", "/automations/rules/r2", { ...RULE, id: "r2", name: "Second" });
    await user.click(screen.getByRole("link", { name: "go-r2" }));
    expect(await screen.findByRole("textbox", { name: "Rule name", hidden: false })).toHaveValue("Second");
  });

  it("keeps 'The rule was saved.' on screen across the move to the new rule's own page", async () => {
    mockApi.on("post", "/automations/rules", (_p, body) => ({ ...RULE, ...(body as object), id: "r1" }));
    const { user } = renderEditor("/admin/automations/rules/new");
    await user.type(await nameBox(), "My rule");
    await user.click(screen.getByRole("combobox", { name: "About" }));
    await user.click(screen.getByRole("option", { name: "Application" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(screen.getByRole("textbox", { name: "Rule name" })).toHaveValue("Application without an owner"));
    expect(screen.getByText("The rule was saved.")).toBeInTheDocument();
    // Shown once: a reload or a Back to this entry must not announce a save that did not just happen.
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("null"));
  });

  it("keeps the problems under the actions and the conditions when only the trigger changes", async () => {
    mockApi.on("get", "/automations/rules/r1", {
      ...RULE,
      problems: [
        { code: "action_param_required", path: "actions[0]", params: {} },
        { code: "cron_invalid", path: "trigger.cron", params: {} },
      ],
    });
    const { user } = renderEditor();
    expect(await screen.findByText("2 things to fix")).toBeInTheDocument();
    await user.click(await screen.findByRole("combobox", { name: "It starts" }));
    await user.click(screen.getByRole("option", { name: "When created" }));
    expect(await screen.findByText("1 thing to fix")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "An action is missing a value it needs." })).toBeInTheDocument();
  });

  it("asks before leaving with unsaved changes, and stays when declined", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    await user.click(screen.getByRole("link", { name: "leave" }));
    expect(confirm).toHaveBeenCalledWith("You have unsaved changes. Leave without saving?");
    expect(screen.queryByTestId("elsewhere")).toBeNull();

    confirm.mockReturnValue(true);
    await user.click(screen.getByRole("link", { name: "leave" }));
    expect(await screen.findByTestId("elsewhere")).toBeInTheDocument();
    confirm.mockRestore();
  });

  it("leaves without asking when nothing changed", async () => {
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    const { user } = renderEditor();
    await nameBox();
    await user.click(screen.getByRole("link", { name: "leave" }));
    expect(await screen.findByTestId("elsewhere")).toBeInTheDocument();
    expect(confirm).not.toHaveBeenCalled();
    confirm.mockRestore();
  });

  it("guards a browser reload while there are unsaved changes", async () => {
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    const event = new Event("beforeunload", { cancelable: true });
    window.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);
  });

  it("scrolls to the field a problem names and focuses it", async () => {
    const { user } = renderEditor("/admin/automations/rules/new");
    await nameBox();
    await user.click(await screen.findByRole("button", { name: "Give the rule a name." }));
    expect(screen.getByRole("textbox", { name: "Rule name" })).toHaveFocus();
    expect(scrollIntoView).toHaveBeenCalled();
  });

  it("turns a saved rule on and pauses it again", async () => {
    mockApi.on("post", "/automations/rules/r1/enabled", (_p, body) => ({
      ...RULE,
      enabled: (body as { enabled: boolean }).enabled,
    }));
    const { user } = renderEditor();
    await user.click(await screen.findByRole("button", { name: "Turn on" }));
    expect(await screen.findByText("On")).toBeInTheDocument();
    expect(mockApi.callsOf("post", "/automations/rules/r1/enabled")[0].body).toEqual({ enabled: true });
    await user.click(screen.getByRole("button", { name: "Pause" }));
    expect(await screen.findByText("Paused")).toBeInTheDocument();
    expect(mockApi.callsOf("post", "/automations/rules/r1/enabled")[1].body).toEqual({ enabled: false });
  });

  it("holds Turn on until the changes are saved", async () => {
    const { user } = renderEditor();
    await user.type(await nameBox(), "!");
    expect(screen.getByRole("button", { name: "Turn on" })).toBeDisabled();
  });

  describe("the Then step", () => {
    const archive = { kind: "archive_card", confirm: false, cascade_children: false };

    it("adds, fills in and reorders actions, and saves only the parameters of each", async () => {
      mockApi.on("put", "/automations/rules/r1", (_p, body) => ({ ...RULE, ...(body as object) }));
      const { user } = renderEditor();
      await user.click(await screen.findByRole("button", { name: "Add action" }));
      await user.click(screen.getByRole("menuitem", { name: "Archive the card" }));
      await user.click(screen.getByRole("checkbox", { name: "I confirm that this rule may archive cards" }));
      await user.click(screen.getByRole("button", { name: "Move action 2 up" }));
      expect(
        await screen.findByText("When a card of type Application is updated, in every case, then archive the card; stop here."),
      ).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Save" }));
      await screen.findByText("The rule was saved.");
      const sent = mockApi.callsOf("put", "/automations/rules/r1")[0].body as { actions: object[] };
      // Exactly what the server knows: no id or any other client-side key travels with an action.
      expect(sent.actions).toEqual([{ kind: "archive_card", confirm: true, cascade_children: false }, { kind: "stop" }]);
    });

    it("puts each server problem on its own action, and goes to its field from the list", async () => {
      mockApi.on("get", "/automations/rules/r1", {
        ...RULE,
        actions: [archive, archive],
        problems: [
          { code: "archive_confirm_required", path: "actions[0].confirm", params: {} },
          { code: "archive_confirm_required", path: "actions[1].confirm", params: {} },
        ],
      });
      const { user } = renderEditor();
      const second = await screen.findByRole("listitem", { name: "Action 2: Archive the card" });
      expect(within(second).getByText("Confirm that the rule may archive cards.")).toBeInTheDocument();
      await user.click(screen.getAllByRole("button", { name: "Confirm that the rule may archive cards." })[1]);
      expect(within(second).getByRole("checkbox", { name: "I confirm that this rule may archive cards" })).toHaveFocus();
    });

    it("clears only the problems of the action that was edited", async () => {
      mockApi.on("get", "/automations/rules/r1", {
        ...RULE,
        actions: [{ ...archive, confirm: true }, { ...archive, confirm: true }],
        problems: [
          { code: "action_param_required", path: "actions[0].confirm", params: {} },
          { code: "action_phase_invalid", path: "actions[1].phase", params: {} },
        ],
      });
      const { user } = renderEditor();
      const first = await screen.findByRole("listitem", { name: "Action 1: Archive the card" });
      expect(await screen.findByText("2 things to fix")).toBeInTheDocument();
      await user.click(within(first).getByRole("checkbox", { name: "Archive the child cards too" }));
      expect(await screen.findByText("1 thing to fix")).toBeInTheDocument();
      expect(screen.queryByText("An action is missing a value it needs.")).toBeNull();
      expect(screen.getAllByText("An action names a lifecycle phase that does not exist.").length).toBeGreaterThan(0);
    });

    it("keeps a hidden card's token as it came, names no card, and looks nothing up", async () => {
      const target = { kind: "card", hidden: "tok1" };
      mockApi.on("get", "/automations/rules/r1", { ...RULE, actions: [{ kind: "set_parent", target }] });
      mockApi.on("put", "/automations/rules/r1", (_p, body) => ({ ...RULE, ...(body as object) }));
      const { user } = renderEditor();
      expect((await screen.findAllByText("A card you cannot see")).length).toBeGreaterThan(0);
      await user.type(await nameBox(), "!");
      await user.click(screen.getByRole("button", { name: "Save" }));
      await screen.findByText("The rule was saved.");
      expect(mockApi.callsOf("put", "/automations/rules/r1")[0].body).toMatchObject({ actions: [{ kind: "set_parent", target }] });
      expect(mockApi.calls.some((c) => c.path.startsWith("/cards"))).toBe(false);
      expect(screen.queryByText(/tok1/)).toBeNull();
    });

    it("is read-only without the manage permission", async () => {
      mockApi.on("get", "/automations/rules/r1", { ...RULE, actions: [archive] });
      renderEditor(EDIT, "automations.view");
      expect(await screen.findByRole("checkbox", { name: "I confirm that this rule may archive cards" })).toBeDisabled();
      expect(screen.queryByRole("button", { name: "Add action" })).toBeNull();
    });
  });

  it("changes the rule's options under More options", async () => {
    mockApi.on("put", "/automations/rules/r1", (_p, body) => ({ ...RULE, ...(body as object) }));
    const { user } = renderEditor();
    await nameBox();
    await user.click(screen.getByRole("button", { name: "More options" }));
    await user.type(screen.getByRole("textbox", { name: "Description" }), "Why it exists");
    await user.click(screen.getByRole("switch", { name: "Act once per card" }));
    await user.click(screen.getByRole("switch", { name: "Check again every night" }));
    await user.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(mockApi.callsOf("put", "/automations/rules/r1")).toHaveLength(1));
    expect(mockApi.callsOf("put", "/automations/rules/r1")[0].body).toMatchObject({
      description: "Why it exists",
      options: { once_per_subject: false, reconcile: true },
    });
  });

  it("asks for a card type on a new rule that has none", async () => {
    renderEditor("/admin/automations/rules/new");
    expect(await screen.findByRole("button", { name: "Choose a card type." })).toBeInTheDocument();
  });

  it("caps the name at what the server accepts", async () => {
    renderEditor("/admin/automations/rules/new");
    expect(await nameBox()).toHaveAttribute("maxlength", "200");
  });

  it("caps the description at what the server accepts", async () => {
    const { user } = renderEditor();
    await nameBox();
    await user.click(screen.getByRole("button", { name: "More options" }));
    expect(screen.getByRole("textbox", { name: "Description" })).toHaveAttribute("maxlength", "4000");
  });
});

describe("RuleEditorPage: a rule about surveys", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("get", /^\/automations\/vocabulary/, surveyVocabularyFixture);
    mockApi.on("get", "/tag-groups", []);
    mockApi.on("get", "/users", []);
    mockApi.on("post", "/automations/rules", (_p, body) => ({ ...RULE, ...(body as object), id: "r9" }));
  });

  it("hides the two options and saves the subject", async () => {
    const { user } = renderEditor("/admin/automations/rules/new", "automations.view", "automations.manage", "surveys.manage");
    await user.type(await nameBox(), "Chase answers");
    await user.click(screen.getByRole("combobox", { name: "About" }));
    await user.click(screen.getByRole("option", { name: "Surveys" }));
    await user.click(screen.getByRole("button", { name: "More options" }));
    expect(screen.getByRole("textbox", { name: "Description" })).toBeInTheDocument();
    expect(screen.queryByRole("switch", { name: "Act once per card" })).toBeNull();
    expect(screen.queryByRole("switch", { name: "Check again every night" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Save" }));
    await screen.findByTestId("probe");
    expect(mockApi.callsOf("post", "/automations/rules")[0].body).toMatchObject({
      subject_type: "__surveys__",
      trigger: { kind: "schedule" },
    });
  });

  it("words the step hints for surveys, and for cards again on a card rule", async () => {
    const { user } = renderEditor("/admin/automations/rules/new", "automations.view", "automations.manage", "surveys.manage");
    await nameBox();
    const card = [
      "Choose the cards the rule watches and what starts it.",
      "Narrow it down. With no condition the rule applies to every card.",
      "What the rule does to the card.",
    ];
    const survey = [
      "Choose what the rule watches and what starts it.",
      "Narrow it down. With no condition the rule applies to every active survey.",
      "What the rule does about each survey.",
      "No condition: the rule applies to every active survey.",
    ];
    for (const text of card) expect(screen.getByText(text)).toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "About" }));
    await user.click(screen.getByRole("option", { name: "Surveys" }));
    for (const text of survey) expect(screen.getByText(text)).toBeInTheDocument();
    for (const text of card) expect(screen.queryByText(text)).toBeNull();
    expect(screen.queryByText("No condition: the rule applies to every card.")).toBeNull();
  });
});

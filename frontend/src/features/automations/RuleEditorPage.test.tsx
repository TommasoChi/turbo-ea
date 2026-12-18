import { screen, waitFor } from "@testing-library/react";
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
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith } from "@/test/render";
import type { AutomationRule } from "@/types";
import { vocabularyFixture } from "./vocabularyFixture";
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

const EDIT = "/admin/automations/rules/r1";

function renderEditor(route = EDIT, ...permissions: string[]) {
  const page = (
    <>
      <RuleEditorPage />
      <Link to="/elsewhere">leave</Link>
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
    await user.click(screen.getByRole("combobox", { name: "Card type" }));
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

  it("is read-only without the manage permission", async () => {
    renderEditor(EDIT, "automations.view");
    const name = await nameBox();
    expect(name).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Turn on" })).toBeNull();
    expect(screen.getByRole("combobox", { name: "Card type" })).toHaveAttribute("aria-disabled", "true");
    expect(screen.queryByRole("button", { name: "Add condition" })).toBeNull();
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

  it("offers a Test run it does not run yet", async () => {
    renderEditor();
    await nameBox();
    expect(screen.getByRole("button", { name: "Test run" })).toBeDisabled();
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
});

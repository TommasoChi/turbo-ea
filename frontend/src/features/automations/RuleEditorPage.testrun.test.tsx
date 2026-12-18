import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useLocation } from "react-router";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: [{ key: "Application", label: "Application", stakeholder_roles: [], subtypes: [], fields_schema: [] }],
    relationTypes: [],
    loading: false,
  }),
}));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith } from "@/test/render";
import type { AutomationRule } from "@/types";
import { jobFixture, resultFixture, startedFixture } from "./jobFixtures";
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
const STARTED = startedFixture();

function Where() {
  const { pathname, search } = useLocation();
  return <div data-testid="where">{pathname + search}</div>;
}

function renderEditor(route: string, ...permissions: string[]) {
  return renderWithProviders(
    <>
      <RuleEditorPage />
      <Where />
    </>,
    {
      route,
      routes: [{ path: "/admin/automations/rules/new" }, { path: "/admin/automations/rules/:id" }],
      user: userWith(...(permissions.length ? permissions : ["automations.view", "automations.manage"])),
    },
  );
}

const testButton = () => screen.findByRole("button", { name: "Test run" });
const doneJob = () => jobFixture({ state: "done", result: resultFixture({ counters: { cards_updated: 1 } }) });

describe("RuleEditorPage test run", () => {
  beforeEach(() => {
    mockApi.reset();
    Element.prototype.scrollIntoView = vi.fn();
    mockApi.on("get", "/automations/rules/r1", RULE);
    mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
    mockApi.on("get", "/tag-groups", []);
    mockApi.on("get", "/users", []);
    mockApi.on("post", "/automations/rules/r1/test-run", STARTED);
    mockApi.on("post", "/automations/rules/test-run", STARTED);
    mockApi.on("get", "/automations/jobs/j1", () => doneJob());
  });

  it("tests the stored rule when nothing was edited", async () => {
    const { user } = renderEditor("/admin/automations/rules/r1");
    await user.click(await testButton());
    const dialog = await screen.findByRole("dialog", { name: "Test run" });
    expect(await within(dialog).findByText("It would update 1 card.")).toBeInTheDocument();
    expect(mockApi.callsOf("post").map((c) => c.path)).toEqual(["/automations/rules/r1/test-run"]);
  });

  it("tests what is on the page, not what was saved, once the rule was edited", async () => {
    const { user } = renderEditor("/admin/automations/rules/r1");
    await user.type(await screen.findByRole("textbox", { name: "Rule name" }), "!");
    await user.click(await testButton());
    await screen.findByRole("dialog", { name: "Test run" });
    const [call] = mockApi.callsOf("post");
    expect(call.path).toBe("/automations/rules/test-run");
    expect(call.body).toMatchObject({ name: "Application without an owner!", rule_id: "r1" });
  });

  it("words a cost field the caller may not see when the draft's test run is refused", async () => {
    mockApi.fail("post", "/automations/rules/test-run", 422, { problems: [{ code: "cost_view_required", path: "actions[0]", params: {} }] });
    const { user } = renderEditor("/admin/automations/rules/r1");
    await user.type(await screen.findByRole("textbox", { name: "Rule name" }), "!");
    await user.click(await testButton());
    const dialog = await screen.findByRole("dialog", { name: "Test run" });
    expect(await within(dialog).findByText(/not allowed to see costs/)).toBeInTheDocument();
  });

  it("tests a rule that was never saved without a rule id", async () => {
    const { user } = renderEditor("/admin/automations/rules/new");
    await user.click(await testButton());
    await screen.findByRole("dialog", { name: "Test run" });
    const [call] = mockApi.callsOf("post");
    expect(call.path).toBe("/automations/rules/test-run");
    expect(call.body).not.toHaveProperty("rule_id");
  });

  it("opens the test run once for ?test=1 and takes the parameter off the URL", async () => {
    renderEditor("/admin/automations/rules/r1?test=1");
    const dialog = await screen.findByRole("dialog", { name: "Test run" });
    await within(dialog).findByText("It would update 1 card.");
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/admin/automations/rules/r1"));
    expect(mockApi.callsOf("post")).toHaveLength(1);
  });

  it("does not open the test run for a rule the page could not load", async () => {
    mockApi.fail("get", "/automations/rules/r1", 500, "boom");
    renderEditor("/admin/automations/rules/r1?test=1");
    await screen.findByText("The rule could not be loaded.");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("closes the dialog and leaves the page as it was", async () => {
    const { user } = renderEditor("/admin/automations/rules/r1");
    await user.click(await testButton());
    const dialog = await screen.findByRole("dialog", { name: "Test run" });
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    expect(screen.getByRole("textbox", { name: "Rule name" })).toHaveValue("Application without an owner");
  });

  it("opens nothing and starts nothing for a reader who follows a ?test=1 link, and still drops the parameter", async () => {
    renderEditor("/admin/automations/rules/r1?test=1", "automations.view");
    await screen.findByRole("textbox", { name: "Rule name" });
    await waitFor(() => expect(screen.getByTestId("where").textContent).toBe("/admin/automations/rules/r1"));
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    expect(mockApi.callsOf("post")).toHaveLength(0);
  });

  it("offers no Test run to a reader", async () => {
    renderEditor("/admin/automations/rules/r1", "automations.view");
    await screen.findByRole("textbox", { name: "Rule name" });
    expect(screen.queryByRole("button", { name: "Test run" })).not.toBeInTheDocument();
  });
});

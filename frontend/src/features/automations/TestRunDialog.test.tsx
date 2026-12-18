import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders } from "@/test/render";
import { draftFromRule } from "./ruleModel";
import type { AutomationRule } from "@/types";
import { jobFixture, labelsFixture, resultFixture } from "./jobFixtures";
import TestRunDialog from "./TestRunDialog";

const RULE: AutomationRule = {
  id: "r1",
  name: "Rule",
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
const DRAFT = draftFromRule(RULE);
const STARTED = { job_id: "j1", rule_id: "r1", kind: "simulate", state: "running" };

const done = (result = resultFixture()) => jobFixture({ state: "done", result });

function renderDialog(props: { ruleId?: string; useDraft?: boolean; onClose?: () => void } = {}) {
  return renderWithProviders(
    <TestRunDialog
      draft={DRAFT}
      ruleId={"ruleId" in props ? props.ruleId : "r1"}
      useDraft={props.useDraft ?? false}
      labels={labelsFixture}
      onClose={props.onClose ?? (() => {})}
    />,
    { route: "/admin/automations/rules/r1" },
  );
}

describe("TestRunDialog", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("post", "/automations/rules/r1/test-run", STARTED);
    mockApi.on("get", "/automations/jobs/j1", () => done());
  });

  it("shows what the rule would do in counts first, then card by card, without a code or an id", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      done(
        resultFixture({
          counters: { cards_updated: 3, risks_created: 2 },
          reports: [
            {
              subject_id: "c1",
              subject_name: "Billing",
              fired: true,
              skipped_reason: null,
              actions: [
                { kind: "set_field", status: "would", code: "field_set", refs: [], params: { field: "criticality" } },
                { kind: "create_risk", status: "would", code: "risk_raised", refs: [], params: {} },
              ],
            },
            {
              subject_id: "c2",
              subject_name: "Payroll",
              fired: true,
              skipped_reason: null,
              actions: [
                { kind: "link_relation", status: "would", code: "relation_linked", refs: [{ id: "c9", name: "Ledger", type: "ITComponent" }], params: { relation_type: "uses" } },
              ],
            },
          ],
        }),
      ),
    );
    renderDialog();
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("It would update 3 cards and raise 2 risks.")).toBeInTheDocument();
    expect(within(dialog).getByText("Checked 40 cards, 5 matching the rule.")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Billing" })).toHaveAttribute("href", "/cards/c1");
    expect(within(dialog).getByText("Set Criticality")).toBeInTheDocument();
    expect(within(dialog).getByText("Raise a risk")).toBeInTheDocument();
    expect(within(dialog).getByText("Add the relation uses to")).toBeInTheDocument();
    expect(within(dialog).getByRole("link", { name: "Ledger" })).toHaveAttribute("href", "/cards/c9");
    expect(dialog.textContent).not.toMatch(/field_set|risk_raised|relation_linked|set_field|simulate/);
    expect(dialog.textContent).not.toContain("criticality");
  });

  it("joins three counts with commas and a last 'and'", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      done(resultFixture({ counters: { cards_updated: 3, risks_created: 2, todos_created: 1 } })),
    );
    renderDialog();
    expect(await screen.findByText("It would update 3 cards, create 1 to-do and raise 2 risks.")).toBeInTheDocument();
  });

  it("tests the saved rule as it is stored when nothing was edited", async () => {
    renderDialog();
    await screen.findByText("No card would change.");
    expect(mockApi.callsOf("post")).toEqual([{ method: "post", path: "/automations/rules/r1/test-run", body: undefined }]);
  });

  it("tests the draft, naming the saved rule it belongs to, when there are unsaved edits", async () => {
    mockApi.on("post", "/automations/rules/test-run", STARTED);
    renderDialog({ useDraft: true });
    await screen.findByText("No card would change.");
    const [call] = mockApi.callsOf("post");
    expect(call.path).toBe("/automations/rules/test-run");
    expect(call.body).toMatchObject({ name: "Rule", rule_id: "r1" });
  });

  it("tests a rule that was never saved without naming one", async () => {
    mockApi.on("post", "/automations/rules/test-run", STARTED);
    renderDialog({ ruleId: undefined, useDraft: true });
    await screen.findByText("No card would change.");
    expect(mockApi.callsOf("post")[0].body).not.toHaveProperty("rule_id");
  });

  it("shows how far the test is while it runs", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => jobFixture({ progress: { scanned: 12, total: 40 } }));
    renderDialog();
    expect(await screen.findByText("12 of 40 cards checked")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "30");
  });

  it("says when the cap of cards was reached", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => done(resultFixture({ scanned: 5000, truncated: true })));
    renderDialog();
    expect(await screen.findByText(/Only the first 5,000 cards were checked/)).toBeInTheDocument();
  });

  it("explains why a rule that looks at changes cannot be judged", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => done(resultFixture({ note: "change_conditions_need_a_live_update" })));
    renderDialog();
    expect(await screen.findByText(/cannot tell what changed/)).toBeInTheDocument();
  });

  it("words a card that would run into a problem, never its code", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      done(
        resultFixture({
          failed: 1,
          reports: [
            {
              subject_id: "c1",
              subject_name: "Billing",
              fired: true,
              skipped_reason: null,
              actions: [{ kind: "set_name", status: "failed", code: "name_empty", refs: [], params: {} }],
            },
            {
              subject_id: "c2",
              subject_name: "Payroll",
              fired: true,
              skipped_reason: null,
              actions: [{ kind: "set_name", status: "failed", code: "some_new_code", refs: [], params: {} }],
            },
          ],
        }),
      ),
    );
    renderDialog();
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Could not do it: the new name would be empty")).toBeInTheDocument();
    expect(within(dialog).getByText("Could not do it: the action was refused")).toBeInTheDocument();
    expect(within(dialog).getByText("1 card would run into a problem.")).toBeInTheDocument();
    expect(dialog.textContent).not.toMatch(/name_empty|some_new_code/);
  });

  it("offers to follow the run already going when the rule is busy", async () => {
    mockApi.fail("post", "/automations/rules/r1/test-run", 409, { error: "job_busy", job_id: "j9", job_kind: "simulate" });
    mockApi.on("get", "/automations/jobs/j9", () => done(resultFixture({ counters: { todos_created: 1 } })));
    const { user } = renderDialog();
    expect(await screen.findByText("A test run of this rule is already going.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Follow it" }));
    expect(await screen.findByText("It would create 1 to-do.")).toBeInTheDocument();
    expect(mockApi.callsOf("get", "/automations/jobs/j9")).toHaveLength(1);
  });

  it("says plainly that it lost track of the run, with no error", async () => {
    mockApi.fail("get", "/automations/jobs/j1", 404, "Job not found");
    renderDialog();
    expect(await screen.findByText(/Lost track of this run/)).toBeInTheDocument();
    expect(screen.queryByText("Job not found")).not.toBeInTheDocument();
  });

  it("lists in plain words what the server refused to test", async () => {
    mockApi.fail("post", "/automations/rules/r1/test-run", 422, {
      problems: [{ code: "actions_required", path: "actions", params: {} }],
    });
    renderDialog();
    expect(await screen.findByText("Add at least one action.")).toBeInTheDocument();
  });

  it("says a failed job failed", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => jobFixture({ state: "failed", error: "scan_failed" }));
    renderDialog();
    expect(await screen.findByText("The run stopped because of an error.")).toBeInTheDocument();
  });

  it("closes", async () => {
    const onClose = vi.fn();
    const { user } = renderDialog({ onClose });
    await screen.findByText("No card would change.");
    await user.click(screen.getByRole("button", { name: "Close" }));
    expect(onClose).toHaveBeenCalledTimes(1);
  });
});

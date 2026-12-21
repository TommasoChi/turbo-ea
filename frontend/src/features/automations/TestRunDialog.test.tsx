import { StrictMode, useState } from "react";
import { screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { ApiError } from "@/api/client";
import { mockApi } from "@/test/apiMock";
import { renderWithProviders } from "@/test/render";
import { draftFromRule } from "./ruleModel";
import type { AutomationActionOutcome, AutomationRule } from "@/types";
import { jobFixture, labelsFixture, resultFixture, startedFixture } from "./jobFixtures";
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
const STARTED = startedFixture();

const done = (result = resultFixture(), kind = "simulate") => jobFixture({ state: "done", result, kind });

const action = (over: Partial<AutomationActionOutcome>): AutomationActionOutcome => ({
  kind: "stop",
  status: "would",
  code: "stopped",
  refs: [],
  params: {},
  ...over,
});

/** A result with one matching card whose actions are `actions`. */
const oneCard = (...actions: AutomationActionOutcome[]) =>
  resultFixture({ reports: [{ subject_id: "c1", subject_name: "Billing", fired: true, skipped_reason: null, actions }] });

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
                action({ kind: "set_field", code: "field_set", params: { field: "criticality" } }),
                action({ kind: "create_risk", code: "risk_raised" }),
              ],
            },
            {
              subject_id: "c2",
              subject_name: "Payroll",
              fired: true,
              skipped_reason: null,
              actions: [
                action({
                  kind: "link_relation",
                  code: "relation_linked",
                  refs: [{ id: "c9", name: "Ledger", type: "ITComponent" }],
                  params: { relation_type: "uses" },
                }),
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
    const ledger = within(dialog).getByRole("link", { name: "Ledger" });
    expect(ledger).toHaveAttribute("href", "/cards/c9");
    expect(ledger.parentElement?.textContent).toBe("Add the relation uses to Ledger");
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

  it("sends a hidden card reference unchanged, next to the rule it belongs to", async () => {
    mockApi.on("post", "/automations/rules/test-run", STARTED);
    const hidden = { kind: "link_relation", relation_type: "uses", target: { kind: "card", hidden: "hidden:abc123" } };
    const draft = { ...DRAFT, actions: [hidden], conditions: { mode: "all" as const, members: [{ field: "parent_id", op: "is", value: "hidden:def456" }] } };
    renderWithProviders(<TestRunDialog draft={draft} ruleId="r1" useDraft labels={labelsFixture} onClose={() => {}} />, {
      route: "/admin/automations/rules/r1",
    });
    await screen.findByText("No card would change.");
    const sent = mockApi.callsOf("post")[0].body as { rule_id: string; actions: unknown[]; conditions: unknown };
    expect(sent.rule_id).toBe("r1");
    expect(sent.actions).toEqual([hidden]);
    expect(JSON.stringify(sent.conditions)).toContain("hidden:def456");
  });

  it("sends exactly one start under StrictMode, which runs every effect twice", async () => {
    renderWithProviders(
      <StrictMode>
        <TestRunDialog draft={DRAFT} ruleId="r1" useDraft={false} labels={labelsFixture} onClose={() => {}} />
      </StrictMode>,
      { route: "/admin/automations/rules/r1" },
    );
    await screen.findByText("No card would change.");
    expect(mockApi.callsOf("post")).toHaveLength(1);
  });

  it("shows how far the test is while it runs, and announces it", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => jobFixture({ progress: { scanned: 12, total: 40 } }));
    renderDialog();
    expect(await screen.findByText("12 of 40 cards checked")).toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "30");
    expect(screen.getByRole("status")).toHaveTextContent("12 of 40 cards checked");
  });

  it("announces the result in the same live region", async () => {
    renderDialog();
    await screen.findByText("No card would change.");
    expect(screen.getByRole("status")).toHaveTextContent("No card would change.");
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
              actions: [action({ kind: "set_name", status: "failed", code: "name_empty" })],
            },
            {
              subject_id: "c2",
              subject_name: "Payroll",
              fired: true,
              skipped_reason: null,
              actions: [action({ kind: "set_name", status: "failed", code: "some_new_code" })],
            },
            {
              subject_id: "c3",
              subject_name: "Ledger",
              fired: true,
              skipped_reason: null,
              actions: [
                action({ kind: "archive_card", status: "failed", code: "has_children" }),
                action({ kind: "link_relation", status: "failed", code: "invalid_relation_endpoints" }),
              ],
            },
          ],
        }),
      ),
    );
    renderDialog();
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Could not do it: the new name would be empty")).toBeInTheDocument();
    expect(within(dialog).getByText("Could not do it: the action was refused")).toBeInTheDocument();
    expect(within(dialog).getByText(/the card has child cards/)).toBeInTheDocument();
    expect(within(dialog).getByText(/does not connect these two kinds of card/)).toBeInTheDocument();
    expect(within(dialog).getByText("1 card would run into a problem.")).toBeInTheDocument();
    expect(dialog.textContent).not.toMatch(/name_empty|some_new_code|has_children|invalid_relation_endpoints/);
  });

  it("words a success code it has no sentence for as a plain line, never as a key", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => done(oneCard(action({ code: "tags_unchanged" }))));
    renderDialog();
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText("Act on the card")).toBeInTheDocument();
    expect(dialog.textContent).not.toMatch(/tags_unchanged|action\./);
  });

  describe("a sentence that names a card", () => {
    const ledger = { id: "c9", name: "Ledger", type: "ITComponent" };

    it("puts the card inside the sentence, as a link, for a parent and a related card", async () => {
      mockApi.on("get", "/automations/jobs/j1", () =>
        done(
          oneCard(
            action({ code: "parent_set", refs: [ledger] }),
            action({ code: "parent_unchanged", refs: [ledger] }),
            action({ code: "related_card_created", refs: [{ ...ledger, id: "" }] }),
          ),
        ),
      );
      renderDialog();
      expect(await screen.findByText("Set the parent to", { exact: false })).toBeInTheDocument();
      const lines = screen.getAllByText(/Ledger/).map((e) => (e.tagName === "A" ? e.parentElement : e)?.textContent);
      expect(lines).toEqual(["Set the parent to Ledger", "The parent is already Ledger", "Create the related card Ledger"]);
      expect(screen.getAllByRole("link", { name: "Ledger" })).toHaveLength(2);
    });

    it("says the related card already existed and was linked, as a link, or plainly when hidden", async () => {
      mockApi.on("get", "/automations/jobs/j1", () =>
        done(oneCard(action({ code: "related_card_exists", refs: [ledger] }), action({ code: "related_card_exists" }))),
      );
      renderDialog();
      expect(await screen.findByText("The related card already exists, so it is reused", { exact: false })).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Ledger" })).toBeInTheDocument();
      expect(screen.getByText("A related card already exists and is reused")).toBeInTheDocument();
    });

    it("says so, in whole sentences, when the card is one the reader cannot see", async () => {
      mockApi.on("get", "/automations/jobs/j1", () =>
        done(
          oneCard(
            action({ code: "relation_linked", params: { relation_type: "uses" } }),
            action({ code: "parent_set" }),
            action({ code: "parent_unchanged" }),
            action({ code: "related_card_created" }),
          ),
        ),
      );
      renderDialog();
      expect(await screen.findByText("Add the relation uses to a card you cannot see")).toBeInTheDocument();
      expect(screen.getByText("Set the parent to a card you cannot see")).toBeInTheDocument();
      expect(screen.getByText("The parent stays as it is")).toBeInTheDocument();
      expect(screen.getByText("Create a related card")).toBeInTheDocument();
    });

    it("names the risk or decision by its reference inside the sentence, when the result carries one", async () => {
      mockApi.on("get", "/automations/jobs/j1", () =>
        done(
          oneCard(
            action({ code: "risk_raised", params: { reference: "R-12" } }),
            action({ code: "risk_exists", params: { reference: "R-13" } }),
            action({ code: "risk_updated", params: { reference: "R-14" } }),
            action({ code: "decision_filed", params: { reference: "D-3" } }),
            action({ code: "decision_exists", params: { reference: "D-4" } }),
            action({ code: "decision_filed" }),
          ),
        ),
      );
      renderDialog();
      expect(await screen.findByText("Raise the risk R-12")).toBeInTheDocument();
      expect(screen.getByText("The risk R-13 was already raised for this card")).toBeInTheDocument();
      expect(screen.getByText("Update the risk R-14")).toBeInTheDocument();
      expect(screen.getByText("Draft the decision D-3")).toBeInTheDocument();
      expect(screen.getByText("The decision D-4 was already drafted for this card")).toBeInTheDocument();
      expect(screen.getByText("Draft a decision")).toBeInTheDocument();
    });
  });

  it("shows a label an admin defined as plain text, never as markup, and still links the card", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      done(
        oneCard(
          action({
            kind: "link_relation",
            code: "relation_linked",
            refs: [{ id: "c9", name: "Ledger", type: "ITComponent" }],
            params: { relation_type: "feeds" },
          }),
        ),
      ),
    );
    const labels = { ...labelsFixture, relationNames: { ...labelsFixture.relationNames, feeds: "feeds <b> & <strong>core</strong>" } };
    renderWithProviders(<TestRunDialog draft={DRAFT} ruleId="r1" useDraft={false} labels={labels} onClose={() => {}} />, {
      route: "/admin/automations/rules/r1",
    });
    const link = await screen.findByRole("link", { name: "Ledger" });
    expect(link.parentElement?.textContent).toBe("Add the relation feeds <b> & <strong>core</strong> to Ledger");
    expect(link.parentElement?.querySelector("strong, b")).toBeNull();
  });

  it("names the field of a value that is not a single value, in the failure and in the refused rule", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      done(oneCard(action({ kind: "set_field", status: "failed", code: "value_invalid", params: { field: "criticality" } }))),
    );
    renderDialog();
    expect(await screen.findByText("Could not do it: the value for Criticality must be a single value")).toBeInTheDocument();
  });

  it("names the field of a rule problem about its value", async () => {
    mockApi.fail("post", "/automations/rules/r1/test-run", 422, {
      problems: [{ code: "action_value_invalid", path: "actions[0].value", params: { field: "criticality" } }],
    });
    renderDialog();
    expect(await screen.findByText("The value set for Criticality must be a single value, not a list or a group.")).toBeInTheDocument();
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

  it("says someone else or the schedule is running the rule when the answer names no job, and offers nothing to follow", async () => {
    mockApi.fail("post", "/automations/rules/r1/test-run", 409, { error: "job_busy", job_id: null, job_kind: "run" });
    renderDialog();
    expect(await screen.findByText("Someone else or the schedule is running this rule already. Try again when it has finished.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Follow it" })).not.toBeInTheDocument();
    expect(mockApi.callsOf("get", /\/automations\/jobs\//)).toHaveLength(0);
  });

  it("words a followed real run as a run, whatever the dialog is, and links to its Activity", async () => {
    mockApi.fail("post", "/automations/rules/r1/test-run", 409, { error: "job_busy", job_id: "j9", job_kind: "run" });
    mockApi.on("get", "/automations/jobs/j9", () =>
      done(
        resultFixture({
          matched: 5,
          fired: 3,
          counters: { cards_updated: 2 },
          reports: [{ subject_id: "c1", subject_name: "Billing", fired: true, skipped_reason: null, actions: [action({ code: "field_set" })] }],
        }),
        "run",
      ),
    );
    const { user } = renderDialog();
    expect(await screen.findByText("This rule is running now.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Follow it" }));
    expect(await screen.findByText("It updated 2 cards.")).toBeInTheDocument();
    expect(screen.queryByText(/It would/)).not.toBeInTheDocument();
    expect(screen.queryByText("Card by card")).not.toBeInTheDocument();
    expect(screen.getByText("2 matching cards were skipped because the rule had already acted on them.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See what it did in Activity" })).toHaveAttribute(
      "href",
      "/admin/automations/activity?rule=r1",
    );
  });

  it("tells that a followed run is the one already going and may not include the latest edits", async () => {
    mockApi.fail("post", "/automations/rules/r1/test-run", 409, { error: "job_busy", job_id: "j9", job_kind: "simulate" });
    mockApi.on("get", "/automations/jobs/j9", () => done());
    const { user } = renderDialog();
    await user.click(await screen.findByRole("button", { name: "Follow it" }));
    expect(await screen.findByText(/the run that was already going.*latest changes to the rule/i)).toBeInTheDocument();
  });

  it("does not say so about a run this dialog started itself", async () => {
    renderDialog();
    await screen.findByText("No card would change.");
    expect(screen.queryByText(/already going/)).not.toBeInTheDocument();
  });

  it("says plainly that it lost track of the run, with no error and no pointer to Activity", async () => {
    mockApi.fail("get", "/automations/jobs/j1", 404, "Job not found");
    renderDialog();
    expect(await screen.findByText(/Lost track of this run/)).toBeInTheDocument();
    expect(screen.queryByText("Job not found")).not.toBeInTheDocument();
    expect(screen.queryByText(/Activity/)).not.toBeInTheDocument();
  });

  it("resumes the same job when asked to try again, without starting another", async () => {
    let polls = 0;
    mockApi.on("get", "/automations/jobs/j1", () => {
      if (++polls === 1) throw new ApiError("bad gateway", 502, null);
      return done(resultFixture({ counters: { cards_updated: 1 } }));
    });
    const { user } = renderDialog();
    expect(await screen.findByText("The progress of this run could not be read.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("It would update 1 card.")).toBeInTheDocument();
    expect(mockApi.callsOf("post")).toHaveLength(1);
    expect(mockApi.callsOf("get", "/automations/jobs/j1")).toHaveLength(2);
  });

  it("lists in plain words what the server refused to test, each problem once", async () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    mockApi.fail("post", "/automations/rules/r1/test-run", 422, {
      problems: [
        { code: "actions_required", path: "actions", params: {} },
        { code: "actions_required", path: "actions", params: {} },
        { code: "value_too_deep", path: "actions[0].value", params: { max: 6 } },
      ],
    });
    renderDialog();
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findAllByText("Add at least one action.")).toHaveLength(1);
    expect(within(dialog).getAllByRole("listitem")).toHaveLength(2);
    expect(within(dialog).getByText(/nested more than 6 levels/)).toBeInTheDocument();
    expect(spy.mock.calls.map((c) => String(c[0])).join("\n")).not.toMatch(/same key/);
    spy.mockRestore();
  });

  it("words a cost field the caller may not see when the test run is refused", async () => {
    mockApi.fail("post", "/automations/rules/r1/test-run", 422, {
      problems: [{ code: "cost_view_required", path: "actions[0]", params: {} }],
    });
    renderDialog();
    const dialog = await screen.findByRole("dialog");
    expect(await within(dialog).findByText(/not allowed to see costs/)).toBeInTheDocument();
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

  it("gives the focus back to the button that opened it", async () => {
    function Opener() {
      const [open, setOpen] = useState(false);
      return (
        <>
          <button type="button" onClick={() => setOpen(true)}>
            Open the test
          </button>
          {open && <TestRunDialog draft={DRAFT} ruleId="r1" useDraft={false} labels={labelsFixture} onClose={() => setOpen(false)} />}
        </>
      );
    }
    const { user } = renderWithProviders(<Opener />);
    const opener = screen.getByRole("button", { name: "Open the test" });
    await user.click(opener);
    const dialog = await screen.findByRole("dialog");
    await within(dialog).findByText("No card would change.");
    await user.click(within(dialog).getByRole("button", { name: "Close" }));
    await waitFor(() => expect(opener).toHaveFocus());
  });
});

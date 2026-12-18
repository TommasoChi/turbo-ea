import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import { mockApi } from "@/test/apiMock";
import { renderWithProviders } from "@/test/render";
import { jobFixture, resultFixture } from "./jobFixtures";
import RunNowDialog from "./RunNowDialog";

const STARTED = { job_id: "j1", rule_id: "r1", kind: "run", state: "running" };

function renderDialog(onClose = () => {}) {
  return renderWithProviders(<RunNowDialog ruleId="r1" ruleName="Owner check" onClose={onClose} />, {
    route: "/admin/automations",
  });
}

describe("RunNowDialog", () => {
  beforeEach(() => {
    mockApi.reset();
    mockApi.on("post", "/automations/rules/r1/run", STARTED);
    mockApi.on("get", "/automations/jobs/j1", () =>
      jobFixture({ kind: "run", state: "done", result: resultFixture({ counters: { cards_updated: 2, risks_created: 1 } }) }),
    );
  });

  it("says what will happen and starts nothing until asked", () => {
    renderDialog();
    expect(screen.getByText(/«Owner check» runs on every card it applies to/)).toBeInTheDocument();
    expect(mockApi.callsOf("post")).toHaveLength(0);
  });

  it("leaves out the cards it already acted on by default", async () => {
    const { user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Run now" }));
    await screen.findByText("It updated 2 cards and raised 1 risk.");
    expect(mockApi.callsOf("post")[0].body).toEqual({ again: false });
  });

  it("includes the cards it already acted on when asked, and links to Activity filtered on the rule", async () => {
    const { user } = renderDialog();
    await user.click(screen.getByRole("checkbox", { name: "Include cards it already acted on" }));
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText("It updated 2 cards and raised 1 risk.")).toBeInTheDocument();
    expect(mockApi.callsOf("post")[0].body).toEqual({ again: true });
    expect(screen.getByRole("link", { name: "See what it did in Activity" })).toHaveAttribute(
      "href",
      "/admin/automations/activity?rule=r1",
    );
  });

  it("shows the progress while it runs, and says how many cards it skipped", async () => {
    mockApi.on("get", "/automations/jobs/j1", () => jobFixture({ kind: "run", progress: { scanned: 5, total: 10 } }));
    const { user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText("5 of 10 cards checked")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run now" })).not.toBeInTheDocument();
  });

  it("counts the matching cards it skipped because it had already acted on them", async () => {
    mockApi.on("get", "/automations/jobs/j1", () =>
      jobFixture({ kind: "run", state: "done", result: resultFixture({ matched: 5, fired: 3, counters: { cards_updated: 3 } }) }),
    );
    const { user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText("2 matching cards were skipped because the rule had already acted on them.")).toBeInTheDocument();
  });

  it("says the rule is not allowed to assign roles when the server refuses with that problem", async () => {
    mockApi.fail("post", "/automations/rules/r1/run", 422, {
      problems: [{ code: "role_permission_required", path: "actions[0].kind", params: {} }],
    });
    const { user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText(/not allowed to set up an action that assigns or removes stakeholder roles/)).toBeInTheDocument();
  });

  it("asks to turn a paused rule on first", async () => {
    mockApi.fail("post", "/automations/rules/r1/run", 409, { error: "rule_paused" });
    const { user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText("Turn the rule on before running it.")).toBeInTheDocument();
  });

  it("offers to follow the run already going", async () => {
    mockApi.fail("post", "/automations/rules/r1/run", 409, { error: "job_busy", job_id: "j9", job_kind: "run" });
    mockApi.on("get", "/automations/jobs/j9", () => jobFixture({ job_id: "j9", kind: "run", state: "done", result: resultFixture() }));
    const { user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText("This rule is running now.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Follow it" }));
    expect(await screen.findByText("No card was changed.")).toBeInTheDocument();
  });

  it("says plainly that a person may not run rules", async () => {
    mockApi.fail("post", "/automations/rules/r1/run", 403, "Forbidden");
    const { user } = renderDialog();
    await user.click(screen.getByRole("button", { name: "Run now" }));
    expect(await screen.findByText("You are not allowed to do this.")).toBeInTheDocument();
  });

  it("closes without running", async () => {
    const onClose = vi.fn();
    const { user } = renderDialog(onClose);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(onClose).toHaveBeenCalledTimes(1);
    expect(mockApi.callsOf("post")).toHaveLength(0);
  });
});

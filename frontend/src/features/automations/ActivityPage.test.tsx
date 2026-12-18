import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("ag-grid-react", () => import("@/test/agGridStub").then((m) => m.agGridReactModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({ types: [], relationTypes: [], loading: false }),
}));
vi.mock("@/hooks/useDateFormat", () => ({
  useDateFormat: () => ({ formatDate: (d: string) => d, formatDateTime: (d: string) => `at ${d}` }),
}));
vi.mock("@/features/admin/AuditLogBatchDrawer", () => ({
  default: ({ batch }: { batch: { id: string } | null }) => (batch ? <div>Batch drawer {batch.id}</div> : null),
}));
import { gridStub } from "@/test/agGridStub";
import { expectDisplayTextContract } from "@/test/displayTextContract";
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith, wrapWithProviders } from "@/test/render";
import type { AutomationRule, AutomationRun } from "@/types";

import ActivityPage from "./ActivityPage";
import { runFixture } from "./jobFixtures";
import { vocabularyFixture } from "./vocabularyFixture";

const RULE = { id: "r1", name: "Owner check", subject_type: "Application" } as AutomationRule;
const ARCHIVE = { kind: "archive_card", status: "done", code: "card_archived", refs: [], params: {} };
const RUNS: AutomationRun[] = [
  runFixture({
    id: "run1",
    batch_id: "b1",
    summary: {
      actions: [
        { kind: "set_field", status: "done", code: "field_set", refs: [], params: { field: "criticality" } },
        ARCHIVE,
      ],
    },
  }),
  runFixture({ id: "run2", state: "failed", trigger_kind: "schedule", error: "not_found", subject_id: null, subject_name: null }),
];

let runsReply: () => AutomationRun[];
const runPaths = () => mockApi.callsOf("get", /^\/automations\/runs/).map((c) => c.path);

function renderPage(route = "/admin/automations/activity", permissions: string[] = ["automations.view"]) {
  return renderWithProviders(<ActivityPage />, {
    route,
    user: userWith(...permissions),
    routes: [
      { path: "/admin/automations/activity" },
      { path: "/admin/automations/rules/:id", element: <div>Rule editor</div> },
      { path: "/cards/:id", element: <div>Card page</div> },
    ],
  });
}

const rowOf = (id: string) => (gridStub.rows() as AutomationRun[]).find((r) => r.id === id)!;
const cell = (colId: string, row: AutomationRun) => {
  const def = gridStub.colDef(colId);
  const value = def.field ? (row as unknown as Record<string, unknown>)[def.field] : undefined;
  return render(wrapWithProviders(<div>{def.cellRenderer({ data: row, value, colDef: def })}</div>));
};

beforeEach(() => {
  localStorage.clear();
  gridStub.reset();
  mockApi.reset();
  runsReply = () => RUNS;
  mockApi.on("get", /^\/automations\/runs/, () => runsReply());
  mockApi.on("get", "/automations/rules", [RULE]);
  mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
});

describe("ActivityPage", () => {
  it("lists the runs with words for what started them, how they ended and what they did", async () => {
    renderPage();
    await waitFor(() => expect(screen.getByTestId("ag-grid")).toHaveAttribute("data-row-count", "2"));
    await waitFor(() =>
      expect(gridStub.cellValue("summary", rowOf("run1"), { formatted: true })).toBe("Set a field; Archive the card"),
    );
    const first = rowOf("run1");
    expect(gridStub.cellValue("started", first, { formatted: true })).toBe("at 2026-12-01T10:00:00Z");
    expect(gridStub.cellValue("rule", first, { formatted: true })).toBe("Owner check");
    expect(gridStub.cellValue("trigger", first, { formatted: true })).toBe("When updated");
    expect(gridStub.cellValue("state", first, { formatted: true })).toBe("Done");
    const failed = rowOf("run2");
    expect(gridStub.cellValue("trigger", failed, { formatted: true })).toBe("On a schedule");
    expect(gridStub.cellValue("state", failed, { formatted: true })).toBe("Failed");
    expect(gridStub.cellValue("summary", failed, { formatted: true })).toBe("Could not do it: a card or person it needs no longer exists");
  });

  it("names a card in a link only when the run carries one", async () => {
    renderPage();
    await screen.findByTestId("ag-grid");
    cell("card", rowOf("run1"));
    expect(screen.getByRole("link", { name: "CRM" })).toHaveAttribute("href", "/cards/c1");
    cleanup();
    expect(cell("card", rowOf("run2")).container).toHaveTextContent("");
  });

  it("asks for the filters in the address, shows each as a chip and drops one for good when it is removed", async () => {
    const { user } = renderPage("/admin/automations/activity?rule=r1&state=failed&card=c1");
    const chip = await screen.findByRole("button", { name: "Outcome: Failed" });
    expect(screen.getByRole("button", { name: "Rule: Owner check" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Card: CRM" })).toBeInTheDocument();
    expect(runPaths().at(-1)).toBe("/automations/runs?limit=200&rule_id=r1&state=failed&subject_id=c1");
    chip.focus();
    await user.keyboard("{Delete}");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Outcome: Failed" })).not.toBeInTheDocument());
    await waitFor(() => expect(runPaths().at(-1)).toBe("/automations/runs?limit=200&rule_id=r1&subject_id=c1"));
  });

  it("ignores an outcome it does not know", async () => {
    renderPage("/admin/automations/activity?state=bogus");
    await screen.findByTestId("ag-grid");
    expect(runPaths().at(-1)).toBe("/automations/runs?limit=200");
  });

  it("opens the details of a run from its menu with the keyboard", async () => {
    const { user } = renderPage();
    await screen.findByTestId("ag-grid");
    cell("menu", rowOf("run1"));
    const button = screen.getByRole("button", { name: "Row actions" });
    button.focus();
    await user.keyboard("{Enter}");
    expect(screen.getAllByRole("menuitem").map((i) => i.textContent)).toEqual(["Open details", "Open card", "Open rule"]);
    await user.keyboard("{Enter}");
    const dialog = await screen.findByRole("dialog");
    expect(within(dialog).getByText("Archive the card")).toBeInTheDocument();
  });

  it("goes to the rule from the menu, and offers no card for a run without one", async () => {
    const { user } = renderPage();
    await screen.findByTestId("ag-grid");
    cell("menu", rowOf("run2"));
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    expect(screen.queryByRole("menuitem", { name: "Open card" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("menuitem", { name: "Open rule" }));
    expect(await screen.findByText("Rule editor")).toBeInTheDocument();
  });

  it("offers no Audit Log column without the permission", async () => {
    renderPage();
    await screen.findByTestId("ag-grid");
    expect(gridStub.colDef("audit")).toBeUndefined();
  });

  it("opens the batch of a run in the Audit Log for a holder of admin.events", async () => {
    mockApi.on("get", "/mutation-batches/b1", { id: "b1" });
    const { user } = renderPage("/admin/automations/activity", ["automations.view", "admin.events"]);
    await screen.findByTestId("ag-grid");
    expect(gridStub.cellValue("audit", rowOf("run1"), { formatted: true })).toBe("Audit Log");
    expect(gridStub.cellValue("audit", rowOf("run2"), { formatted: true })).toBe("");
    cell("audit", rowOf("run1"));
    await user.click(screen.getByRole("button", { name: "Audit Log" }));
    expect(await screen.findByText("Batch drawer b1")).toBeInTheDocument();
  });

  it("says so when the Audit Log no longer holds the batch", async () => {
    mockApi.fail("get", "/mutation-batches/b1", 404);
    const { user } = renderPage("/admin/automations/activity", ["automations.view", "admin.events"]);
    await screen.findByTestId("ag-grid");
    cell("audit", rowOf("run1"));
    await user.click(screen.getByRole("button", { name: "Audit Log" }));
    expect(await screen.findByText("The Audit Log no longer holds this change.")).toBeInTheDocument();
  });

  it("says the activity could not be loaded and asks again on request", async () => {
    mockApi.fail("get", /^\/automations\/runs/, 500);
    const { user } = renderPage();
    expect(await screen.findByText("The activity could not be loaded.")).toBeInTheDocument();
    mockApi.on("get", /^\/automations\/runs/, RUNS);
    await user.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByTestId("ag-grid")).toHaveAttribute("data-row-count", "2"));
  });

  it("explains an empty log, and an empty filter result differently", async () => {
    runsReply = () => [];
    renderPage();
    expect(await screen.findByText(/Nothing has run yet/)).toBeInTheDocument();
    cleanup();
    renderPage("/admin/automations/activity?state=failed");
    expect(await screen.findByText("No run matches these filters.")).toBeInTheDocument();
  });

  it("says when only the latest runs are shown", async () => {
    runsReply = () => Array.from({ length: 200 }, (_, i) => runFixture({ id: `x${i}` }));
    renderPage();
    expect(await screen.findByText(/Showing the latest 200 runs/)).toBeInTheDocument();
  });

  it("filters and sorts on the text its cells show", async () => {
    renderPage("/admin/automations/activity", ["automations.view", "admin.events"]);
    await waitFor(() => expect(screen.getByTestId("ag-grid")).toHaveAttribute("data-row-count", "2"));
    await waitFor(() => expect(gridStub.cellValue("summary", rowOf("run1"), { formatted: true })).toContain("Archive"));
    expectDisplayTextContract(gridStub.colDefs(), gridStub.rows());
  });
});

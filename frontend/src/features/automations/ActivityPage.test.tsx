import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { useLocation, useNavigate } from "react-router";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("ag-grid-react", () => import("@/test/agGridStub").then((m) => m.agGridReactModule()));
vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({ types: [], relationTypes: [], loading: false }),
}));
vi.mock("@/hooks/useDateFormat", () => ({
  useDateFormat: () => ({ formatDate: (d: string) => d, formatDateTime: (d: string) => `at ${d}` }),
}));
const labelTypes = vi.hoisted(() => [] as string[]);
vi.mock("./useSentenceNames", async (original) => {
  const real = await original<typeof import("./useSentenceNames")>();
  return {
    ...real,
    useSentenceLabels: () => {
      const labels = real.useSentenceLabels();
      return {
        ...labels,
        labelsFor: (...args: Parameters<typeof labels.labelsFor>) => {
          labelTypes.push(args[0]);
          return labels.labelsFor(...args);
        },
      };
    },
  };
});
vi.mock("@/features/admin/AuditLogBatchDrawer", () => ({
  default: ({ batch }: { batch: { id: string } | null }) => (batch ? <div>Batch drawer {batch.id}</div> : null),
}));
import { gridStub } from "@/test/agGridStub";
import { expectDisplayTextContract } from "@/test/displayTextContract";
import { mockApi } from "@/test/apiMock";
import { renderWithProviders, userWith, wrapWithProviders } from "@/test/render";
import type { AutomationRule, AutomationRun } from "@/types";

import ActivityPage from "./ActivityPage";
import { CARD_ID, RULE_ID, runFixture } from "./jobFixtures";
import { vocabularyFixture } from "./vocabularyFixture";

const BATCH_B2 = "22222222-2222-4222-8222-222222222222";
const RULE = { id: RULE_ID, name: "Owner check", subject_type: "Application" } as AutomationRule;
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

const Where = () => {
  const navigate = useNavigate();
  return (
    <div>
      <div data-testid="where">{useLocation().search}</div>
      <button type="button" onClick={() => navigate("?state=failed")}>
        go to failed
      </button>
    </div>
  );
};

function renderPage(route = "/admin/automations/activity", permissions: string[] = ["automations.view"]) {
  return renderWithProviders(
    <>
      <ActivityPage />
      <Where />
    </>,
    {
    route,
      user: userWith(...permissions),
      routes: [
        { path: "/admin/automations/activity" },
        { path: "/admin/automations/rules/:id", element: <div>Rule editor</div> },
        { path: "/cards/:id", element: <div>Card page</div> },
      ],
    },
  );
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
    expect(screen.getByRole("link", { name: "CRM" })).toHaveAttribute("href", `/cards/${CARD_ID}`);
    cleanup();
    const empty = cell("card", rowOf("run2"));
    expect(empty.queryByRole("link")).toBeNull();
    expect(empty.container.firstElementChild).toBeEmptyDOMElement();
  });

  it("asks for the filters in the address, shows each as a chip and drops one for good when it is removed", async () => {
    const { user } = renderPage(`/admin/automations/activity?rule=${RULE_ID}&state=failed&card=${CARD_ID}`);
    const chip = await screen.findByRole("button", { name: "Outcome: Failed" });
    expect(await screen.findByRole("button", { name: "Rule: Owner check" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Card: CRM" })).toBeInTheDocument();
    expect(runPaths().at(-1)).toBe(`/automations/runs?limit=200&rule_id=${RULE_ID}&state=failed&subject_id=${CARD_ID}`);
    chip.focus();
    await user.keyboard("{Delete}");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Outcome: Failed" })).not.toBeInTheDocument());
    await waitFor(() => expect(runPaths().at(-1)).toBe(`/automations/runs?limit=200&rule_id=${RULE_ID}&subject_id=${CARD_ID}`));
  });

  it("picks a rule and an outcome from the lists, and takes each off with its All entry", async () => {
    const { user } = renderPage();
    await screen.findByTestId("ag-grid");
    await user.click(screen.getByRole("combobox", { name: "Rule" }));
    await user.click(await screen.findByRole("option", { name: "Owner check" }));
    await user.click(screen.getByRole("combobox", { name: "Outcome" }));
    await user.click(await screen.findByRole("option", { name: "Failed" }));
    await waitFor(() =>
      expect(screen.getByTestId("where")).toHaveTextContent(`?rule=${RULE_ID}&state=failed`),
    );
    await waitFor(() => expect(runPaths().at(-1)).toBe(`/automations/runs?limit=200&rule_id=${RULE_ID}&state=failed`));
    expect(await screen.findByRole("button", { name: "Rule: Owner check" })).toBeInTheDocument();
    await user.click(screen.getByRole("combobox", { name: "Outcome" }));
    await user.click(await screen.findByRole("option", { name: "All outcomes" }));
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(`?rule=${RULE_ID}`));
    expect(screen.getByTestId("where")).not.toHaveTextContent("state");
    await waitFor(() => expect(runPaths().at(-1)).toBe(`/automations/runs?limit=200&rule_id=${RULE_ID}`));
    await user.click(screen.getByRole("combobox", { name: "Rule" }));
    await user.click(await screen.findByRole("option", { name: "All rules" }));
    await waitFor(() => expect(screen.getByTestId("where")).toBeEmptyDOMElement());
    await waitFor(() => expect(runPaths().at(-1)).toBe("/automations/runs?limit=200"));
  });

  it("ignores an outcome it does not know", async () => {
    renderPage("/admin/automations/activity?state=bogus");
    await screen.findByTestId("ag-grid");
    expect(runPaths().at(-1)).toBe("/automations/runs?limit=200");
  });

  it("drops a rule or card in the address that is not an id, from the address and the request", async () => {
    renderPage("/admin/automations/activity?rule=nope&card=x&state=failed");
    await screen.findByTestId("ag-grid");
    await waitFor(() => expect(screen.getByTestId("where")).toHaveTextContent(/^\?state=failed$/));
    expect(runPaths().every((p) => !p.includes("nope") && !p.includes("subject_id"))).toBe(true);
    expect(screen.queryByRole("button", { name: /^Rule:/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /^Card:/ })).not.toBeInTheDocument();
  });

  it("does not call a chosen rule gone while the rules are still loading, and says when they failed", async () => {
    const unknown = "44444444-4444-4444-8444-444444444444";
    let release: (v: AutomationRule[]) => void = () => {};
    mockApi.on("get", "/automations/rules", () => new Promise<AutomationRule[]>((r) => (release = r)));
    renderPage(`/admin/automations/activity?rule=${unknown}`);
    const pending = await screen.findByRole("button", { name: "Rule: the chosen rule" });
    expect(pending).toBeInTheDocument();
    release([RULE]);
    expect(await screen.findByRole("button", { name: "Rule: a rule that no longer exists" })).toBeInTheDocument();
    cleanup();
    mockApi.fail("get", "/automations/rules", 500);
    renderPage(`/admin/automations/activity?rule=${unknown}`);
    expect(await screen.findByRole("alert")).toHaveTextContent("The rules could not be loaded.");
    expect(screen.getByRole("button", { name: "Rule: the chosen rule" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Rule" })).toHaveAttribute("aria-disabled", "true");
  });

  it("shows only the last Audit Log batch asked for when two answers arrive out of order", async () => {
    runsReply = () => [RUNS[0], runFixture({ id: "run3", batch_id: BATCH_B2 })];
    const late: Record<string, (v: unknown) => void> = {};
    mockApi.on("get", "/mutation-batches/b1", () => new Promise((r) => (late.b1 = r)));
    mockApi.on("get", `/mutation-batches/${BATCH_B2}`, () => new Promise((r) => (late.b2 = r)));
    const { user } = renderPage("/admin/automations/activity", ["automations.view", "admin.events"]);
    await waitFor(() => expect(screen.getByTestId("ag-grid")).toHaveAttribute("data-row-count", "2"));
    cell("audit", rowOf("run1"));
    cell("audit", rowOf("run3"));
    const [first, second] = screen.getAllByRole("button", { name: "Audit Log" });
    await user.click(first);
    await user.click(second);
    await waitFor(() => expect(late.b1 && late.b2).toBeTruthy());
    late.b2({ id: BATCH_B2 });
    expect(await screen.findByText(`Batch drawer ${BATCH_B2}`)).toBeInTheDocument();
    late.b1({ id: "b1" });
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByText("Batch drawer b1")).not.toBeInTheDocument();
    expect(screen.getByText(`Batch drawer ${BATCH_B2}`)).toBeInTheDocument();
  });

  it("keeps a frozen column from a previous visit and ignores one it does not know", async () => {
    localStorage.setItem("turboea.automations.activity.prefs", JSON.stringify({ frozen: ["rule", "bogus"], order: [] }));
    renderPage();
    await screen.findByTestId("ag-grid");
    expect(gridStub.colDef("rule").pinned).toBe("left");
    expect(gridStub.colDefs().filter((c: { pinned?: string }) => c.pinned)).toHaveLength(1);
    // Saved back without the id nobody knows; deleting the filter in `known()` or the save fails this.
    await waitFor(() =>
      expect(JSON.parse(localStorage.getItem("turboea.automations.activity.prefs") ?? "null").frozen).toEqual(["rule"]),
    );
  });

  it("keeps a resized rule column alongside the existing freeze and order after reload", async () => {
    const key = "turboea.automations.activity.prefs";
    localStorage.setItem(key, JSON.stringify({ frozen: ["rule"], order: ["rule", "started"] }));
    const { unmount } = renderPage();
    await screen.findByTestId("ag-grid");

    act(() => {
      gridStub.fire("columnResized", {
        source: "uiColumnResized",
        finished: true,
        columns: [{ getColId: () => "rule", getActualWidth: () => 315 }],
      });
    });
    expect(gridStub.colDef("rule")).toMatchObject({ width: 315, flex: null });
    unmount();

    renderPage();
    await screen.findByTestId("ag-grid");
    expect(gridStub.colDefs()[0]).toMatchObject({ colId: "rule", pinned: "left", width: 315, flex: null });
    expect(gridStub.colDef("card").flex).toBe(1);
  });

  it("ignores invalid widths and only applies a saved Audit Log width when permitted", async () => {
    localStorage.setItem(
      "turboea.automations.activity.prefs",
      JSON.stringify({ columnWidths: { card: -1, audit: 210 } }),
    );
    const { unmount } = renderPage();
    await screen.findByTestId("ag-grid");
    expect(gridStub.colDef("card").flex).toBe(1);
    expect(gridStub.colDef("audit")).toBeUndefined();
    unmount();

    renderPage("/admin/automations/activity", ["automations.view", "admin.events"]);
    await screen.findByTestId("ag-grid");
    expect(gridStub.colDef("audit").width).toBe(210);
  });

  it("still shows the grid when the saved column choices are unreadable", async () => {
    localStorage.setItem("turboea.automations.activity.prefs", "{not json");
    renderPage();
    expect(await screen.findByTestId("ag-grid")).toBeInTheDocument();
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

  it("offers the card and the rule as real links", async () => {
    const { user } = renderPage();
    await screen.findByTestId("ag-grid");
    cell("menu", rowOf("run1"));
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    expect(screen.getByRole("menuitem", { name: "Open card" })).toHaveAttribute("href", `/cards/${CARD_ID}`);
    expect(screen.getByRole("menuitem", { name: "Open rule" })).toHaveAttribute("href", `/admin/automations/rules/${RULE_ID}`);
  });

  it("offers no card for a run without one", async () => {
    const { user } = renderPage();
    await screen.findByTestId("ag-grid");
    cell("menu", rowOf("run2"));
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    expect(screen.queryByRole("menuitem", { name: "Open card" })).not.toBeInTheDocument();
    expect(screen.getByRole("menuitem", { name: "Open rule" })).toBeInTheDocument();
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

  it("says the Audit Log entry could not be loaded, not that it is gone, when the request failed", async () => {
    mockApi.fail("get", "/mutation-batches/b1", 500);
    const { user } = renderPage("/admin/automations/activity", ["automations.view", "admin.events"]);
    await screen.findByTestId("ag-grid");
    cell("audit", rowOf("run1"));
    await user.click(screen.getByRole("button", { name: "Audit Log" }));
    expect(await screen.findByText("The Audit Log entry could not be loaded.")).toBeInTheDocument();
    expect(screen.queryByText("The Audit Log no longer holds this change.")).not.toBeInTheDocument();
  });

  it("words an open run with the labels of its own card type after the list is refreshed without it", async () => {
    const { user } = renderPage();
    await screen.findByTestId("ag-grid");
    cell("menu", rowOf("run1"));
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    await user.click(screen.getByRole("menuitem", { name: "Open details" }));
    await screen.findByRole("dialog");
    runsReply = () => [];
    labelTypes.length = 0;
    fireEvent.click(screen.getByRole("button", { name: "go to failed", hidden: true }));
    await waitFor(() => expect(runPaths().at(-1)).toBe("/automations/runs?limit=200&state=failed"));
    await waitFor(() => expect(screen.queryByTestId("ag-grid")).not.toBeInTheDocument());
    expect(labelTypes.at(-1)).toBe("Application");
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

describe("ActivityPage: rows about surveys", () => {
  const SURVEY_ID = "55555555-5555-4555-8555-555555555555";
  const about = runFixture({
    id: "s1",
    subject_type: "__surveys__",
    subject_id: SURVEY_ID,
    subject_name: "Q1 refresh",
    trigger_kind: "schedule",
    summary: { actions: [{ kind: "remind_survey", status: "done", code: "survey_reminder_added", refs: [], params: {} }] },
  });
  const sent = runFixture({
    id: "s2",
    subject_id: null,
    subject_name: null,
    trigger_kind: "survey",
    summary: { code: "survey_sent", survey_id: SURVEY_ID, people: 8, cards: 12 },
  });
  const results = `/admin/surveys/${SURVEY_ID}/results`;

  beforeEach(() => {
    runsReply = () => [about, sent];
  });

  it("links to the survey's results, never to a card, for someone who manages surveys", async () => {
    renderPage("/admin/automations/activity", ["automations.view", "surveys.manage"]);
    await waitFor(() => expect(gridStub.rows()).toHaveLength(2));
    expect(cell("card", about).getByRole("link", { name: "Q1 refresh" })).toHaveAttribute("href", results);
    cleanup();
    expect(cell("summary", sent).getByRole("link", { name: "Survey sent to 8 people about 12 cards" })).toHaveAttribute("href", results);
    cleanup();
    const user = userEvent.setup();
    cell("menu", about);
    await user.click(screen.getByRole("button", { name: "Row actions" }));
    expect(screen.queryByRole("menuitem", { name: "Open card" })).toBeNull();
  });

  it("shows no results link without surveys.manage", async () => {
    renderPage();
    await waitFor(() => expect(gridStub.rows()).toHaveLength(2));
    const card = cell("card", about);
    expect(card.container).toHaveTextContent("Q1 refresh");
    expect(card.queryByRole("link")).toBeNull();
    cleanup();
    const summary = cell("summary", sent);
    expect(summary.container).toHaveTextContent("Survey sent to 8 people about 12 cards");
    expect(summary.queryByRole("link")).toBeNull();
  });
});

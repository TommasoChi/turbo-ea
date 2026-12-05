import { act, screen, waitFor, within } from "@testing-library/react";
import { Link } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EMPTY_CARD_FILTERS } from "@/features/reports/cardFilters";
import { mockApi } from "@/test/apiMock";
import { makeCardType, makeField, makeSection } from "@/test/fixtures/metamodel";
import { hookState, withMetamodel } from "@/test/hooks";
import { echartState } from "@/test/echartMock";
import { renderWithProviders } from "@/test/render";
import BuildCostReport from "./BuildCostReport";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/hooks/useMetamodel", () => import("@/test/hooks").then((m) => m.useMetamodelModule()));
vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("@/components/charts/EChart", () => import("@/test/echartMock").then((m) => m.echartModule()));
vi.mock("html-to-image", () => ({ toPng: vi.fn().mockResolvedValue("data:image/png;base64,AA") }));
vi.mock("./BuildCostTiles", () => ({
  default: ({ totals, initiatives }: { totals: unknown; initiatives: { id: string }[] }) => (
    <div data-testid="tiles" data-initiatives={initiatives.map((i) => i.id).join(",")}>
      {JSON.stringify(totals)}
    </div>
  ),
}));
vi.mock("./BuildCostCharts", () => ({
  default: ({
    rows,
    onSelect,
  }: {
    rows: unknown[];
    onSelect: (s: { key: string; label: string; ids: Set<string> }) => void;
  }) => (
    <div data-testid="charts" data-rows={rows.length}>
      <button
        type="button"
        onClick={() => onSelect({ key: "initiative:i2", label: "Initiative i2", ids: new Set(["i2"]) })}
      >
        pick i2
      </button>
      <button
        type="button"
        onClick={() => onSelect({ key: "initiative:i1", label: "Initiative i1", ids: new Set(["i1"]) })}
      >
        pick i1
      </button>
    </div>
  ),
}));
vi.mock("./BuildCostInitiativeList", () => ({
  default: ({
    initiatives,
    rows,
    selection,
    onClear,
  }: {
    initiatives: { id: string }[];
    rows: unknown[];
    selection: { label: string } | null;
    onClear: () => void;
  }) => (
    <div
      data-testid="list"
      data-initiatives={initiatives.map((i) => i.id).join(",")}
      data-rows={rows.length}
      data-selection={selection?.label ?? ""}
    >
      <button type="button" onClick={onClear}>
        clear selection
      </button>
    </div>
  ),
}));
vi.mock("./BuildCostInitiativeTable", () => ({
  default: ({ initiatives }: { initiatives: { id: string }[] }) => (
    <div data-testid="table" data-initiatives={initiatives.map((i) => i.id).join(",")} />
  ),
}));
vi.mock("@/components/CardScopeFilter", () => ({
  default: ({
    types,
    onChange,
    searchSource,
    labelAll,
    labelCount,
    dialogTitle,
    helperText,
    tooltip,
  }: {
    types: string;
    onChange: (ids: string[]) => void;
    searchSource: unknown;
    labelAll: string;
    labelCount: (count: number) => string;
    dialogTitle: string;
    helperText: string;
    tooltip: string;
  }) => (
    <button
      type="button"
      data-testid="scope"
      data-types={types}
      data-source={typeof searchSource}
      data-label-all={labelAll}
      data-label-count={labelCount(2)}
      data-dialog-title={dialogTitle}
      data-helper={helperText}
      data-tooltip={tooltip}
      onClick={() => onChange(["i1"])}
    >
      scope
    </button>
  ),
}));

vi.mock("@/features/reports/CardFilterSection", () => ({
  default: ({
    label,
    onToggle,
    onClearAll,
    collapsed,
    disabledReason,
    tagGroups,
    subtypeOptions,
    catalog,
  }: {
    label: string;
    onToggle: () => void;
    onClearAll: () => void;
    collapsed: boolean;
    disabledReason?: string;
    tagGroups: unknown[];
    subtypeOptions: unknown[];
    catalog: { fields: unknown[] }[];
  }) => (
    <div
      data-testid="filters"
      data-tag-groups={tagGroups.length}
      data-subtype-options={subtypeOptions.length}
      data-fields={catalog.flatMap((s) => s.fields).length}
      data-collapsed={String(collapsed)}
      data-reason={disabledReason}
    >
      <button type="button" onClick={onToggle}>
        {label}
      </button>
      <button type="button" onClick={onClearAll}>
        clear filters
      </button>
    </div>
  ),
}));

const STORAGE_KEY = "turboea-report:build-cost";
const CURRENT = 2026;

const initiative = (id: string, undated = 0, undatedErp = 0) => ({
  id,
  name: `Initiative ${id}`,
  lifetime_budget: 0,
  lifetime_cost: 0,
  undated_cost: undated,
  undated_erp: undatedErp,
  completion: null,
  organization_id: null,
  organization_name: null,
  fields: {},
});
const line = (
  id: string,
  kind: "budget" | "cost" | "erp",
  initiativeId: string,
  amount: number,
) => ({
  id,
  kind,
  initiative_id: initiativeId,
  category: "c",
  amount,
  fiscal_year: CURRENT,
  date: null,
  parent_provider_id: null,
  parent_provider_name: null,
  provider_id: null,
  provider_name: null,
  fields: {},
});

const RADAR = {
  spoke_fields: [
    {
      key: "initiative:status",
      label: "Status",
      source: "initiative",
      options: ["a", "b", "c"].map((id) => ({ id, label: id.toUpperCase(), active: true })),
    },
    { key: "organization", label: "Organization", source: "organization", options: [] },
  ],
  series_fields: [
    { key: "category", label: "Category", source: "category", options: [] },
    { key: "cost_item:kind", label: "Kind", source: "cost_item", options: [] },
  ],
};

interface Overrides {
  initiatives?: ReturnType<typeof initiative>[];
  rows?: ReturnType<typeof line>[];
  narrowed?: boolean;
  years?: number[];
}

function reportFor(path: string, o: Overrides = {}) {
  const qs = new URLSearchParams(path.split("?")[1]);
  const rows = o.rows ?? [
    line("b1", "budget", "i1", 100),
    line("c1", "cost", "i1", 60),
    line("b2", "budget", "i2", 50),
  ];
  return {
    fiscal_year: Number(qs.get("fiscal_year") ?? CURRENT),
    current_fiscal_year: CURRENT,
    fiscal_year_start: 1,
    years: o.years ?? [2021, 2022, 2023, 2024, 2025, 2026, 2027],
    narrowed_by_child_provider: o.narrowed ?? false,
    initiatives: o.initiatives ?? [initiative("i1"), initiative("i2")],
    rows,
    total: rows.length,
    page: 1,
    page_size: 10000,
    radar: RADAR,
  };
}

const scopePage = {
  items: [
    { id: "i1", name: "Initiative i1", type: "Initiative", parent_id: null },
    { id: "i2", name: "Initiative i2", type: "Initiative", parent_id: null },
  ],
  total: 2,
  page: 1,
  page_size: 1000,
};

function arrange(o: Overrides = {}) {
  mockApi.on("get", /^\/reports\/ppm\/build-cost\?/, (path) => reportFor(path, o));
  mockApi.on("get", "/reports/ppm/filter-data", {
    items: [],
    relation_types: [],
    groupable_types: {},
    tag_groups: [],
  });
  mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, scopePage);
}

const store = (config: Record<string, unknown>) =>
  localStorage.setItem(
    STORAGE_KEY,
    JSON.stringify({
      view: "chart",
      scopeIds: [],
      fiscalYear: null,
      cardFilters: EMPTY_CARD_FILTERS,
      filtersCollapsed: true,
      ...config,
    }),
  );

const reportCalls = () =>
  mockApi
    .callsOf("get", /^\/reports\/ppm\/build-cost\?/)
    .map((c) => new URLSearchParams(c.path.split("?")[1]));

const stored = () => JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "{}");

const totals = () => JSON.parse(screen.getByTestId("tiles").textContent ?? "{}");

describe("BuildCostReport", () => {
  beforeEach(() => {
    echartState.reset();
    // jsdom has no ResizeObserver; the Time Travel slider measures its track with one.
    vi.stubGlobal(
      "ResizeObserver",
      class {
        observe() {}
        unobserve() {}
        disconnect() {}
      },
    );
    mockApi.reset();
    localStorage.clear();
    hookState.currency = { currency: "USD", symbol: "$", loading: false };
    withMetamodel([makeCardType({ key: "Initiative", label: "Initiative" })]);
    arrange();
  });

  it("requests the current year first and shows tiles and charts", async () => {
    renderWithProviders(<BuildCostReport />);

    expect(await screen.findByTestId("tiles")).toBeInTheDocument();
    expect(screen.getByTestId("charts")).toHaveAttribute("data-rows", "3");
    expect(totals()).toMatchObject({ initiatives: 2, budget: 150, cost: 60 });
    expect(reportCalls()[0].has("fiscal_year")).toBe(false);
    expect(reportCalls()[0].has("group_by")).toBe(false);
    expect(screen.getByTestId("scope")).toHaveAttribute("data-types", "Initiative");
    expect(screen.getByTestId("scope")).toHaveAttribute("data-source", "function");
  });

  it("hands the tiles every in-scope initiative, also one whose lines lie in another year", async () => {
    arrange({
      initiatives: [
        { ...initiative("i1"), lifetime_budget: 100 },
        { ...initiative("other-year"), lifetime_budget: 70 },
      ],
      rows: [line("b1", "budget", "i1", 100)],
    });
    renderWithProviders(<BuildCostReport />);
    expect(await screen.findByTestId("tiles")).toHaveAttribute("data-initiatives", "i1,other-year");
    expect(totals()).toMatchObject({ initiatives: 1 });
  });

  it("a fiscal-year step refetches with fiscal_year", async () => {
    const { user } = renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");

    await user.click(await screen.findByRole("button", { name: "Previous fiscal year" }));

    await waitFor(() => expect(reportCalls().at(-1)?.get("fiscal_year")).toBe("2025"));
  });

  it("filters send card_filters for Initiative and show no tag section", async () => {
    store({
      filtersCollapsed: false,
      cardFilters: { ...EMPTY_CARD_FILTERS, subtypeFilters: ["project"] },
    });
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");

    await waitFor(() => {
      const last = reportCalls().at(-1);
      expect(JSON.parse(last?.get("card_filters") ?? "{}")).toHaveProperty("Initiative");
    });
    expect(screen.getByTestId("filters")).toHaveAttribute("data-tag-groups", "0");
  });

  it("asks for the filter payload only when the section is unfolded", async () => {
    const { user } = renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    expect(mockApi.callsOf("get", "/reports/ppm/filter-data")).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: /initiative filters/i }));

    await waitFor(() => expect(mockApi.callsOf("get", "/reports/ppm/filter-data")).toHaveLength(1));
  });

  it("All cards narrows the totals on the client without a new request", async () => {
    const { user } = renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    expect(totals().initiatives).toBe(2);
    const before = reportCalls().length;

    await user.click(screen.getByTestId("scope"));

    await waitFor(() => expect(totals().initiatives).toBe(1));
    expect(totals()).toMatchObject({ budget: 100, cost: 60 });
    expect(reportCalls()).toHaveLength(before);
  });

  it("keeps the charts mounted and shows progress while the scope closure loads", async () => {
    const { user } = renderWithProviders(<BuildCostReport />);
    const charts = await screen.findByTestId("charts");
    mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, () => new Promise(() => {}));

    await user.click(screen.getByTestId("scope"));

    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(charts).toBeInTheDocument();
    expect(screen.getByTestId("charts")).toBe(charts);
  });

  it("shows only a spinner while the scope loads and no report has arrived yet", async () => {
    store({ scopeIds: ["i1"] });
    mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, () => new Promise(() => {}));
    mockApi.on("get", /^\/reports\/ppm\/build-cost\?/, () => new Promise(() => {}));
    renderWithProviders(<BuildCostReport />);

    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(screen.queryByTestId("tiles")).not.toBeInTheDocument();
  });

  it("shows the scope error with Retry, and Retry reloads the scope", async () => {
    store({ scopeIds: ["i1"] });
    mockApi.fail("get", /^\/reports\/ppm\/initiative-scope\?/);
    const { user } = renderWithProviders(<BuildCostReport />);

    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent(/list of initiatives could not be loaded/i);
    const before = mockApi.callsOf("get", /initiative-scope/).length;

    await user.click(screen.getByRole("button", { name: "Retry" }));

    await waitFor(() =>
      expect(mockApi.callsOf("get", /initiative-scope/).length).toBeGreaterThan(before),
    );
  });

  it("shows the empty message without mentioning access", async () => {
    arrange({ initiatives: [], rows: [] });
    renderWithProviders(<BuildCostReport />);

    const message = await screen.findByText(/no initiatives/i);
    expect(message.textContent).not.toMatch(/access|permission/i);
    expect(screen.queryByTestId("tiles")).not.toBeInTheDocument();
    expect(screen.queryByTestId("charts")).not.toBeInTheDocument();
  });

  it("shows the error with Retry, and Retry refetches", async () => {
    mockApi.fail("get", /^\/reports\/ppm\/build-cost\?/);
    const { user } = renderWithProviders(<BuildCostReport />);

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.queryByTestId("tiles")).not.toBeInTheDocument();
    const before = reportCalls().length;

    await user.click(screen.getByRole("button", { name: "Retry" }));

    await waitFor(() => expect(reportCalls().length).toBeGreaterThan(before));
  });

  it("shows only the always-on note when no other note applies", async () => {
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");

    expect(screen.getByText(/parent initiatives count their own lines only/i)).toBeInTheDocument();
    expect(screen.queryByText(/undated cost items/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/forecast year/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/child provider/i)).not.toBeInTheDocument();
  });

  it("shows the forecast, undated and child-Provider notes when they apply", async () => {
    arrange({ initiatives: [initiative("i1", 40), initiative("i2", 2.5)], narrowed: true });
    store({ fiscalYear: CURRENT + 1 });
    renderWithProviders(<BuildCostReport />);

    expect(await screen.findByText(/forecast year/i)).toBeInTheDocument();
    expect(
      screen.getByText(/undated cost items: \$42\.5, outside every fiscal year/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/a child provider holds no budget/i)).toBeInTheDocument();
  });

  it("adds the undated ERP to the undated note", async () => {
    arrange({ initiatives: [initiative("i1", 40, 7), initiative("i2", 2.5, 1.5)] });
    renderWithProviders(<BuildCostReport />);

    expect(
      await screen.findByText(
        /undated cost items: \$42\.5 cost and \$8\.5 ERP, outside every fiscal year/i,
      ),
    ).toBeInTheDocument();
  });

  it("shows the undated note for ERP alone", async () => {
    arrange({ initiatives: [initiative("i1", 0, 9)] });
    renderWithProviders(<BuildCostReport />);

    expect(
      await screen.findByText(/undated cost items: \$0 cost and \$9 ERP, outside every fiscal year/i),
    ).toBeInTheDocument();
  });

  it("restores a saved config and persists a change", async () => {
    store({ fiscalYear: 2024, filtersCollapsed: false });
    const { user } = renderWithProviders(<BuildCostReport />);

    await waitFor(() => expect(reportCalls().at(-1)?.get("fiscal_year")).toBe("2024"));
    expect(stored()).toMatchObject({ fiscalYear: 2024, filtersCollapsed: false });

    await user.click(await screen.findByRole("button", { name: "Next fiscal year" }));

    await waitFor(() => expect(stored().fiscalYear).toBe(2025));
  });

  it("a saved fiscal year outside the window falls back to the current year", async () => {
    store({ fiscalYear: CURRENT - 6 });
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    await new Promise((r) => setTimeout(r, 20));

    expect(reportCalls()).toHaveLength(1);
    expect(reportCalls().every((qs) => !qs.has("fiscal_year"))).toBe(true);
    await waitFor(() => expect(stored().fiscalYear).toBeNull());
  });

  it("a saved fiscal year past the forecast year falls back to the current year", async () => {
    store({ fiscalYear: CURRENT + 2 });
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    await new Promise((r) => setTimeout(r, 20));

    expect(reportCalls().every((qs) => !qs.has("fiscal_year"))).toBe(true);
  });

  it("shows tiles at zero and the undated note when no initiative has a line in the year", async () => {
    arrange({ initiatives: [initiative("i1", 40)], rows: [] });
    renderWithProviders(<BuildCostReport />);

    expect(await screen.findByTestId("tiles")).toBeInTheDocument();
    expect(totals()).toMatchObject({ initiatives: 0, budget: 0, cost: 0 });
    expect(screen.getByText(/undated cost items: \$40, outside every fiscal year/i)).toBeInTheDocument();
    expect(screen.queryByText(/no initiatives to report on/i)).not.toBeInTheDocument();
  });

  it("names the fiscal year and the scope in the print header", async () => {
    store({ scopeIds: ["i1"] });
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");

    const scopeLabel = await screen.findByText("Scope:");
    expect(scopeLabel.parentElement).toHaveTextContent("Scope: 1 card");
    const year = await screen.findByText("Fiscal year:");
    expect(year.parentElement).toHaveTextContent("Fiscal year: FY26 - Current");
  });

  it("has no Group by control, never asks for the group options and ignores a saved group by", async () => {
    store({ groupBy: "Organization" });
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    await new Promise((r) => setTimeout(r, 20));

    expect(screen.queryByRole("combobox", { name: "Group by" })).not.toBeInTheDocument();
    expect(screen.queryByText("Group by:")).not.toBeInTheDocument();
    expect(mockApi.callsOf("get", "/reports/ppm/group-options")).toHaveLength(0);
    expect(reportCalls()).toHaveLength(1);
    expect(reportCalls()[0].has("group_by")).toBe(false);
    await waitFor(() => expect(stored()).not.toHaveProperty("groupBy"));
  });

  it("a report opened from a link loads once and drops its saved Group by", async () => {
    mockApi.on("get", "/saved-reports/sr1", {
      id: "sr1",
      name: "Linked",
      config: { view: "chart", groupBy: "Organization", scopeIds: [], cardFilters: EMPTY_CARD_FILTERS },
    });
    renderWithProviders(<BuildCostReport />, { route: "/?saved_report_id=sr1" });

    await screen.findByTestId("tiles");
    await new Promise((r) => setTimeout(r, 20));

    expect(reportCalls()).toHaveLength(1);
    expect(reportCalls()[0].has("group_by")).toBe(false);
  });

  it("a report link whose fetch fails still loads the default report", async () => {
    mockApi.fail("get", "/saved-reports/sr1");
    renderWithProviders(<BuildCostReport />, { route: "/?saved_report_id=sr1" });

    await screen.findByTestId("tiles");
    expect(reportCalls()).toHaveLength(1);
    expect(reportCalls()[0].has("group_by")).toBe(false);
  });

  it("marks the body busy, and cannot be saved, while the scope closure loads", async () => {
    const { user } = renderWithProviders(<BuildCostReport />);
    const charts = await screen.findByTestId("charts");
    expect(charts.closest("[aria-busy]")).toHaveAttribute("aria-busy", "false");
    expect(screen.getByRole("button", { name: "Save report" })).toBeEnabled();
    mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, () => new Promise(() => {}));

    await user.click(screen.getByTestId("scope"));

    await waitFor(() => expect(charts.closest("[aria-busy]")).toHaveAttribute("aria-busy", "true"));
    expect(screen.getByRole("button", { name: "Save report" })).toBeDisabled();
  });

  it("accepts a saved fiscal year the report lists in years, however old", async () => {
    arrange({ years: [CURRENT - 6, CURRENT - 5, CURRENT, CURRENT + 1] });
    store({ fiscalYear: CURRENT - 6 });
    renderWithProviders(<BuildCostReport />);

    await waitFor(() => expect(reportCalls().at(-1)?.get("fiscal_year")).toBe(String(CURRENT - 6)));
  });

  it("drops a saved fiscal year the report does not list in years", async () => {
    arrange({ years: [CURRENT - 1, CURRENT, CURRENT + 1] });
    store({ fiscalYear: CURRENT - 3 });
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    await new Promise((r) => setTimeout(r, 20));

    expect(reportCalls().every((qs) => !qs.has("fiscal_year"))).toBe(true);
    await waitFor(() => expect(stored().fiscalYear).toBeNull());
  });

  it.each([
    ["current − 5", CURRENT - 5],
    ["current + 1", CURRENT + 1],
  ])("a saved fiscal year at %s is listed in years and is requested", async (_label, year) => {
    store({ fiscalYear: year });
    renderWithProviders(<BuildCostReport />);

    await waitFor(() => expect(reportCalls().at(-1)?.get("fiscal_year")).toBe(String(year)));
  });

  it("Reset clears the config and the scope, and the next request carries no year", async () => {
    store({ scopeIds: ["i1"], fiscalYear: 2024 });
    const { user } = renderWithProviders(<BuildCostReport />);
    await waitFor(() => expect(totals().initiatives).toBe(1));
    await waitFor(() => expect(reportCalls().at(-1)?.get("fiscal_year")).toBe("2024"));

    await user.click(screen.getByRole("button", { name: "Reset to defaults" }));

    await waitFor(() => expect(reportCalls().at(-1)?.has("fiscal_year")).toBe(false));
    await waitFor(() => expect(totals().initiatives).toBe(2));
    expect(localStorage.getItem(STORAGE_KEY)).toBeNull();
  });

  it("shows progress over the existing content while a reload is in flight", async () => {
    const { user } = renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    mockApi.on("get", /^\/reports\/ppm\/build-cost\?/, () => new Promise(() => {}));

    await user.click(await screen.findByRole("button", { name: "Previous fiscal year" }));

    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(screen.getByTestId("tiles")).toBeInTheDocument();
  });

  it("offers Clear all while the scope loads, and clearing shows the unscoped totals", async () => {
    store({ scopeIds: ["i1"] });
    mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, () => new Promise(() => {}));
    const { user } = renderWithProviders(<BuildCostReport />);

    await user.click(await screen.findByRole("button", { name: "Clear all" }));

    await waitFor(() => expect(totals().initiatives).toBe(2));
  });

  it("a saved fiscal year equal to the current year sends exactly one request", async () => {
    store({ fiscalYear: CURRENT });
    renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    await new Promise((r) => setTimeout(r, 20));

    expect(reportCalls()).toHaveLength(1);
    expect(reportCalls()[0].has("fiscal_year")).toBe(false);
  });

  it("keeps the saved scope in storage while the scope is still loading", async () => {
    store({ scopeIds: ["i1"] });
    mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, () => new Promise(() => {}));
    renderWithProviders(<BuildCostReport />);
    await waitFor(() => expect(reportCalls().length).toBeGreaterThan(0));
    await new Promise((r) => setTimeout(r, 20));

    expect(stored().scopeIds).toEqual(["i1"]);
  });

  it("shows a failed filter load open, with the failure as its reason", async () => {
    mockApi.fail("get", "/reports/ppm/filter-data");
    const { user } = renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");
    expect(screen.getByTestId("filters")).toHaveAttribute("data-collapsed", "true");

    await user.click(screen.getByRole("button", { name: /initiative filters/i }));
    await waitFor(() =>
      expect(screen.getByTestId("filters")).toHaveAttribute("data-reason", "Filters could not be loaded."),
    );
    await user.click(screen.getByRole("button", { name: /initiative filters/i }));

    expect(screen.getByTestId("filters")).toHaveAttribute("data-collapsed", "false");
  });

  it("gives Loading as the filter reason until the payload arrives, then none", async () => {
    let release!: (v: unknown) => void;
    mockApi.on("get", "/reports/ppm/filter-data", () => new Promise((r) => (release = r)));
    const { user } = renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");

    await user.click(screen.getByRole("button", { name: /initiative filters/i }));
    await waitFor(() =>
      expect(screen.getByTestId("filters")).toHaveAttribute("data-reason", "Loading..."),
    );
    release({ items: [], relation_types: [], groupable_types: {}, tag_groups: [] });

    await waitFor(() => expect(screen.getByTestId("filters")).not.toHaveAttribute("data-reason"));
  });

  it("clearing the filters keeps Include sub-cards", async () => {
    store({
      filtersCollapsed: false,
      cardFilters: { ...EMPTY_CARD_FILTERS, includeDescendants: true, subtypeFilters: ["project"] },
    });
    const { user } = renderWithProviders(<BuildCostReport />);
    await screen.findByTestId("tiles");

    await user.click(screen.getByRole("button", { name: "clear filters" }));

    await waitFor(() =>
      expect(stored().cardFilters).toMatchObject({ includeDescendants: true, subtypeFilters: [] }),
    );
  });

  describe("survivor hardening", () => {
    const settle = () => new Promise((r) => setTimeout(r, 20));
    const pending = () => new Promise(() => {});

    it("Save report opens the save dialog and Cancel closes it", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Save report" }));
      expect(await screen.findByRole("dialog")).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Cancel" }));

      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    });

    it("titles the page and gives the toolbar its labels", async () => {
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");

      expect(screen.getByText("Building cost")).toBeInTheDocument();
      const scope = screen.getByTestId("scope");
      expect(scope).toHaveAttribute("data-label-all", "All cards");
      expect(scope).toHaveAttribute("data-label-count", "2 cards");
      expect(scope).toHaveAttribute("data-dialog-title", "Choose initiatives");
      expect(scope.getAttribute("data-helper")).toMatch(/^Pick the initiatives to include/);
      expect(scope).toHaveAttribute("data-tooltip", "Narrow the report to some initiatives");
    });

    it("a saved config missing its optional keys keeps the defaults", async () => {
      localStorage.setItem(STORAGE_KEY, JSON.stringify({ view: "chart" }));
      renderWithProviders(<BuildCostReport />);

      expect(await screen.findByTestId("tiles")).toBeInTheDocument();
      await settle();

      expect(reportCalls()).toHaveLength(1);
      expect(reportCalls()[0].has("card_filters")).toBe(false);
      expect(screen.getByTestId("filters")).toHaveAttribute("data-collapsed", "true");
      expect(mockApi.callsOf("get", "/reports/ppm/filter-data")).toHaveLength(0);
      expect(totals().initiatives).toBe(2);
      await waitFor(() => expect(stored().view).toBe("chart"));
    });

    it("restores only the string ids of a saved scope", async () => {
      store({ scopeIds: ["i1", 7, null] });
      mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, pending);
      renderWithProviders(<BuildCostReport />);
      await waitFor(() => expect(reportCalls().length).toBeGreaterThan(0));
      await settle();

      expect(stored().scopeIds).toEqual(["i1"]);
    });

    it("stores the scope ids that still exist once the scope has loaded", async () => {
      store({ scopeIds: ["i1", "gone"] });
      renderWithProviders(<BuildCostReport />);

      await waitFor(() => expect(totals().initiatives).toBe(1));
      await waitFor(() => expect(stored().scopeIds).toEqual(["i1"]));
    });

    it("keeps the saved scope ids in storage when the scope failed to load", async () => {
      store({ scopeIds: ["i1", "gone"] });
      mockApi.fail("get", /^\/reports\/ppm\/initiative-scope\?/);
      renderWithProviders(<BuildCostReport />);
      await screen.findByRole("alert");
      await settle();

      expect(stored().scopeIds).toEqual(["i1", "gone"]);
    });

    it("Reset empties the card filters, folds the filter section and drops a year still waiting", async () => {
      store({
        filtersCollapsed: false,
        scopeIds: [],
        fiscalYear: 2024,
        cardFilters: { ...EMPTY_CARD_FILTERS, subtypeFilters: ["project"] },
      });
      let release!: () => void;
      const gate = new Promise<void>((r) => {
        release = r;
      });
      mockApi.on("get", /^\/reports\/ppm\/build-cost\?/, async (path) => {
        await gate;
        return reportFor(path);
      });
      const { user } = renderWithProviders(<BuildCostReport />);
      await waitFor(() => expect(reportCalls()).toHaveLength(1));
      expect(reportCalls()[0].has("card_filters")).toBe(true);
      expect(screen.getByTestId("filters")).toHaveAttribute("data-collapsed", "false");

      await user.click(screen.getByRole("button", { name: "Reset to defaults" }));
      release();
      await screen.findByTestId("tiles");
      await settle();

      expect(screen.getByTestId("filters")).toHaveAttribute("data-collapsed", "true");
      expect(reportCalls().at(-1)?.has("card_filters")).toBe(false);
      expect(reportCalls().every((qs) => !qs.has("fiscal_year"))).toBe(true);
    });

    it("stores the view and the filter fold with every change", async () => {
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");

      await waitFor(() => expect(stored()).toMatchObject({ view: "chart", filtersCollapsed: true }));
    });

    it("unfolds and folds the filter section on its toggle", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");
      const toggle = screen.getByRole("button", { name: /initiative filters/i });

      await user.click(toggle);
      await waitFor(() =>
        expect(screen.getByTestId("filters")).toHaveAttribute("data-collapsed", "false"),
      );
      await user.click(toggle);

      await waitFor(() =>
        expect(screen.getByTestId("filters")).toHaveAttribute("data-collapsed", "true"),
      );
    });

    it("names the filter section after the Initiative type and hands it that type's facets", async () => {
      withMetamodel([
        makeCardType({ key: "Application" }),
        makeCardType({
          key: "Initiative",
          label: "Programme",
          fields_schema: [makeSection({ fields: [makeField({ key: "flag", type: "boolean" })] })],
        }),
      ]);
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");

      expect(screen.getByRole("button", { name: "Programme Filters" })).toBeInTheDocument();
      expect(screen.getByTestId("filters")).toHaveAttribute("data-fields", "1");
      expect(screen.getByTestId("filters")).toHaveAttribute("data-subtype-options", "0");
    });

    it("calls the filter section Filters when the metamodel has no Initiative type", async () => {
      withMetamodel([]);
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");

      expect(screen.getByRole("button", { name: "Filters" })).toBeInTheDocument();
    });

    it("prints the fiscal year only, when there is no scope", async () => {
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");

      expect(await screen.findByText("Fiscal year:")).toBeInTheDocument();
      expect(screen.queryByText("Scope:")).not.toBeInTheDocument();
    });

    it("lists no empty note line", async () => {
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");

      const only = screen.getByText(/parent initiatives count their own lines only/i);
      expect(only.parentElement?.children).toHaveLength(1);
    });

    it("says the report could not be loaded when only the report fails", async () => {
      mockApi.fail("get", /^\/reports\/ppm\/build-cost\?/);
      renderWithProviders(<BuildCostReport />);

      expect(await screen.findByRole("alert")).toHaveTextContent(
        "The Building cost report could not be loaded.",
      );
    });

    it("a fiscal-year step back to the current year asks for no fiscal_year", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");
      await user.click(await screen.findByRole("button", { name: "Previous fiscal year" }));
      await waitFor(() => expect(reportCalls().at(-1)?.get("fiscal_year")).toBe("2025"));

      await user.click(await screen.findByRole("button", { name: "Next fiscal year" }));

      await waitFor(() => expect(stored().fiscalYear).toBeNull());
      await settle();
      expect(reportCalls().at(-1)?.has("fiscal_year")).toBe(false);
    });

    it("shows a linked saved report's name in the banner", async () => {
      mockApi.on("get", "/saved-reports/sr1", {
        id: "sr1",
        name: "Linked",
        config: { view: "chart", scopeIds: [], cardFilters: EMPTY_CARD_FILTERS },
      });
      renderWithProviders(<BuildCostReport />, { route: "/?saved_report_id=sr1" });

      expect(await screen.findByText("Linked")).toBeInTheDocument();
    });

    it("offers no Clear all while nothing is loading", async () => {
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");

      expect(screen.queryByRole("button", { name: "Clear all" })).not.toBeInTheDocument();
    });

    it("offers one Clear all over the report while the scope reloads, and it drops the scope", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");
      mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, pending);
      await user.click(screen.getByTestId("scope"));

      await user.click(await screen.findByRole("button", { name: "Clear all" }));

      await waitFor(() =>
        expect(screen.queryByRole("button", { name: "Clear all" })).not.toBeInTheDocument(),
      );
      expect(totals().initiatives).toBe(2);
    });

    it("shows no Clear all while the report, without any scope, is the only thing loading", async () => {
      mockApi.on("get", /^\/reports\/ppm\/build-cost\?/, pending);
      renderWithProviders(<BuildCostReport />);

      expect(await screen.findByRole("progressbar")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Clear all" })).not.toBeInTheDocument();
    });

    it("offers a single Clear all when both the report and the scope are loading, and it keeps the spinner", async () => {
      store({ scopeIds: ["i1"] });
      mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, pending);
      mockApi.on("get", /^\/reports\/ppm\/build-cost\?/, pending);
      const { user } = renderWithProviders(<BuildCostReport />);

      await user.click(await screen.findByRole("button", { name: "Clear all" }));

      await waitFor(() =>
        expect(screen.queryByRole("button", { name: "Clear all" })).not.toBeInTheDocument(),
      );
      expect(screen.getByRole("progressbar")).toBeInTheDocument();
    });

    it("offers no Clear all next to the error while a scope still loads over earlier data", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("tiles");
      mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, pending);
      await user.click(screen.getByTestId("scope"));
      await screen.findByRole("button", { name: "Clear all" });
      mockApi.fail("get", /^\/reports\/ppm\/build-cost\?/);

      await user.click(await screen.findByRole("button", { name: "Previous fiscal year" }));

      expect(await screen.findByRole("alert")).toBeInTheDocument();
      expect(screen.queryByRole("button", { name: "Clear all" })).not.toBeInTheDocument();
    });

    it("dims the report to the disabled opacity while the scope loads", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      const charts = await screen.findByTestId("charts");
      const busy = charts.closest("[aria-busy]") as HTMLElement;
      expect(getComputedStyle(busy).opacity).toBe("1");
      mockApi.on("get", /^\/reports\/ppm\/initiative-scope\?/, pending);

      await user.click(screen.getByTestId("scope"));

      await waitFor(() => expect(getComputedStyle(busy).opacity).toBe("0.38"));
    });
  });

  describe("Radar view", () => {
    const radarToggle = () => screen.findByRole("button", { name: "Radar view" });

    it("the Radar view is offered next to Chart and Table", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");

      expect(screen.getByRole("button", { name: "Table view" })).toBeInTheDocument();
      await user.click(await radarToggle());

      expect(screen.queryByTestId("charts")).not.toBeInTheDocument();
      expect(screen.getByRole("region", { name: "Where does the money go" })).toBeInTheDocument();
      expect(screen.getByTestId("tiles")).toBeInTheDocument();
      await waitFor(() => expect(stored().view).toBe("radar"));
    });

    it("saves the selectors of both radars", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(await radarToggle());

      const one = within(screen.getByRole("region", { name: "Where does the money go" }));
      await user.click(one.getByRole("combobox", { name: "Measure" }));
      await user.click(await screen.findByRole("option", { name: "Cost" }));

      await waitFor(() =>
        expect(stored().radar).toEqual({
          spokeField: "initiative:status",
          measure: "cost",
          seriesField: "category",
          scale1: "total",
          radar2Series: expect.any(String),
          radar2Scale: "total",
        }),
      );
    });

    it("saved report restores the view and selectors, a saved invoiced measure reading as ERP", async () => {
      store({
        view: "radar",
        radar: {
          spokeField: "organization",
          measure: "invoiced",
          seriesField: "cost_item:kind",
          scale1: "subtotal",
          radar2Series: "initiative:status",
          radar2Scale: "subtotal",
        },
      });
      renderWithProviders(<BuildCostReport />);

      const one = within(await screen.findByRole("region", { name: "Where does the money go" }));
      expect(one.getByRole("combobox", { name: "Radial axes" })).toHaveTextContent("Organization");
      expect(one.getByRole("combobox", { name: "Measure" })).toHaveTextContent("ERP");
      expect(one.getByRole("combobox", { name: "Series" })).toHaveTextContent("Kind");
      expect(one.getByRole("combobox", { name: "Scale" })).toHaveTextContent("Subtotal");
      const two = within(screen.getByRole("region", { name: "How it is distributed" }));
      expect(two.getByRole("combobox", { name: "Measure" })).toHaveTextContent("ERP");
      expect(two.getByRole("combobox", { name: "Series" })).toHaveTextContent("Status");
      expect(two.getByRole("combobox", { name: "Scale" })).toHaveTextContent("Subtotal");
    });

    it("an old saved Radar 2 (its own measure and scale) is ignored for the defaults", async () => {
      store({ view: "radar", radar: { measure2: "erp", scale2: "subtotal" } });
      renderWithProviders(<BuildCostReport />);

      const two = within(await screen.findByRole("region", { name: "How it is distributed" }));
      expect(two.getByRole("combobox", { name: "Measure" })).toHaveTextContent("Number of initiatives");
      expect(two.getByRole("combobox", { name: "Scale" })).toHaveTextContent("Total");
    });

    it("a saved spoke field that no longer exists falls back to the default", async () => {
      store({ view: "radar", radar: { spokeField: "initiative:gone" } });
      renderWithProviders(<BuildCostReport />);

      const one = within(await screen.findByRole("region", { name: "Where does the money go" }));
      expect(one.getByRole("combobox", { name: "Radial axes" })).toHaveTextContent("Status");
    });

    it("a series field not offered for measure Budget falls back to Category on restore", async () => {
      store({ view: "radar", radar: { measure: "budget", seriesField: "cost_item:kind" } });
      renderWithProviders(<BuildCostReport />);

      const one = within(await screen.findByRole("region", { name: "Where does the money go" }));
      expect(one.getByRole("combobox", { name: "Series" })).toHaveTextContent("Category");
    });

    it("a saved report without a radar view brings the chart back over a Radar view already on screen", async () => {
      let deliver: (v: unknown) => void = () => {};
      mockApi.on(
        "get",
        "/saved-reports/sr1",
        () => new Promise((resolve) => (deliver = resolve)),
      );
      const { user } = renderWithProviders(<BuildCostReport />, {
        route: "/?saved_report_id=sr1",
      });
      await user.click(await radarToggle());

      deliver({
        id: "sr1",
        name: "Linked",
        config: { scopeIds: [], cardFilters: EMPTY_CARD_FILTERS },
      });

      expect(await screen.findByTestId("charts")).toBeInTheDocument();
      expect(screen.queryByRole("region", { name: "Where does the money go" })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Chart view" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });

    it("the Radar toggle carries the radar icon", async () => {
      renderWithProviders(<BuildCostReport />);
      expect(await radarToggle()).toHaveTextContent("radar");
    });

    it("Reset brings the radar selectors back to their defaults", async () => {
      store({ view: "radar", radar: { spokeField: "organization", measure: "invoiced" } });
      const { user } = renderWithProviders(<BuildCostReport />);
      const one = () => within(screen.getByRole("region", { name: "Where does the money go" }));
      await screen.findByRole("region", { name: "Where does the money go" });
      expect(await one().findByRole("combobox", { name: "Radial axes" })).toHaveTextContent(
        "Organization",
      );

      await user.click(screen.getByRole("button", { name: "Reset to defaults" }));
      expect(await screen.findByTestId("charts")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Chart view" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
      await user.click(await radarToggle());

      expect(one().getByRole("combobox", { name: "Radial axes" })).toHaveTextContent("Status");
      expect(one().getByRole("combobox", { name: "Measure" })).toHaveTextContent("Number of initiatives");
    });

    it("a saved report restored over a Radar view clears the legend selection", async () => {
      store({ view: "radar" });
      mockApi.on("get", "/saved-reports/sr1", {
        id: "sr1",
        name: "Linked",
        config: { view: "radar", scopeIds: [], cardFilters: EMPTY_CARD_FILTERS },
      });
      const { user } = renderWithProviders(
        <>
          <Link to="/?saved_report_id=sr1">Open linked</Link>
          <BuildCostReport />
        </>,
      );
      await screen.findByRole("region", { name: "Where does the money go" });
      const legend = () => {
        const radar = echartState.props.findLast((c) => c.onLegendSelectChanged);
        if (!radar) throw new Error("no radar chart mounted");
        return radar;
      };
      act(() => legend().onLegendSelectChanged?.({ selected: { capex: false, opex: true } }));
      expect(legend().option.legend.selected).toEqual({ capex: false, opex: true });

      await user.click(screen.getByRole("link", { name: "Open linked" }));

      await waitFor(() => expect(legend().option.legend.selected).toEqual({}));
    });

    it("a chart view with nothing saved for the radar opens the chart", async () => {
      store({ view: "chart" });
      renderWithProviders(<BuildCostReport />);

      expect(await screen.findByTestId("charts")).toBeInTheDocument();
    });
  });

  describe("Table view", () => {
    const tableToggle = () => screen.findByRole("button", { name: "Table view" });

    it("shows the tiles and the table of the scope's initiatives instead of the charts and the list", async () => {
      arrange({
        initiatives: [initiative("i1"), initiative("i2"), initiative("quiet")],
        rows: [line("b1", "budget", "i1", 100), line("c2", "cost", "i2", 5)],
      });
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");

      await user.click(await tableToggle());

      expect(await screen.findByTestId("table")).toHaveAttribute("data-initiatives", "i1,i2");
      expect(screen.getByTestId("tiles")).toBeInTheDocument();
      expect(screen.queryByTestId("charts")).not.toBeInTheDocument();
      expect(screen.queryByTestId("list")).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Table view" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
    });

    it("follows the scope like the other views", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(await tableToggle());
      await screen.findByTestId("table");

      await user.click(screen.getByTestId("scope"));

      await waitFor(() => expect(screen.getByTestId("table")).toHaveAttribute("data-initiatives", "i1"));
    });

    it("saves the view with the report and restores it", async () => {
      const { user, unmount } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(await tableToggle());
      await waitFor(() => expect(stored().view).toBe("table"));
      unmount();

      store({ view: "table" });
      renderWithProviders(<BuildCostReport />);

      expect(await screen.findByTestId("table")).toBeInTheDocument();
      expect(screen.queryByTestId("charts")).not.toBeInTheDocument();
    });

    it("Reset goes back to the chart", async () => {
      store({ view: "table" });
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("table");

      await user.click(screen.getByRole("button", { name: "Reset to defaults" }));

      expect(await screen.findByTestId("charts")).toBeInTheDocument();
      expect(screen.queryByTestId("table")).not.toBeInTheDocument();
    });
  });

  describe("Initiative list and selection", () => {
    const list = () => screen.getByTestId("list");

    it("lists the initiatives with lines in the year, under the charts", async () => {
      arrange({
        initiatives: [initiative("i1"), initiative("i2"), initiative("quiet")],
        rows: [line("b1", "budget", "i1", 100), line("c2", "cost", "i2", 5)],
      });
      renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");

      expect(list()).toHaveAttribute("data-initiatives", "i1,i2");
      expect(list()).toHaveAttribute("data-rows", "2");
      expect(list()).toHaveAttribute("data-selection", "");
      expect(screen.getByTestId("charts").compareDocumentPosition(list())).toBe(
        Node.DOCUMENT_POSITION_FOLLOWING,
      );
    });

    it("follows the scope: an initiative outside it leaves the list", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");

      await user.click(screen.getByTestId("scope"));

      await waitFor(() => expect(list()).toHaveAttribute("data-initiatives", "i1"));
    });

    it("a chart selection narrows the list, a second click on the same element clears it", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");

      await user.click(screen.getByRole("button", { name: "pick i2" }));
      expect(list()).toHaveAttribute("data-selection", "Initiative i2");
      await user.click(screen.getByRole("button", { name: "pick i1" }));
      expect(list()).toHaveAttribute("data-selection", "Initiative i1");
      await user.click(screen.getByRole("button", { name: "pick i1" }));
      expect(list()).toHaveAttribute("data-selection", "");
    });

    it("a fiscal-year step clears the selection", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(screen.getByRole("button", { name: "pick i2" }));
      expect(list()).toHaveAttribute("data-selection", "Initiative i2");

      await user.click(await screen.findByRole("button", { name: "Next fiscal year" }));

      await waitFor(() => expect(reportCalls().at(-1)?.get("fiscal_year")).toBe("2027"));
      await waitFor(() => expect(list()).toHaveAttribute("data-selection", ""));
    });

    it("a scope change clears the selection", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(screen.getByRole("button", { name: "pick i2" }));

      await user.click(screen.getByTestId("scope"));

      await waitFor(() => expect(list()).toHaveAttribute("data-initiatives", "i1"));
      await waitFor(() => expect(list()).toHaveAttribute("data-selection", ""));
    });

    it("the chip's clear handler drops the selection", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(screen.getByRole("button", { name: "pick i2" }));

      await user.click(screen.getByRole("button", { name: "clear selection" }));

      expect(list()).toHaveAttribute("data-selection", "");
    });

    it("the selection is not saved with the report", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(screen.getByRole("button", { name: "pick i2" }));
      await user.click(await screen.findByRole("button", { name: "Next fiscal year" }));
      await waitFor(() => expect(stored().fiscalYear).toBe(2027));

      expect(JSON.stringify(stored())).not.toContain("i2");
      expect(stored()).not.toHaveProperty("selection");
    });

    it("switching view clears the selection and the Radar view lists the same initiatives", async () => {
      const { user } = renderWithProviders(<BuildCostReport />);
      await screen.findByTestId("charts");
      await user.click(screen.getByRole("button", { name: "pick i2" }));

      await user.click(await screen.findByRole("button", { name: "Radar view" }));

      await screen.findByRole("region", { name: "Where does the money go" });
      expect(list()).toHaveAttribute("data-selection", "");
      expect(list()).toHaveAttribute("data-initiatives", "i1,i2");
    });

    it("a radar click selects through the same chip", async () => {
      store({ view: "radar" });
      arrange({
        initiatives: [
          { ...initiative("i1"), fields: { "initiative:status": "a" } },
          { ...initiative("i2"), fields: { "initiative:status": "b" } },
        ],
      });
      renderWithProviders(<BuildCostReport />);
      await screen.findByRole("region", { name: "Where does the money go" });

      act(() =>
        echartState.click("Where does the money go", { componentType: "radar", name: "A" }),
      );

      await waitFor(() => expect(list()).toHaveAttribute("data-selection", "A"));
    });
  });
});

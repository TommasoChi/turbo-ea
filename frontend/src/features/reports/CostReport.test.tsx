/**
 * Tests for the Cost report's card scope (#954) and its fiscal-year indicator.
 *
 * Scope: the risk is not the filter itself but its blast radius — the metric
 * strip, the treemap and the table footer are all derived separately, so a
 * scope applied in the wrong place leaves them disagreeing with each other.
 *
 * Fiscal year: the server shows the current year only and names it; the page
 * must say which year that is and never ask for another.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { TOP_CARDS_UNGROUPED } from "./costSankeyFold";
import { installResizeObserver } from "@/test/dom";
import { isHiddenInPrint } from "@/test/hiddenInPrint";
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { createRef } from "react";
import i18n from "@/i18n";
import CostReport from "./CostReport";
import { cardColor, memberShade } from "./costColors";
import { CATEGORICAL_COLORS, CHART_CATEGORICAL, CHART_OTHER, COST_UNSPECIFIED, STATUS_COLORS } from "@/theme/tokens";

vi.mock("react-router", async () => {
  const actual = await vi.importActual("react-router");
  return {
    ...actual,
    useNavigate: () => vi.fn(),
    useSearchParams: () => [new URLSearchParams(), vi.fn()],
  };
});

vi.mock("@/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/api/client")>()), api: { get: vi.fn(), post: vi.fn(), upload: vi.fn() } }));
vi.mock("@/hooks/useMetamodel", () => ({ useMetamodel: vi.fn() }));
vi.mock("@/hooks/useSavedReport", () => ({ useSavedReport: vi.fn() }));
vi.mock("@/hooks/useThumbnailCapture", () => ({
  useThumbnailCapture: vi.fn(),
}));
vi.mock("@/hooks/useCurrency", () => ({
  // `fmt` is an Intl-style formatter object, not a function.
  useCurrency: () => ({
    fmt: { format: (v: number) => `$${v}` },
    fmtShort: (v: number) => `$${v}`,
    symbol: "$",
    currency: "USD",
    loading: false,
    invalidate: () => {},
  }),
}));
// jsdom has no canvas: the charts are the shared test double, and a test reads the option the page built.
vi.mock("@/components/charts/EChart", () => import("@/test/echartMock").then((m) => m.echartModule()));
vi.mock("./SaveReportDialog", () => ({ default: () => null }));
// The report hides everything behind `costs.view`.
let authPermissions: Record<string, boolean> = { "costs.view": true };
vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({ user: { permissions: authPermissions } }),
}));
vi.mock("@/components/CardDetailSidePanel", () => ({
  default: ({ cardId, open, container, onClose }: { cardId: string | null; open: boolean; container?: HTMLElement | null; onClose: () => void }) =>
    open ? (
      <div data-testid="side-panel" data-container={container ? "fullscreen" : "body"}>
        {cardId}
        <button type="button" onClick={onClose}>close panel</button>
      </div>
    ) : null,
}));
// The trend chart's own fetching is tested in CostTrendChart.test.tsx; here only the years it is given.
const trendYearsSeen: number[][] = []; // every `years` array the stub was rendered with
vi.mock("./CostTrendChart", () => ({
  default: ({
    years,
    currentFiscalYear,
    typeParam,
    components,
    labelOf,
    groupBy,
    cardFilters,
    scopeIds,
    refreshVersion,
    selection,
  }: {
    selection?: { kind: "card"; id: string } | { kind: "group"; keys: string[] };
    years: number[];
    currentFiscalYear: number;
    typeParam: string;
    components: string[];
    labelOf?: (key: string) => string;
    groupBy?: string;
    cardFilters?: string;
    scopeIds?: Set<string> | null;
    refreshVersion?: number;
  }) => {
    trendYearsSeen.push(years);
    return (
      <div
        data-testid="cost-trend-chart"
        data-refresh={refreshVersion}
        data-years={years.join(",")}
        data-current={currentFiscalYear}
        data-type={typeParam}
        data-group-by={groupBy ?? ""}
        data-card-filters={cardFilters ?? ""}
        data-components={components.join(",")}
        data-scope={scopeIds ? [...scopeIds].sort().join(",") : ""}
        data-selection={selection ? (selection.kind === "card" ? `card:${selection.id}` : `group:${selection.keys.join("+")}`) : ""}
        data-labels={components.map((c) => labelOf?.(c) ?? c).join(",")}
      />
    );
  },
}));

import { api } from "@/api/client";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useSavedReport } from "@/hooks/useSavedReport";
import { useThumbnailCapture } from "@/hooks/useThumbnailCapture";
import { echartState } from "@/test/echartMock";

const APP_TYPE = {
  key: "Application",
  label: "Application",
  icon: "apps",
  color: "#0f7eb5",
  is_hidden: false,
  has_hierarchy: true,
  fields_schema: [
    {
      section: "Costs",
      fields: [
        { key: "costTotalAnnual", label: "Total Annual Cost", type: "cost" },
      ],
    },
  ],
};

const ITC_TYPE = {
  key: "ITComponent",
  label: "IT Component",
  color: "#8e24aa",
  is_hidden: false,
  has_hierarchy: false,
  fields_schema: [
    {
      section: "Cost",
      fields: [
        { key: "costTotalAnnual", label: "Total Annual Cost", type: "cost" },
      ],
    },
  ],
};

/** crm → crm-web (child).  erp is a separate root. */
const HIERARCHY = [
  { id: "crm", name: "CRM", type: "Application", parent_id: null },
  { id: "crm-web", name: "CRM Web", type: "Application", parent_id: "crm" },
  { id: "erp", name: "ERP", type: "Application", parent_id: null },
];

const COST_ITEMS = [
  { id: "crm", name: "CRM", cost: 100, attributes: {} },
  { id: "crm-web", name: "CRM Web", cost: 20, attributes: {} },
  { id: "erp", name: "ERP", cost: 500, attributes: {} },
];

const CATALOGUE = [
  { id: "2", key: "support", label: "Support", sort_order: 2, archived: true, translations: {} },
  { id: "1", key: "licenses", label: "Licenses", sort_order: 1, archived: false, translations: {} },
];

/** `GET /reports/cost-filter-options`: Provider as a Related by facet. */
const FILTER_OPTIONS = {
  fields_schema: [],
  relation_types: [
    {
      key: "relProviderToApp",
      label: "provides",
      reverse_label: "is provided by",
      source_type_key: "Provider",
      target_type_key: "Application",
      other_type_key: "Provider",
    },
  ],
  groupable_types: { Provider: [{ id: "p1", name: "Acme" }] },
  tag_groups: [],
};
const ACME_FILTER = { Application: { relationFilters: { Provider: ["p1"] } } };
const ACME_PARAM = JSON.stringify({
  Application: {
    attrFilters: {},
    relationFilters: { Provider: ["p1"] },
    relSubtypeFilters: {},
    subtypeFilters: [],
    tagFilterIds: [],
    includeDescendants: false,
    filterFields: [],
    attrConditions: {},
    stakeholderFilters: {},
  },
});

let fyStart = 1;

/** The server echoes the REQUESTED year as `fiscal_year` (2026 when none is asked for). */
const requestedYear = (path: string) =>
  Number(new URL(path, "http://x").searchParams.get("fiscal_year") ?? 2026);

let consumedConfig: Record<string, unknown> | null = { view: "table" };

beforeEach(async () => {
  await i18n.changeLanguage("en");
  vi.clearAllMocks();
  echartState.reset();
  consumedConfig = { view: "table" };
  fyStart = 1;
  authPermissions = { "costs.view": true };

  vi.mocked(api.get).mockImplementation((path: string) => {
    if (path.startsWith("/reports/cost-treemap")) {
      return Promise.resolve({
        items: COST_ITEMS,
        total: 620,
        components: ["licenseCost", "serviceCost"],
        fiscal_year: requestedYear(path),
        current_fiscal_year: 2026,
        fiscal_year_start: fyStart,
      }) as never;
    }
    if (path.startsWith("/reports/cost-sankey")) {
      return Promise.resolve({
        nodes: [
          { id: "crm", name: "CRM", type: "Application" },
          { id: "db", name: "DB", type: "ITComponent" },
        ],
        links: [{ source: 0, target: 1, value: 100 }],
        total: 100,
        fiscal_year: requestedYear(path),
        current_fiscal_year: 2026,
        fiscal_year_start: fyStart,
      }) as never;
    }
    if (path.startsWith("/metamodel/cost-item-types")) {
      return Promise.resolve(CATALOGUE) as never;
    }
    if (path.startsWith("/reports/cost-filter-options")) return Promise.resolve(FILTER_OPTIONS) as never;
    // The scope hook's own hierarchy fetch.
    return Promise.resolve({
      items: HIERARCHY,
      total: HIERARCHY.length,
    }) as never;
  });

  vi.mocked(useMetamodel).mockReturnValue({
    types: [APP_TYPE, ITC_TYPE],
    relationTypes: [],
    loading: false,
    getType: (key: string) => (key === "Application" ? APP_TYPE : undefined),
    getRelationsForType: () => [],
    invalidateCache: vi.fn(),
  } as never);

  vi.mocked(useSavedReport).mockReturnValue({
    savedReport: null,
    savedReportName: null,
    saveDialogOpen: false,
    setSaveDialogOpen: vi.fn(),
    loadedConfig: null,
    consumeConfig: vi.fn(() => consumedConfig),
    resetSavedReport: vi.fn(),
    persistConfig: vi.fn(),
    resetAll: vi.fn(),
    reportType: "cost",
  } as never);

  vi.mocked(useThumbnailCapture).mockReturnValue({
    chartRef: createRef(),
    thumbnail: undefined,
    captureAndSave: vi.fn(),
  } as never);
});

// Application and IT Component with a single-select "tier" field, so the cost report can group by it.
const TIER_FIELD = {
  section: "General",
  fields: [{ key: "tier", label: "Tier", type: "single_select", options: [{ key: "gold", label: "Gold" }] }],
};
const withTier = (tp: typeof APP_TYPE) => ({ ...tp, fields_schema: [...tp.fields_schema, TIER_FIELD] });
const mockTierMetamodel = () => {
  const app = withTier(APP_TYPE);
  vi.mocked(useMetamodel).mockReturnValue({
    types: [app, withTier(ITC_TYPE)],
    relationTypes: [],
    loading: false,
    getType: (key: string) => (key === "Application" ? app : undefined),
    getRelationsForType: () => [],
    invalidateCache: vi.fn(),
  } as never);
};

function renderCost() {
  return render(
    <MemoryRouter>
      <CostReport />
    </MemoryRouter>,
  );
}

const chart = () => document.querySelector(".report-chart-area") as HTMLElement;
const toolbar = () => document.querySelector(".report-toolbar") as HTMLElement;

describe("CostReport scope filter", () => {
  it("offers both types in the combined scope picker", async () => {
    consumedConfig = { view: "table", cardTypeKey: "Application+ITComponent" };
    const defaultGet = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path: string, ...args: unknown[]) => {
      if (path.startsWith("/reports/cost-scope")) return Promise.resolve({ items: [...HIERARCHY, { id: "db", name: "DB", type: "ITComponent", parent_id: null }], total: 4 }) as never;
      return defaultGet(path, ...args as []) as never;
    });
    renderCost();
    await userEvent.click(await screen.findByText("All cards"));
    const dialog = await screen.findByRole("dialog");
    await userEvent.click((await within(dialog).findByRole("checkbox", { name: "CRM" })).closest('[role="button"]')!);
    await userEvent.click(within(dialog).getByRole("checkbox", { name: "DB" }).closest('[role="button"]')!);
    expect(within(dialog).getByRole("checkbox", { name: "CRM" })).toBeChecked();
    expect(within(dialog).getByRole("checkbox", { name: "DB" })).toBeChecked();
    await userEvent.click(within(dialog).getByRole("button", { name: /apply/i }));
    await waitFor(() => expect(within(toolbar()).getByText(/2 cards/)).toBeInTheDocument());
  });
  it("restores a mixed scope and resolves descendants on later pages", async () => {
    consumedConfig = { view: "table", cardTypeKey: "Application+ITComponent", scopeIds: ["root", "db"], fiscalYearParam: 2027 };
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-scope")) {
        const page = Number(new URL(path, "http://x").searchParams.get("page") ?? 1);
        return Promise.resolve(page === 1
          ? { items: [{ id: "root", name: "Root", type: "Application", parent_id: null }, { id: "db", name: "DB", type: "ITComponent", parent_id: null }], total: 3 }
          : { items: [{ id: "crm", name: "CRM", type: "Application", parent_id: "root" }], total: 3 }) as never;
      }
      if (path.startsWith("/reports/cost-treemap")) return Promise.resolve({ items: [...COST_ITEMS, { id: "db", name: "DB", cost: 40, attributes: {} }], total: 660, components: ["licenseCost"], fiscal_year: 2027, current_fiscal_year: 2026, fiscal_year_start: 1 }) as never;
      if (path.startsWith("/reports/cost-sankey")) return Promise.resolve({ nodes: [], links: [], total: 0 }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve([]) as never;
    });
    renderCost();
    await waitFor(() => expect(within(chart()).getAllByText("CRM").length).toBeGreaterThan(0));
    expect(within(chart()).queryByText("ERP")).not.toBeInTheDocument();
    expect(within(chart()).getAllByText("DB").length).toBeGreaterThan(0);
    expect(within(chart()).getAllByText("$140").length).toBeGreaterThan(0);
    expect(await screen.findByTestId("cost-trend-chart")).toHaveAttribute("data-scope", "crm,db,root");
    await userEvent.click(typeButton("IT Component"));
    await waitFor(() => expect(vi.mocked(useSavedReport).mock.results.at(-1)?.value.persistConfig).toHaveBeenLastCalledWith(expect.objectContaining({ scopeIds: ["root"] })));
    await userEvent.click(typeButton("IT Component"));
    await waitFor(() => expect(vi.mocked(useSavedReport).mock.results.at(-1)?.value.persistConfig).toHaveBeenLastCalledWith(expect.objectContaining({ scopeIds: ["root", "db"] })));
    expect(vi.mocked(api.get).mock.calls.some(([path]) => String(path).startsWith("/reports/cost-scope") && new URL(String(path), "http://x").searchParams.get("page") === "2")).toBe(true);
  });

  it("does not show unfiltered totals while a saved hierarchy is pending or fails", async () => {
    consumedConfig = { view: "table", scopeIds: ["crm"] };
    let rejectHierarchy!: (reason: Error) => void;
    const hierarchy = new Promise<never>((_, reject) => { rejectHierarchy = reject; });
    const defaultGet = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path: string, ...args: unknown[]) =>
      path.startsWith("/reports/cost-scope") ? hierarchy : defaultGet(path, ...args as []) as never,
    );
    renderCost();
    await waitFor(() => expect(api.get).toHaveBeenCalledWith(expect.stringContaining("/reports/cost-scope"), expect.anything()));
    expect(screen.queryByText("$620")).not.toBeInTheDocument();
    await act(async () => rejectHierarchy(new Error("offline")));
    expect(screen.queryByText("$620")).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: /retry/i })).toBeInTheDocument();
  });

  it("includes every card when unscoped", async () => {
    renderCost();
    await waitFor(() =>
      expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0),
    );
    expect(within(chart()).getAllByText("CRM").length).toBeGreaterThan(0);
    expect(within(toolbar()).getByText("All cards")).toBeInTheDocument();
  });

  it("narrows to the scoped subtree, and the total follows it", async () => {
    // Scoping to CRM keeps CRM + CRM Web (120) and drops ERP's 500 — the whole
    // point being that the metric strip must not keep reporting 620.
    consumedConfig = { view: "table", scopeIds: ["crm"] };
    renderCost();

    await waitFor(() =>
      expect(within(chart()).getAllByText("CRM").length).toBeGreaterThan(0),
    );
    expect(within(chart()).getAllByText("CRM Web").length).toBeGreaterThan(0);
    expect(within(chart()).queryByText("ERP")).not.toBeInTheDocument();
    await waitFor(() =>
      expect(within(chart()).getAllByText("$120").length).toBeGreaterThan(0),
    );
    expect(within(chart()).queryByText("$620")).not.toBeInTheDocument();
  });

  it("issues no hierarchy request while unscoped", async () => {
    renderCost();
    await waitFor(() =>
      expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0),
    );

    const cardCalls = vi
      .mocked(api.get)
      .mock.calls.filter(([path]) => String(path).startsWith("/cards"));
    expect(cardCalls).toHaveLength(0);
    expect(vi.mocked(api.get).mock.calls.some(([path]) => String(path).startsWith("/reports/cost-scope"))).toBe(false);
  });

  it("drops a scoped id whose card no longer exists", async () => {
    consumedConfig = { view: "table", scopeIds: ["deleted-app"] };
    renderCost();

    await waitFor(() =>
      expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0),
    );
    expect(within(toolbar()).getByText("All cards")).toBeInTheDocument();
  });
});

const treemapPaths = () =>
  vi
    .mocked(api.get)
    .mock.calls.map(([path]) => String(path))
    .filter((path) => path.startsWith("/reports/cost-treemap"));
const hasYear = (y: string) => (path: string) => path.includes(`fiscal_year=${y}`);

// The fiscal-year row: one slider step per year, oldest first. Previous/Next move one step.
const yearSlider = () => screen.findByRole("slider", { name: "Fiscal year" });
const prevYear = () => userEvent.click(screen.getByRole("button", { name: "Previous fiscal year" }));
const nextYear = () => userEvent.click(screen.getByRole("button", { name: "Next fiscal year" }));

// The slider measures its track with a ResizeObserver, which jsdom lacks.
let restoreResizeObserver: () => void;
beforeEach(() => {
  restoreResizeObserver = installResizeObserver();
});
afterEach(() => restoreResizeObserver());

describe("CostReport fiscal year", () => {
  it("the steps are the fiscal year options in order", async () => {
    renderCost();
    const slider = await yearSlider();
    expect(slider).toHaveAttribute("aria-valuemin", "2022");
    expect(slider).toHaveAttribute("aria-valuemax", "2027");
    // Exactly the six step labels, in order.
    expect(screen.getAllByText(/^FY\d\d$/).map((el) => el.textContent)).toEqual([
      "FY22",
      "FY23",
      "FY24",
      "FY25",
      "FY26",
      "FY27",
    ]);
    expect(slider).toHaveAttribute("aria-valuenow", "2026");
    // Between the toolbar and the summary strip.
    expect(
      slider.compareDocumentPosition(screen.getByText("Total Cost")) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
    expect(
      toolbar().compareDocumentPosition(slider) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("the year row is hidden in print (the year is in the parameters line)", async () => {
    renderCost();
    const slider = await yearSlider();
    expect(isHiddenInPrint(slider)).toBe(true);
    expect(isHiddenInPrint(screen.getByText("Total Cost"))).toBe(false);
  });

  it("the old drop-down and the chip are gone", async () => {
    renderCost();
    await yearSlider();
    expect(screen.queryByTestId("cost-fiscal-year")).toBeNull();
    expect(within(toolbar()).queryByText(/Fiscal year/)).toBeNull(); // the print-only parameters line keeps its own label
    expect(screen.queryByRole("combobox", { name: /fiscal year/i })).toBeNull();
  });

  it("names the current fiscal year the figures are for", async () => {
    renderCost();
    expect(await yearSlider()).toHaveAttribute("aria-valuetext", "FY26 - Current");
    expect(document.querySelector(".report-print-params")).toHaveTextContent("FY26 - Current");
  });

  it("names the year the same whatever month the fiscal year starts in", async () => {
    fyStart = 10;
    renderCost();
    expect(await yearSlider()).toHaveAttribute("aria-valuetext", "FY26 - Current");
  });

  it("names a picked past year without a suffix, on the slider and in the parameters line", async () => {
    renderCost();
    await yearSlider();
    await prevYear();
    await waitFor(() =>
      expect(screen.getByRole("slider", { name: "Fiscal year" })).toHaveAttribute(
        "aria-valuetext",
        "FY25",
      ),
    );
    const params = document.querySelector(".report-print-params");
    expect(params).toHaveTextContent("FY25");
    expect(params).not.toHaveTextContent("FY25 - ");
  });

  it("never asks the server for a particular year until one is chosen", async () => {
    renderCost();
    await yearSlider();
    expect(treemapPaths().length).toBeGreaterThan(0);
    for (const path of treemapPaths()) expect(path).not.toContain("fiscal_year");
  });

  it("choosing a step sets the request fiscal_year", async () => {
    renderCost();
    await yearSlider();
    await prevYear();
    await waitFor(() => expect(treemapPaths().some(hasYear("2025"))).toBe(true));
    vi.mocked(api.get).mockClear();
    await nextYear(); // back on the current year, whose answer is loaded
    await waitFor(() => expect(screen.getByRole("slider", { name: "Fiscal year" })).toHaveAttribute("aria-valuenow", "2026"));
    expect(treemapPaths()).toHaveLength(0);
    await nextYear(); // the forecast year
    await waitFor(() => expect(treemapPaths().some(hasYear("2027"))).toBe(true));
  });

  it("previous/next and the arrow keys change the year", async () => {
    renderCost();
    const slider = await yearSlider();
    await prevYear();
    await waitFor(() => expect(treemapPaths().some(hasYear("2025"))).toBe(true));
    slider.focus();
    fireEvent.keyDown(slider, { key: "ArrowLeft" });
    await waitFor(() => expect(slider).toHaveAttribute("aria-valuenow", "2024"));
    await waitFor(() => expect(treemapPaths().some(hasYear("2024"))).toBe(true));
    const loaded = treemapPaths().length;
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    fireEvent.keyDown(slider, { key: "ArrowRight" });
    // Two steps right of 2024 is the current year, whose answer is loaded: no request.
    await waitFor(() => expect(slider).toHaveAttribute("aria-valuenow", "2026"));
    expect(treemapPaths()).toHaveLength(loaded);
  });

  it("keeps the steps anchored on the current year after picking a past year", async () => {
    renderCost();
    const slider = await yearSlider();
    await prevYear();
    await prevYear();
    await waitFor(() => expect(slider).toHaveAttribute("aria-valuetext", "FY24"));
    expect(slider).toHaveAttribute("aria-valuemin", "2022");
    expect(slider).toHaveAttribute("aria-valuemax", "2027");
  });

  it("a saved report restores its year onto the slider", async () => {
    consumedConfig = { view: "table", fiscalYearParam: 2027 };
    renderCost();
    const slider = await yearSlider();
    await waitFor(() => expect(slider).toHaveAttribute("aria-valuenow", "2027"));
    expect(slider).toHaveAttribute("aria-valuetext", "FY27 - Forecast");
    expect(treemapPaths().some(hasYear("2027"))).toBe(true);
  });

  it("opens on Current when a saved year equals the current year", async () => {
    consumedConfig = { view: "table", fiscalYearParam: 2026 };
    renderCost();
    const slider = await yearSlider();
    await waitFor(() => expect(slider).toHaveAttribute("aria-valuenow", "2026"));
    expect(treemapPaths().some((p) => !p.includes("fiscal_year"))).toBe(true);
  });

  it("a saved year older than the steps falls back to current", async () => {
    consumedConfig = { view: "table", fiscalYearParam: 2010 };
    renderCost();
    const slider = await yearSlider();
    await waitFor(() => expect(slider).toHaveAttribute("aria-valuenow", "2026"));
    expect(treemapPaths().some((p) => !p.includes("fiscal_year"))).toBe(true);
  });

  it("the forecast year shows the forecast banner as before", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await yearSlider();
    expect(screen.queryByTestId("cost-trend-chart")).toBeNull();
    await nextYear();
    expect(await screen.findByTestId("cost-trend-chart")).toBeInTheDocument();
  });
});

const typeButton = (name: string) =>
  within(screen.getByRole("group", { name: /card type/i })).getByRole("button", { name });
const lastTreemapType = () =>
  new URL(treemapPaths().at(-1)!, "http://x").searchParams.get("type");

describe("CostReport card type toggle buttons", () => {
  it("offers Application and IT Component as two buttons, only Application on", async () => {
    renderCost();
    await screen.findByRole("group", { name: /card type/i });
    const names = within(screen.getByRole("group", { name: /card type/i }))
      .getAllByRole("button")
      .map((b) => b.textContent);
    expect(names).toEqual(["Application", "IT Component"]);
    expect(typeButton("Application")).toHaveAttribute("aria-pressed", "true");
    expect(typeButton("IT Component")).toHaveAttribute("aria-pressed", "false");
  });

  it("only IT Component on requests ITComponent", async () => {
    renderCost();
    await screen.findByRole("group", { name: /card type/i });
    await userEvent.click(typeButton("IT Component"));
    await userEvent.click(typeButton("Application"));
    await waitFor(() => expect(lastTreemapType()).toBe("ITComponent"));
    expect(typeButton("Application")).toHaveAttribute("aria-pressed", "false");
  });

  it("both on requests the combined type, only Application on requests Application", async () => {
    renderCost();
    await screen.findByRole("group", { name: /card type/i });
    await userEvent.click(typeButton("IT Component"));
    await waitFor(() => expect(lastTreemapType()).toBe("Application,ITComponent"));
    await userEvent.click(typeButton("IT Component"));
    await waitFor(() => expect(lastTreemapType()).toBe("Application"));
  });

  it("the last active button cannot be turned off", async () => {
    renderCost();
    await screen.findByRole("group", { name: /card type/i });
    await userEvent.click(typeButton("Application"));
    expect(typeButton("Application")).toHaveAttribute("aria-pressed", "true");
    expect(typeButton("IT Component")).toHaveAttribute("aria-pressed", "false");
  });

  it("a user who may read only one type sees one button, always on", async () => {
    vi.mocked(useMetamodel).mockReturnValue({
      types: [APP_TYPE],
      relationTypes: [],
      loading: false,
      getType: () => APP_TYPE,
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
    renderCost();
    await screen.findByRole("group", { name: /card type/i });
    const buttons = within(screen.getByRole("group", { name: /card type/i })).getAllByRole("button");
    expect(buttons).toHaveLength(1);
    await userEvent.click(buttons[0]);
    expect(buttons[0]).toHaveAttribute("aria-pressed", "true");
  });

  it("a saved report with the combined key reopens with both buttons on", async () => {
    consumedConfig = { view: "table", cardTypeKey: "Application+ITComponent" };
    renderCost();
    await screen.findByRole("group", { name: /card type/i });
    expect(typeButton("Application")).toHaveAttribute("aria-pressed", "true");
    expect(typeButton("IT Component")).toHaveAttribute("aria-pressed", "true");
  });
});

describe("CostReport card-type selector and Sankey view", () => {
  it("renders a Sankey toggle button and switches the panel on click", async () => {
    const { findByRole, findByTestId } = renderCost();
    await waitFor(() =>
      expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0),
    );
    const sankeyBtn = await findByRole("button", {
      name: /sankey chart view/i,
    });
    await userEvent.click(sankeyBtn);
    expect(await findByTestId("cost-sankey-panel")).toBeInTheDocument();
  });

  it("renders cost item, group and card nodes from the payload, groups between", async () => {
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes: [
            { id: "item:costTotalAnnual", name: "Licences", type: "CostItem" },
            { id: "group:EMEA", name: "EMEA", type: "Group" },
            { id: "crm", name: "CRM", type: "Application" },
          ],
          links: [
            { source: 0, target: 1, value: 100 },
            { source: 1, target: 2, value: 100 },
          ],
          total: 100,
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      return Promise.resolve({ items: COST_ITEMS, total: 620, fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 }) as never;
    });
    const { findByTestId, findByRole } = renderCost();
    await userEvent.click(await findByRole("button", { name: /sankey chart view/i }));
    await findByTestId("cost-sankey-panel");
    const s = echartState.last().option.series[0];
    const label = (id: string) => s.label.formatter({ name: id }).replace(/^\{cardIdentity\|[^}]*\} /, "");
    const ids: string[] = s.data.map((d: { name: string }) => d.name);
    // Item and group nodes are named for what they are; the flow runs item -> group -> card.
    expect(ids.map(label)).toEqual(["Total Annual Cost", "EMEA", "CRM · Application"]);
    expect(s.links.map((l: { source: string; target: string }) => [label(l.source), label(l.target)])).toEqual([
      ["Total Annual Cost", "EMEA"],
      ["EMEA", "CRM · Application"],
    ]);
    const fill = (id: string) => s.data.find((d: { name: string }) => d.name === id).itemStyle.color;
    expect(fill(ids[0])).not.toBe(fill(ids[1]));
  });

  it("shows the no-data message for an empty Sankey payload", async () => {
    vi.mocked(api.get).mockImplementation((path: string) =>
      Promise.resolve(
        path.startsWith("/reports/cost-sankey")
          ? { nodes: [], links: [], total: 0, fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 }
          : { items: COST_ITEMS, total: 620, fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 },
      ) as never,
    );
    const { findByText, findByRole } = renderCost();
    await userEvent.click(await findByRole("button", { name: /sankey chart view/i }));
    expect(await findByText("No cost data found.")).toBeInTheDocument();
  });

  it("no longer renders the cost-source (aggregate) control", async () => {
    const { queryByLabelText } = renderCost();
    await waitFor(() =>
      expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0),
    );
    expect(queryByLabelText(/cost source/i)).not.toBeInTheDocument();
  });
});

describe("CostReport custom columns", () => {
  it("offers every field of the current card type, in table view", async () => {
    vi.mocked(useMetamodel).mockReturnValue({
      types: [
        {
          ...APP_TYPE,
          fields_schema: [
            {
              section: "Extra",
              fields: [{ key: "alias", label: "Alias", type: "text" }],
            },
            ...APP_TYPE.fields_schema,
          ],
        },
        ITC_TYPE,
      ],
      relationTypes: [],
      loading: false,
      getType: (key: string) => (key === "Application" ? APP_TYPE : undefined),
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
    const { findByRole } = renderCost();
    await waitFor(() =>
      expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0),
    );
    await userEvent.click(await screen.findByRole("button", { name: /table view/i }));
    const picker = await findByRole("combobox", { name: /columns/i });
    await userEvent.click(picker);
    const options = (await screen.findAllByRole("option")).map((o) => o.textContent);
    expect(options).toContain("Total Annual Cost");
  });

  it("does not offer extension-typed (object) fields in the Columns menu", async () => {
    vi.mocked(useMetamodel).mockReturnValue({
      types: [
        {
          ...APP_TYPE,
          fields_schema: [
            ...APP_TYPE.fields_schema,
            {
              section: "Licensing",
              fields: [
                { key: "licensedUsers", label: "Licensed users", type: "ext.licensing.multivalue" },
                { key: "alias", label: "Alias", type: "text" },
              ],
            },
          ],
        },
        ITC_TYPE,
      ],
      relationTypes: [],
      loading: false,
      getType: () => APP_TYPE,
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
    consumedConfig = { view: "table", extraColumns: ["licensedUsers"] };
    renderCost();
    const picker = await screen.findByRole("combobox", { name: /columns/i });
    // The saved extension column is pruned.
    await waitFor(() => expect(picker).not.toHaveTextContent("1"));
    await userEvent.click(picker);
    const options = (await screen.findAllByRole("option")).map((o) => o.textContent);
    expect(options).toContain("Alias");
    expect(options).not.toContain("Licensed users");
  });

  it("persists and restores picked columns", async () => {
    consumedConfig = { view: "table", extraColumns: ["costTotalAnnual"] };
    renderCost();
    await waitFor(() =>
      expect(
        within(toolbar()).getByRole("combobox", { name: /columns/i }),
      ).toHaveTextContent("1"),
    );
  });

  it("renders picked columns in pick order, not picker order", async () => {
    vi.mocked(useMetamodel).mockReturnValue({
      types: [
        {
          ...APP_TYPE,
          fields_schema: [
            ...APP_TYPE.fields_schema,
            {
              section: "Extra",
              fields: [{ key: "alias", label: "Alias", type: "text" }],
            },
          ],
        },
        ITC_TYPE,
      ],
      relationTypes: [],
      loading: false,
      getType: () => APP_TYPE,
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
    consumedConfig = {
      view: "table",
      extraColumns: ["costTotalAnnual", "alias"],
    };
    renderCost();
    await screen.findByRole("table");
    const headers = screen
      .getAllByRole("columnheader")
      .map((h) => h.textContent);
    expect(headers.indexOf("Total Annual Cost")).toBeLessThan(
      headers.indexOf("Alias"),
    );
  });

  it("drops a picked column the new type does not define", async () => {
    vi.mocked(useMetamodel).mockReturnValue({
      types: [
        {
          ...APP_TYPE,
          fields_schema: [
            ...APP_TYPE.fields_schema,
            {
              section: "Extra",
              fields: [{ key: "alias", label: "Alias", type: "text" }],
            },
          ],
        },
        ITC_TYPE,
      ],
      relationTypes: [],
      loading: false,
      getType: (key: string) =>
        key === "Application" ? APP_TYPE : key === "ITComponent" ? ITC_TYPE : undefined,
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
    consumedConfig = { view: "table", extraColumns: ["alias"] };
    renderCost();
    await screen.findByRole("table");
    expect(screen.getByRole("columnheader", { name: "Alias" })).toBeInTheDocument();
    await userEvent.click(typeButton("IT Component"));
    await userEvent.click(typeButton("Application"));
    await waitFor(() =>
      expect(screen.queryByRole("columnheader", { name: "Alias" })).not.toBeInTheDocument(),
    );
  });
});

describe("CostReport trend chart", () => {
  const ready = async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
  };
  // From the current year, one step: the forecast is next, FY25 is previous.
  const pickYear = async (name: string) => {
    await yearSlider();
    await (name.includes("Forecast") ? nextYear() : prevYear());
  };
  const yearText = () => screen.getByRole("slider", { name: "Fiscal year" });

  it("chart hidden on Current and on a past year", async () => {
    await ready();
    expect(screen.queryByTestId("cost-trend-chart")).not.toBeInTheDocument();
    await pickYear("FY25");
    await waitFor(() =>
      expect(yearText()).toHaveAttribute("aria-valuetext", "FY25"),
    );
    expect(screen.queryByTestId("cost-trend-chart")).not.toBeInTheDocument();
  });

  it("chart shown on Forecast with the components, five past years oldest first", async () => {
    await ready();
    await pickYear("FY27 - Forecast");
    const trend = await screen.findByTestId("cost-trend-chart");
    expect(trend).toHaveAttribute("data-years", "2022,2023,2024,2025,2026,2027");
    expect(trend).toHaveAttribute("data-current", "2026");
    // A cost-item type stacks the catalogue's items in sort_order, archived ones included.
    expect(trend).toHaveAttribute("data-components", "licenses,support");
  });

  it.each([
    ["chart", () => screen.getByRole("img", { name: "Running costs" })],
    ["sankey", () => screen.getByTestId("cost-sankey-panel")],
    ["table", () => screen.getByRole("table")],
  ] as const)("renders the trend above the %s view", async (view, panel) => {
    consumedConfig = { view, fiscalYearParam: 2027 };
    renderCost();
    const trend = await screen.findByTestId("cost-trend-chart");
    await waitFor(() => expect(panel()).toBeInTheDocument());
    expect(trend.compareDocumentPosition(panel()) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it("labels the components from the report's catalogue labels, not the raw keys", async () => {
    const base = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path: string, ...rest: never[]) => {
      const r = (await base(path, ...rest)) as Record<string, unknown>;
      return path.startsWith("/reports/cost-treemap")
        ? {
            ...r,
            components: ["lic", "archivedItem"],
            item_labels: {
              lic: { label: "Licences", translations: { it: "Licenze" } },
              archivedItem: { label: "Legacy support", translations: {} },
            },
          }
        : r;
    });
    await ready();
    await pickYear("FY27 - Forecast");
    const trend = await screen.findByTestId("cost-trend-chart");
    // The catalogue (not the response's components) decides the bars; its labels name them.
    expect(trend).toHaveAttribute("data-labels", "Licenses,Support");
  });

  it("chart hidden when the catalogue is empty and the response carries no components", async () => {
    const baseCat = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path: string, ...rest: never[]) =>
      path.startsWith("/metamodel/cost-item-types") ? ([] as never) : baseCat(path, ...rest),
    );
    const base = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path: string, ...rest: never[]) => {
      const r = (await base(path, ...rest)) as Record<string, unknown>;
      return path.startsWith("/reports/cost-treemap") ? { ...r, components: [] } : r;
    });
    await ready();
    await pickYear("FY27 - Forecast");
    await waitFor(() =>
      expect(yearText()).toHaveAttribute("aria-valuetext", "FY27 - Forecast"),
    );
    expect(screen.queryByTestId("cost-trend-chart")).not.toBeInTheDocument();
  });

  it("passes the group-by to the trend chart", async () => {
    const grouped = {
      ...APP_TYPE,
      fields_schema: [
        ...APP_TYPE.fields_schema,
        {
          section: "General",
          fields: [
            {
              key: "tier",
              label: "Tier",
              type: "single_select",
              options: [{ key: "gold", label: "Gold" }],
            },
          ],
        },
      ],
    };
    vi.mocked(useMetamodel).mockReturnValue({
      types: [grouped, ITC_TYPE],
      relationTypes: [],
      loading: false,
      getType: (key: string) => (key === "Application" ? grouped : undefined),
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
    consumedConfig = { view: "chart", fiscalYearParam: 2027, groupBy: "field:tier" };
    renderCost();
    await screen.findByTestId("cost-trend-chart");
    expect(screen.getByTestId("cost-trend-chart")).toHaveAttribute("data-group-by", "field:tier");
  });

  it("chart refetches when the card type changes", async () => {
    await ready();
    await pickYear("FY27 - Forecast");
    expect(await screen.findByTestId("cost-trend-chart")).toHaveAttribute("data-type", "Application");
    await userEvent.click(typeButton("IT Component"));
    await userEvent.click(typeButton("Application"));
    await waitFor(() =>
      expect(screen.getByTestId("cost-trend-chart")).toHaveAttribute("data-type", "ITComponent"),
    );
    expect(
      vi.mocked(api.get).mock.calls.some(
        ([p]) => String(p).startsWith("/reports/cost-treemap") && String(p).includes("type=ITComponent"),
      ),
    ).toBe(true);
  });

  it("treemap fills the panel in fullscreen and is 450 high otherwise", async () => {
    await ready();
    const style = () => echartState.last().style;
    expect(style()).toEqual({ height: 450 });
    const panel = screen.getByTestId("fullscreen-panel");
    Object.defineProperty(document, "fullscreenElement", { value: panel, configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(style()).toEqual({ flex: 1, minHeight: 0 });
    Object.defineProperty(document, "fullscreenElement", { value: null, configurable: true });
    await act(async () => {
      document.dispatchEvent(new Event("fullscreenchange"));
    });
    expect(style()).toEqual({ height: 450 });
  });
});


describe("CostReport Sankey from per-card costs", () => {
  const NODES = [
    { id: "item:lic", name: "Licences", type: "CostItem" },
    { id: "item:host", name: "Hosting", type: "CostItem" },
    { id: "group:G", name: "G", type: "Group" },
    { id: "crm", name: "CRM", type: "Application", cost: 100, costs: { lic: 100 } },
    { id: "erp", name: "ERP", type: "Application", cost: 100, costs: { host: 100 } },
  ];
  const LINKS = [
    { source: 0, target: 2, value: 100 },
    { source: 1, target: 2, value: 100 },
    { source: 2, target: 3, value: 100 },
    { source: 2, target: 4, value: 100 },
  ];
  const mockSankey = (nodes = NODES, links = LINKS) =>
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes,
          links,
          total: 200,
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
  type Seen = {
    nodes: { name: string }[];
    links: { source: number; target: number; value: number }[];
  };
  // The Sankey option names a node by its id; its label formatter maps back to the card's name.
  const sankeySeen = (): Seen => {
    const s = echartState.last().option.series[0];
    const ids: string[] = s.data.map((d: { name: string }) => d.name);
    return {
      // a card prints "Name · Type": the tests below read the name
      nodes: ids.map((id) => ({ name: s.label.formatter({ name: id }).replace(/^\{cardIdentity\|[^}]*\} /, "").replace(/ · .*$/, "") })),
      links: s.links.map((l: { source: string; target: string; value: number }) => ({
        source: ids.indexOf(l.source),
        target: ids.indexOf(l.target),
        value: l.value,
      })),
    };
  };
  const flow = (d: Seen, from: string, to: string) =>
    d.links.find((l) => d.nodes[l.source].name === from && d.nodes[l.target].name === to)?.value;

  it("paints each cost-item node as the card's Costs section does: catalogue colour, grey when archived", async () => {
    consumedConfig = { view: "sankey" };
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes: [
            { id: "item:support", name: "Support", type: "CostItem" },
            { id: "item:licenses", name: "Licenses", type: "CostItem" },
            { id: "item:__other__", name: "__other__", type: "CostItem" },
            { id: "crm", name: "CRM", type: "Application", cost: 3, costs: { licenses: 1, support: 1, __other__: 1 } },
          ],
          links: [
            { source: 0, target: 3, value: 1 },
            { source: 1, target: 3, value: 1 },
            { source: 2, target: 3, value: 1 },
          ],
          total: 3,
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(echartState.last().option.series[0].data.length).toBe(4));
    const s = echartState.last().option.series[0];
    const data = s.data as { name: string; itemStyle: { color: string } }[];
    // catalogue order (licenses, support), the residual last
    expect(data.slice(0, 3).map((d) => d.name)).toEqual(["item:licenses", "item:support", "item:__other__"]);
    const colour = (id: string) => data.find((d) => d.name === id)!.itemStyle.color;
    expect(colour("item:licenses")).toBe(CATEGORICAL_COLORS[0]);
    expect(colour("item:support")).toBe(STATUS_COLORS.neutral);
    expect(colour("item:__other__")).toBe(CHART_OTHER.light);
  });

  it("keeps the residual cost item last while the catalogue is still loading", async () => {
    consumedConfig = { view: "sankey" };
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes: [
            { id: "item:lic", name: "Licences", type: "CostItem" },
            { id: "item:__other__", name: "__other__", type: "CostItem" },
            { id: "crm", name: "CRM", type: "Application", cost: 2, costs: { lic: 1, __other__: 1 } },
          ],
          links: [
            { source: 0, target: 2, value: 1 },
            { source: 1, target: 2, value: 1 },
          ],
          total: 2,
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return new Promise(() => {}) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(echartState.last().option.series[0].data.length).toBe(3));
    const names = echartState.last().option.series[0].data.map((d: { name: string }) => d.name);
    expect(names.slice(0, 2)).toEqual(["item:lic", "item:__other__"]);
  });

  it("re-sums the item -> group flows over the cards the scope keeps", async () => {
    consumedConfig = { view: "sankey", scopeIds: ["crm"] };
    mockSankey();
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => {
      const d = sankeySeen();
      expect(d.nodes.map((n) => n.name)).not.toContain("Hosting");
    });
    const d = sankeySeen();
    expect(d.links).toHaveLength(2);
    expect(flow(d, "Licences", "G")).toBe(100);
    expect(flow(d, "G", "CRM")).toBe(100);
  });

  it("names a cost item from the report's labels even when the schema does not know the key", async () => {
    consumedConfig = { view: "sankey" };
    await i18n.changeLanguage("it");
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes: [
            { id: "item:lic", name: "lic", type: "CostItem" },
            { id: "item:old", name: "old", type: "CostItem" },
            { id: "crm", name: "CRM", type: "Application", cost: 150, costs: { lic: 100, old: 50 } },
          ],
          links: [
            { source: 0, target: 2, value: 100 },
            { source: 1, target: 2, value: 50 },
          ],
          total: 150,
          item_labels: {
            lic: { label: "Licences", translations: { it: "Licenze" } },
            old: { label: "Legacy", translations: {} },
          },
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => {
      const d = sankeySeen();
      expect(d.nodes.map((n) => n.name)).toEqual(expect.arrayContaining(["Licenze", "Legacy"]));
    });
    expect(sankeySeen().nodes.map((n) => n.name)).not.toContain("lic");
    await i18n.changeLanguage("en");
  });

  it("keeps in = out for every group when unscoped", async () => {
    consumedConfig = { view: "sankey" };
    mockSankey();
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    const d = sankeySeen();
    const g = d.nodes.findIndex((n) => n.name === "G");
    const sum = (f: (l: Seen["links"][number]) => boolean) =>
      d.links.filter(f).reduce((n, l) => n + l.value, 0);
    expect(sum((l) => l.target === g)).toBe(sum((l) => l.source === g));
  });

  it("fills the summary tiles from the kept card nodes in Sankey view", async () => {
    consumedConfig = { view: "sankey" };
    mockSankey(
      [
        { id: "item:lic", name: "Licences", type: "CostItem" },
        { id: "crm", name: "CRM", type: "Application", cost: 100, costs: { lic: 100 } },
        { id: "erp", name: "ERP", type: "Application", cost: 50, costs: { lic: 50 } },
      ],
      [
        { source: 0, target: 1, value: 100 },
        { source: 0, target: 2, value: 50 },
      ],
    );
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    const tile = (label: string) =>
      screen.getByText(label).closest(".MuiPaper-root") as HTMLElement;
    expect(within(tile("Total Cost")).getByText("$150")).toBeInTheDocument();
    expect(within(tile("Items")).getByText("2")).toBeInTheDocument();
    expect(within(tile("Top Cost Driver")).getByText("CRM")).toBeInTheDocument();
  });
});

describe("CostReport cost-type selector", () => {
  it("shows the cost-type selector with TCO and the catalogue items", async () => {
    renderCost();
    const select = await screen.findByLabelText("Cost Field");
    await userEvent.click(select);
    const options = (await screen.findAllByRole("option")).map((o) => o.textContent);
    expect(options).toEqual(["TCO", "Licenses", "Support"]);
  });

  it("offers no Initiative type", async () => {
    renderCost();
    await screen.findByLabelText("Cost Field");
    expect(screen.queryByText("Initiative")).not.toBeInTheDocument();
  });

  it("printParams lists the cost type", async () => {
    renderCost();
    await waitFor(() => {
      const labels = Array.from(document.querySelectorAll(".report-print-params > *")).map(
        (n) => n.textContent,
      );
      expect(labels.join("|")).toContain("Cost Field");
    });
  });
});

describe("CostReport per-card breakdown request", () => {
  const sankeyCalls = () =>
    vi.mocked(api.get).mock.calls.map(([p]) => String(p)).filter((p) => p.startsWith("/reports/cost-sankey"));

  it("fetches the TCO breakdown from the Sankey endpoint in the table view", async () => {
    consumedConfig = { view: "table" };
    renderCost();
    await waitFor(() => expect(sankeyCalls().length).toBeGreaterThan(0));
    expect(sankeyCalls()[0]).toContain("cost_field=costTotalAnnual");
    expect(sankeyCalls()[0]).toContain("type=Application");
  });

  it("does not fetch it in the treemap view before a drill", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    expect(sankeyCalls()).toHaveLength(0);
  });
});

describe("CostReport reuses data between views", () => {
  const reportCalls = (endpoint: string) => vi.mocked(api.get).mock.calls.filter(([path]) => String(path).startsWith(`/reports/${endpoint}?`));
  const switchView = async (value: string) => {
    await userEvent.click(document.querySelector(`button[value="${value}"]`)!);
  };

  it.each(["", "field:tier"])("reuses the chart and table detail for a round trip through every view (%s)", async (groupBy) => {
    mockTierMetamodel();
    const original = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) => {
      if (String(path).startsWith("/reports/cost-sankey?")) return Promise.resolve({
        nodes: [{ id: "erp", name: "ERP", type: "Application", cost: 500, costs: { licenses: 321, support: 179 } }],
        links: [], total: 500, fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1,
      }) as never;
      return original(path, options);
    });
    consumedConfig = { view: "chart", groupBy };
    renderCost();
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    const treemapCount = reportCalls("cost-treemap").length;
    await switchView("table");
    await screen.findByRole("columnheader", { name: "TCO" });
    await waitFor(() => expect(within(chart()).getAllByText("$321").length).toBeGreaterThan(0));
    const detailCount = reportCalls("cost-sankey").length;
    expect(reportCalls("cost-treemap")).toHaveLength(treemapCount);
    await switchView("sankey");
    await screen.findByTestId("cost-sankey-panel");
    await switchView("chart");
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    await switchView("table");
    await screen.findByRole("columnheader", { name: "TCO" });
    expect(reportCalls("cost-treemap")).toHaveLength(treemapCount);
    expect(reportCalls("cost-sankey")).toHaveLength(detailCount);
    for (const endpoint of ["cost-treemap", "cost-sankey"]) {
      const matching = reportCalls(endpoint).filter(([path]) => (new URL(String(path), "http://test").searchParams.get("group_by") ?? "") === groupBy);
      expect(matching).toHaveLength(1);
    }
  });

  it("shares a table detail request that is still running when switching to Sankey", async () => {
    consumedConfig = { view: "chart" };
    const original = vi.mocked(api.get).getMockImplementation()!;
    let resolveDetail!: (value: unknown) => void;
    vi.mocked(api.get).mockImplementation((path, options) => {
      if (String(path).startsWith("/reports/cost-sankey?")) {
        return new Promise((resolve) => { resolveDetail = resolve; }) as never;
      }
      return original(path, options);
    });
    renderCost();
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    await switchView("table");
    await waitFor(() => expect(reportCalls("cost-sankey")).toHaveLength(1));
    await switchView("sankey");
    await act(async () => {
      resolveDetail({
        nodes: [{ id: "erp", name: "ERP", type: "Application", cost: 500, costs: { licenseCost: 500 } }],
        links: [], total: 500, fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1,
      });
    });
    await screen.findByTestId("cost-sankey-panel");
    expect(reportCalls("cost-sankey")).toHaveLength(1);
  });

  it("loads a new year once and then shares its responses between views", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    const slider = await screen.findByRole("slider", { name: "Fiscal year" });
    act(() => slider.focus());
    fireEvent.keyDown(slider, { key: "ArrowLeft" });
    await waitFor(() => expect(slider).toHaveAttribute("aria-valuenow", "2025"));
    await waitFor(() => expect(reportCalls("cost-treemap").some(([path]) => String(path).includes("fiscal_year=2025"))).toBe(true));
    await switchView("table");
    await screen.findByRole("columnheader", { name: "TCO" });
    const treemapCount = reportCalls("cost-treemap").length;
    const detailCount = reportCalls("cost-sankey").length;
    await switchView("sankey");
    await screen.findByTestId("cost-sankey-panel");
    await switchView("chart");
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    expect(reportCalls("cost-treemap")).toHaveLength(treemapCount);
    expect(reportCalls("cost-sankey")).toHaveLength(detailCount);
  });

  it.each([2026, 2027])("reuses the server's FY%s baseline for the Forecast table's previous-year comparison", async (serverYear) => {
    consumedConfig = { view: "chart", fiscalYearParam: serverYear + 1 };
    const original = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation(async (path, options) => {
      const response = await original<Record<string, unknown>>(path, options);
      if (String(path).startsWith("/reports/cost-treemap?") || String(path).startsWith("/reports/cost-sankey?")) return {
        ...response, current_fiscal_year: serverYear,
        fiscal_year: Number(new URL(String(path), "http://test").searchParams.get("fiscal_year") ?? serverYear),
      } as never;
      return response;
    });
    renderCost();
    await screen.findByTestId("cost-trend-chart");
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    const currentReads = () => vi.mocked(api.get).mock.calls.filter(([path]) => {
      const url = new URL(String(path), "http://test");
      return url.pathname === "/reports/cost-treemap" && (url.searchParams.get("fiscal_year") ?? String(serverYear)) === String(serverYear);
    });
    await switchView("table");
    await screen.findByRole("columnheader", { name: "TCO" });
    await switchView("chart");
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    expect(currentReads()).toHaveLength(1);
  });
});

describe("CostReport treemap colours, type badge and drill", () => {
  /** 10 one-card groups g1..g10, g1 the costliest. */
  const TEN = Array.from({ length: 10 }, (_, i) => ({
    id: `c${i + 1}`,
    name: `Card ${i + 1}`,
    type: "Application",
    cost: 1000 - i * 10,
    group: `g${i + 1}`,
    attributes: {},
  }));
  const mockApi = (items: unknown[], sankeyNodes: unknown[] = []) =>
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-treemap"))
        return Promise.resolve({
          items,
          total: 1,
          components: ["licenses", "support"],
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes: sankeyNodes,
          links: [],
          total: 1,
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
  const treemap = () => echartState.byName("Running costs");
  const clickTile = (data: unknown) => act(() => treemap().onContextMenu!({ data }));
  const rightClickTile = (data: unknown) => act(() => treemap().onClick!({ data }));
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- option trees are plain JSON
  const series = (): any => treemap().option.series[0];
  const backButton = () => screen.queryByRole("button", { name: /back/i });

  it("right click on a tile drills into that card", async () => {
    mockApi(TEN, [{ id: "c1", name: "Card 1", type: "Application", cost: 1000, costs: { licenses: 700, support: 300 } }]);
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    clickTile({ id: "c1" });
    expect(await screen.findByRole("button", { name: /back/i })).toBeInTheDocument();
    expect(screen.queryByTestId("side-panel")).not.toBeInTheDocument();
  });

  it("keeps the fullscreen surface and breadcrumb mounted while a drill loads", async () => {
    mockApi(TEN);
    const previous = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path, options) =>
      path.startsWith("/reports/cost-sankey") ? new Promise(() => {}) as never : previous(path, options),
    );
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    const panel = screen.getByTestId("fullscreen-panel");
    clickTile({ id: "c1" });
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(screen.getByTestId("fullscreen-panel")).toBe(panel);
    expect(panel).toContainElement(screen.getByRole("button", { name: /back/i }));
  });

  it("left click on a tile opens the side panel and does not drill", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    rightClickTile({ id: "erp" });
    expect(await screen.findByTestId("side-panel")).toHaveTextContent("erp");
    expect(screen.getByTestId("side-panel")).toHaveAttribute("data-container", "body");
    expect(backButton()).not.toBeInTheDocument();
  });

  it("pins a fullscreen drawer to its host even after fullscreen exits", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    const host = screen.getByTestId("fullscreen-panel");
    Object.defineProperty(document, "fullscreenElement", { value: host, configurable: true });
    act(() => document.dispatchEvent(new Event("fullscreenchange")));
    rightClickTile({ id: "erp" });
    expect(await screen.findByTestId("side-panel")).toHaveAttribute("data-container", "fullscreen");
    Object.defineProperty(document, "fullscreenElement", { value: null, configurable: true });
    act(() => document.dispatchEvent(new Event("fullscreenchange")));
    expect(screen.getByTestId("side-panel")).toHaveAttribute("data-container", "fullscreen");
  });

  it("drills a card to one tile per cost item, the rest merged into Other items", async () => {
    mockApi(TEN, [
      {
        id: "c1",
        name: "Card 1",
        type: "Application",
        cost: 1000,
        costs: { licenses: 500, support: 300, a: 1, b: 1, c: 1, d: 1, e: 1, f: 1, g: 1, h: 1 },
      },
    ]);
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    clickTile({ id: "c1" });
    await waitFor(() => {
      const names = series().data.map((d: { name: string }) => d.name);
      expect(names).toEqual(["Licenses", "Support", "a", "b", "c", "d", "e", "f", "Other items"]);
    });
    const colours = series().data.map((d: { itemStyle: { color: string } }) => d.itemStyle.color);
    expect(colours.slice(0, 8)).toEqual([...CHART_CATEGORICAL.light]);
    expect(colours[8]).toBe(CHART_OTHER.light);
    // Item tiles carry no card id: clicking them is inert.
    expect(series().data.every((d: { id?: string }) => d.id === undefined)).toBe(true);
  });

  it("resets the drill when the cost type changes", async () => {
    mockApi(TEN, [{ id: "c1", name: "Card 1", type: "Application", cost: 1000, costs: { licenses: 1000 } }]);
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    clickTile({ id: "c1" });
    await screen.findByRole("button", { name: /back/i });
    await userEvent.click(screen.getByLabelText("Cost Field"));
    await userEvent.click(await screen.findByRole("option", { name: "Licenses" }));
    await waitFor(() => expect(backButton()).not.toBeInTheDocument());
  });

  it("gives each group its hue by size, folds the 9th and later into Others, keeps Unspecified apart", async () => {
    mockTierMetamodel();
    mockApi([...TEN, { id: "u", name: "Loose", type: "Application", cost: 5, group: "__other__", attributes: {} }]);
    consumedConfig = { view: "chart", groupBy: "field:tier" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() => expect(series().data.length).toBe(10));
    const frames = series().data as { key: string; name: string; value: number; itemStyle: { color: string } }[];
    expect(frames.map((f) => f.key)).toEqual(["g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8", "__others__", "__other__"]);
    expect(frames.slice(0, 8).map((f) => f.itemStyle.color)).toEqual([...CHART_CATEGORICAL.light]);
    expect(frames[8].value).toBe(920 + 910);
    expect(frames[8].itemStyle.color).toBe(CHART_OTHER.light);
    expect(frames[9].itemStyle.color).toBe(COST_UNSPECIFIED.light);
    expect(frames[9].name).toBe("Unspecified");
  });

  it("lists the groups, Others and Unspecified in a legend", async () => {
    mockTierMetamodel();
    mockApi([...TEN, { id: "u", name: "Loose", type: "Application", cost: 5, group: "__other__", attributes: {} }]);
    consumedConfig = { view: "chart", groupBy: "field:tier" };
    renderCost();
    const legend = await screen.findByTestId("cost-legend");
    expect(within(legend).getByText("g1")).toBeInTheDocument();
    expect(within(legend).getByText("Others (2 groups)")).toBeInTheDocument();
    expect(within(legend).getByText("Unspecified")).toBeInTheDocument();
    expect(within(legend).queryByText("g9")).not.toBeInTheDocument();
  });

  it("shows no legend when the report is not grouped", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    expect(screen.queryByTestId("cost-legend")).not.toBeInTheDocument();
  });

  describe("legend", () => {
    const legend = () => screen.getByTestId("cost-legend");
    const labels = () => within(legend()).queryAllByRole("button").map((b) => b.getAttribute("aria-label"));
    const FIRST = { id: "c1", name: "Card 1", type: "Application", cost: 800, costs: { licenses: 500, support: 300 } };
    const LOOSE = { id: "u", name: "Loose", type: "Application", cost: 5, group: "__other__", attributes: {} };
    const open = async (items: unknown[] = TEN) => {
      mockTierMetamodel();
      mockApi(items, [FIRST, { id: "c9", name: "Card 9", type: "Application", cost: 920, costs: { licenses: 920 } }]);
      consumedConfig = { view: "chart", groupBy: "field:tier" };
      renderCost();
      await screen.findByTestId("cost-legend");
    };

    it("lists every group at the root, inside the fullscreen panel", async () => {
      await open([...TEN, LOOSE]);
      expect(labels()).toEqual(["g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8", "Others (2 groups)", "Unspecified"]);
      expect(screen.getByTestId("fullscreen-panel")).toContainElement(legend());
    });

    it("inside a group it lists that group only and marks it; Back restores the list", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "g1" }));
      expect(labels()).toEqual(["g1"]);
      expect(within(legend()).getByRole("button", { name: "g1" })).toHaveAttribute("aria-current", "true");
      await userEvent.click(screen.getByRole("button", { name: /back/i }));
      expect(labels()).toHaveLength(9);
    });

    it("clicking the active entry changes nothing", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "g1" }));
      await userEvent.click(within(legend()).getByRole("button", { name: "g1" }));
      expect(labels()).toEqual(["g1"]);
      await userEvent.click(screen.getByRole("button", { name: /back/i }));
      expect(labels()).toHaveLength(9);
    });

    it("clicking Others drills into the folded groups and the breadcrumb reads Others", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "Others (2 groups)" }));
      expect(screen.getByText("Others")).toBeInTheDocument();
      expect(labels()).toEqual(["Others (2 groups)"]);
    });

    it("clicking Unspecified drills into the unspecified bucket", async () => {
      await open([...TEN, LOOSE]);
      await userEvent.click(within(legend()).getByRole("button", { name: "Unspecified" }));
      expect(labels()).toEqual(["Unspecified"]);
      await waitFor(() => expect(series().data.map((d: { name: string }) => d.name)).toEqual(["Loose"]));
    });

    it("a single group: the legend shows it and the click is harmless", async () => {
      await open(TEN.slice(0, 1));
      expect(labels()).toEqual(["g1"]);
      await userEvent.click(within(legend()).getByRole("button", { name: "g1" }));
      expect(labels()).toEqual(["g1"]);
    });

    it("inside a card it lists the card's cost items with the tile colours, inside the fullscreen panel", async () => {
      await open();
      clickTile({ id: "c1" });
      await waitFor(() => expect(screen.getByTestId("cost-legend-swatch-licenses")).toBeInTheDocument());
      expect(within(legend()).queryAllByRole("button")).toHaveLength(0);
      expect(within(legend()).getByText("Licenses")).toBeInTheDocument();
      expect(within(legend()).getByText("Support")).toBeInTheDocument();
      expect(screen.getByTestId("cost-legend-swatch-licenses")).toHaveStyle({ backgroundColor: CHART_CATEGORICAL.light[0] });
      expect(screen.getByTestId("cost-legend-swatch-support")).toHaveStyle({ backgroundColor: CHART_CATEGORICAL.light[1] });
      const host = screen.getByTestId("fullscreen-panel");
      Object.defineProperty(document, "fullscreenElement", { value: host, configurable: true });
      act(() => document.dispatchEvent(new Event("fullscreenchange")));
      expect(host).toContainElement(legend());
      Object.defineProperty(document, "fullscreenElement", { value: null, configurable: true });
      act(() => document.dispatchEvent(new Event("fullscreenchange")));
    });

    it("a card with no group value does not bold its __other__ cost item as the drilled group", async () => {
      mockTierMetamodel();
      mockApi([...TEN, LOOSE], [
        { id: "u", name: "Loose", type: "Application", cost: 8, costs: { licenses: 5, __other__: 3 } },
      ]);
      consumedConfig = { view: "chart", groupBy: "field:tier" };
      renderCost();
      await screen.findByTestId("cost-legend");
      clickTile({ id: "u" });
      await waitFor(() => expect(screen.getByTestId("cost-legend-swatch-__other__")).toBeInTheDocument());
      expect(within(legend()).getByText("Other costs")).not.toHaveStyle({ fontWeight: 600 });
      expect(legend().querySelector("[aria-current]")).toBeNull();
    });

    it("a card of more than 8 cost items ends its legend with the Other items entry, in the tile colour", async () => {
      const costs = Object.fromEntries(Array.from({ length: 10 }, (_, i) => [`ci${i}`, 100 - i]));
      mockTierMetamodel();
      mockApi(TEN, [{ id: "c1", name: "Card 1", type: "Application", cost: 955, costs }]);
      consumedConfig = { view: "chart", groupBy: "field:tier" };
      renderCost();
      await screen.findByTestId("cost-legend");
      clickTile({ id: "c1" });
      await waitFor(() => expect(screen.getByTestId("cost-legend-swatch-__rest__")).toBeInTheDocument());
      expect(within(legend()).getByText("Other items")).toBeInTheDocument();
      expect(screen.getByTestId("cost-legend-swatch-__rest__")).toHaveStyle({ backgroundColor: CHART_OTHER.light });
      expect(within(legend()).getAllByTestId(/^cost-legend-swatch-/)).toHaveLength(9);
      const last = series().data.at(-1);
      expect(last.name).toBe("Other items");
      expect(last.itemStyle.color).toBe(CHART_OTHER.light);
    });

    it("without a group-by the legend appears only inside a card", async () => {
      mockApi(TEN, [FIRST]);
      consumedConfig = { view: "chart" };
      renderCost();
      await screen.findByRole("img", { name: "Running costs" });
      expect(screen.queryByTestId("cost-legend")).not.toBeInTheDocument();
      clickTile({ id: "c1" });
      await waitFor(() => expect(screen.getByTestId("cost-legend-swatch-licenses")).toBeInTheDocument());
      expect(within(legend()).getByText("Support")).toBeInTheDocument();
    });

    it("Others, then a card of a folded group, then Back twice keeps legend and breadcrumb in step", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "Others (2 groups)" }));
      clickTile({ id: "c9" });
      await waitFor(() => expect(screen.getByTestId("cost-legend-swatch-licenses")).toBeInTheDocument());
      await userEvent.click(screen.getByRole("button", { name: /back/i }));
      expect(labels()).toEqual(["Others (2 groups)"]);
      await userEvent.click(screen.getByRole("button", { name: /back/i }));
      expect(labels()).toHaveLength(9);
    });

    it("shows no legend while the card's tiles are still loading", async () => {
      await open();
      const previous = vi.mocked(api.get).getMockImplementation()!;
      vi.mocked(api.get).mockImplementation((path, options) =>
        path.startsWith("/reports/cost-sankey") ? (new Promise(() => {}) as never) : previous(path, options),
      );
      clickTile({ id: "c10" });
      expect(await screen.findByRole("progressbar")).toBeInTheDocument();
      expect(screen.queryByTestId("cost-legend")).not.toBeInTheDocument();
    });
  });

  it("clicking a card inside a folded group drills with group Others", async () => {
    mockTierMetamodel();
    mockApi(TEN);
    consumedConfig = { view: "chart", groupBy: "field:tier" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() => expect(series().data.length).toBe(9));
    clickTile({ id: "c10" });
    expect(await screen.findByRole("button", { name: /back/i })).toBeInTheDocument();
    expect(screen.getByText("Others")).toBeInTheDocument();
  });

  it("clicking the Others frame drills into the folded members", async () => {
    mockTierMetamodel();
    mockApi(TEN);
    consumedConfig = { view: "chart", groupBy: "field:tier" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() => expect(series().data.length).toBe(9));
    clickTile({ key: "__others__", name: "Others" });
    await waitFor(() => {
      const names = series().data.map((d: { name: string }) => d.name);
      expect(names).toEqual(["Card 9", "Card 10"]);
    });
  });

  it("shows the card type on every tile, Application and IT Component alike in the combined view", async () => {
    mockApi([
      { id: "a", name: "App", type: "Application", cost: 10, attributes: {} },
      { id: "i", name: "Comp", type: "ITComponent", cost: 5, attributes: {} },
    ]);
    consumedConfig = { view: "chart", cardTypeKey: "Application+ITComponent" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() =>
      expect(series().data.map((d: { typeLabel?: string }) => d.typeLabel)).toEqual(["Application", "IT Component"]),
    );
  });

  it("colours an ungrouped tile by its name, the same on every render", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() => expect(series().data.length).toBe(3));
    const erp = series().data.find((d: { name: string }) => d.name === "ERP");
    expect(erp.itemStyle.color).toBe(cardColor("ERP", CHART_CATEGORICAL.light));
  });
});

describe("CostReport Sankey colours, fold, drill and right click", () => {
  // g1..g10, one card each, g1 the costliest; c2 pays "host", the others "lic".
  const costOf = (i: number) => 1000 - (i - 1) * 10;
  const itemOf = (i: number) => (i === 2 ? "host" : "lic");
  const NODES = [
    { id: "item:lic", name: "Licences", type: "CostItem" },
    { id: "item:host", name: "Hosting", type: "CostItem" },
    ...Array.from({ length: 10 }, (_, k) => ({ id: `group:g${k + 1}`, name: `g${k + 1}`, type: "Group" })),
    ...Array.from({ length: 10 }, (_, k) => ({
      id: `c${k + 1}`,
      name: `Card ${k + 1}`,
      type: "Application",
      cost: costOf(k + 1),
      costs: { [itemOf(k + 1)]: costOf(k + 1) },
    })),
  ];
  const LINKS = [
    ...Array.from({ length: 10 }, (_, k) => ({
      source: itemOf(k + 1) === "lic" ? 0 : 1,
      target: 2 + k,
      value: costOf(k + 1),
    })),
    ...Array.from({ length: 10 }, (_, k) => ({ source: 2 + k, target: 12 + k, value: costOf(k + 1) })),
  ];
  const sankey = () => echartState.byName("Sankey chart view");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- option trees are plain JSON
  const series = (): any => sankey().option.series[0];
  const ids = (): string[] => series().data.map((d: { name: string }) => d.name);
  const linkValue = (from: string, to: string) =>
    series().links.find((l: { source: string; target: string }) => l.source === from && l.target === to)?.value;
  const backButton = () => screen.queryByRole("button", { name: /back/i });

  // `loose` adds a card with no group value, filed under the Unspecified group node.
  const open = async (loose = false) => {
    mockTierMetamodel();
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes: loose
            ? [
                ...NODES,
                { id: "group:__other__", name: "__other__", type: "Group" },
                { id: "u", name: "Loose", type: "Application", cost: 5, costs: { lic: 5 } },
              ]
            : NODES,
          links: loose ? [...LINKS, { source: 0, target: 22, value: 5 }, { source: 22, target: 23, value: 5 }] : LINKS,
          total: 1,
          fiscal_year: 2026,
          current_fiscal_year: 2026,
          fiscal_year_start: 1,
        }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
    consumedConfig = { view: "sankey", groupBy: "field:tier" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(ids().length).toBeGreaterThan(0));
  };

  it("folds the groups beyond the 8th into one Others node with summed links in both directions", async () => {
    await open();
    expect(ids()).toContain("group:__others__");
    expect(ids()).not.toContain("group:g9");
    expect(ids()).not.toContain("group:g10");
    expect(linkValue("item:lic", "group:__others__")).toBe(920 + 910 - 0);
    expect(linkValue("group:__others__", "c9")).toBe(920);
    expect(linkValue("group:__others__", "c10")).toBe(910);
  });

  it("colours group nodes with the shared hues, Others grey, items neutral", async () => {
    await open();
    const colour = (id: string) =>
      series().data.find((d: { name: string }) => d.name === id).itemStyle.color;
    expect(colour("group:g1")).toBe(CHART_CATEGORICAL.light[0]);
    expect(colour("group:g8")).toBe(CHART_CATEGORICAL.light[7]);
    expect(colour("group:__others__")).toBe(CHART_OTHER.light);
    expect(colour("item:lic")).toBe(STATUS_COLORS.neutral);
    // a lone member keeps its group's hue
    expect(colour("c1")).toBe(CHART_CATEGORICAL.light[0]);
  });

  it("lists the nodes items first, then groups largest first, then each group's cards by value", async () => {
    await open();
    const all = ids();
    expect(all.slice(0, 2)).toEqual(["item:lic", "item:host"]);
    const groups = all.filter((n) => n.startsWith("group:"));
    expect(all.slice(2, 2 + groups.length)).toEqual(groups);
    expect(groups.slice(0, 3)).toEqual(["group:g1", "group:g2", "group:g3"]);
    const cards = all.slice(2 + groups.length);
    // cards of the first group come before the second's: the card -> group map is the group order
    const groupOf = (c: string) => series().links.find((l: { target: string }) => l.target === c).source;
    const rank = cards.map((c) => groups.indexOf(groupOf(c)));
    expect(rank).toEqual([...rank].sort((a, b) => a - b));
    expect(series().layoutIterations).toBe(0);
  });

  it("prints the card type on a card node", async () => {
    await open();
    expect(series().label.formatter({ name: "c1" })).toMatch(/^\{cardIdentity\|apps\} Card 1 · Application$/);
  });

  it("uses the live Sankey node height to hide a badge that cannot fit", async () => {
    await open();
    let height = 10;
    sankey().onInit!({ getModel: () => ({ getSeriesByIndex: () => ({ getData: () => ({ getItemLayout: () => ({ dy: height }) }) }) }) });
    const label = () => series().label.formatter({ name: "c1", dataIndex: 12 });
    expect(label()).toBe("Card 1 · Application");
    height = 30;
    expect(label()).toMatch(/^\{cardIdentity\|apps\} Card 1 · Application$/);
  });

  it("right click on a group node drills into the group", async () => {
    await open();
    act(() => sankey().onContextMenu!({ dataType: "node", name: "group:g1" }));
    await waitFor(() => expect(backButton()).toBeInTheDocument());
    expect(ids().sort()).toEqual(["c1", "group:g1", "item:lic"]);
  });

  it("right click on a node of the Others group drills with group Others", async () => {
    await open();
    act(() => sankey().onContextMenu!({ dataType: "node", name: "group:__others__" }));
    await waitFor(() => expect(backButton()).toBeInTheDocument());
    expect(ids().sort()).toEqual(["c10", "c9", "group:__others__", "item:lic"]);
  });

  it("drilled card Sankey shows only that card and its items", async () => {
    await open();
    act(() => sankey().onContextMenu!({ dataType: "node", name: "c2" }));
    await waitFor(() => expect(ids().sort()).toEqual(["c2", "group:g2", "item:host"]));
    expect(linkValue("item:host", "group:g2")).toBe(990);
  });

  it("left click on a card opens the side panel", async () => {
    await open();
    act(() => sankey().onClick!({ dataType: "node", name: "c3" }));
    expect(await screen.findByTestId("side-panel")).toHaveTextContent("c3");
    expect(backButton()).not.toBeInTheDocument();
  });

  it("does nothing on a click on a cost-item node, an edge or a left click on a group", async () => {
    await open();
    act(() => sankey().onContextMenu!({ dataType: "node", name: "item:lic" }));
    act(() => sankey().onContextMenu!({ dataType: "edge", name: "item:lic > group:g1" }));
    act(() => sankey().onClick!({ dataType: "node", name: "group:g1" }));
    expect(backButton()).not.toBeInTheDocument();
    expect(screen.queryByTestId("side-panel")).not.toBeInTheDocument();
  });

  describe("legend", () => {
    const legend = () => screen.getByTestId("cost-legend");
    const labels = () => within(legend()).queryAllByRole("button").map((b) => b.getAttribute("aria-label"));
    const drillNode = (name: string) => act(() => sankey().onContextMenu!({ dataType: "node", name }));
    const openWithLoose = () => open(true);

    it("a card with no group value shows exactly the Unspecified entry", async () => {
      await openWithLoose();
      drillNode("u");
      await waitFor(() => expect(within(legend()).queryAllByRole("button")).toHaveLength(0));
      expect(within(legend()).getAllByTestId(/^cost-legend-swatch-/)).toHaveLength(1);
      expect(screen.getByTestId("cost-legend-swatch-__other__")).toBeInTheDocument();
      expect(within(legend()).getByText("Unspecified")).toBeInTheDocument();
    });

    it("clicking Unspecified drills into the unspecified bucket and the breadcrumb reads Unspecified", async () => {
      await openWithLoose();
      await userEvent.click(within(legend()).getByRole("button", { name: "Unspecified" }));
      expect(labels()).toEqual(["Unspecified"]);
      expect(screen.getAllByText("Unspecified")).toHaveLength(2);
      await waitFor(() => expect(ids().sort()).toEqual(["group:__other__", "item:lic", "u"]));
    });

    it("clicking the active entry does not refetch", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "g2" }));
      const calls = vi.mocked(api.get).mock.calls.length;
      await userEvent.click(within(legend()).getByRole("button", { name: "g2" }));
      expect(vi.mocked(api.get).mock.calls.length).toBe(calls);
      expect(labels()).toEqual(["g2"]);
    });

    it("lists every group at the root, inside the fullscreen panel", async () => {
      await open();
      expect(labels()).toEqual(["g1", "g2", "g3", "g4", "g5", "g6", "g7", "g8", "Others (2 groups)"]);
      expect(screen.getByTestId("fullscreen-panel")).toContainElement(legend());
    });

    it("inside a group it lists that group only and marks it; clicking it again and Back behave", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "g2" }));
      expect(labels()).toEqual(["g2"]);
      expect(within(legend()).getByRole("button", { name: "g2" })).toHaveAttribute("aria-current", "true");
      await userEvent.click(within(legend()).getByRole("button", { name: "g2" }));
      expect(labels()).toEqual(["g2"]);
      await userEvent.click(screen.getByRole("button", { name: /back/i }));
      expect(labels()).toHaveLength(9);
    });

    it("clicking Others drills into the folded groups and the breadcrumb reads Others", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "Others (2 groups)" }));
      expect(screen.getByText("Others")).toBeInTheDocument();
      expect(labels()).toEqual(["Others (2 groups)"]);
    });

    it("inside a card it shows the card's group with the group node's colour, not clickable", async () => {
      await open();
      drillNode("c1");
      await waitFor(() => expect(within(legend()).queryAllByRole("button")).toHaveLength(0));
      expect(within(legend()).getAllByTestId(/^cost-legend-swatch-/)).toHaveLength(1);
      expect(within(legend()).getByText("g1")).toBeInTheDocument();
      expect(screen.getByTestId("cost-legend-swatch-g1")).toHaveStyle({ backgroundColor: CHART_CATEGORICAL.light[0] });
    });

    it("inside a card the group entry stays marked as the active one", async () => {
      await open();
      drillNode("c1");
      await waitFor(() => expect(within(legend()).queryAllByRole("button")).toHaveLength(0));
      expect(within(legend()).getByText("g1")).toHaveStyle({ fontWeight: 600 });
    });

    it("a card of a folded group shows Others; Back twice keeps legend and breadcrumb in step", async () => {
      await open();
      await userEvent.click(within(legend()).getByRole("button", { name: "Others (2 groups)" }));
      drillNode("c9");
      await waitFor(() => expect(within(legend()).queryAllByRole("button")).toHaveLength(0));
      expect(within(legend()).getByText("Others (2 groups)")).toBeInTheDocument();
      await userEvent.click(screen.getByRole("button", { name: /back/i }));
      expect(labels()).toEqual(["Others (2 groups)"]);
      await userEvent.click(screen.getByRole("button", { name: /back/i }));
      expect(labels()).toHaveLength(9);
    });
  });
});

describe("CostReport Sankey card fold", () => {
  type Spec = { key: string; values: number[] };
  // One cost item "lic"; each group holds cards `<key>c<n>` valued as given.
  const sankeyOf = (specs: Spec[], grouped: boolean) => {
    const nodes: object[] = [{ id: "item:lic", name: "Licences", type: "CostItem" }];
    const links: object[] = [];
    if (grouped) specs.forEach((s) => nodes.push({ id: `group:${s.key}`, name: s.key, type: "Group" }));
    specs.forEach((s, g) =>
      s.values.forEach((v, k) => {
        const at = nodes.length;
        nodes.push({ id: `${s.key}c${k + 1}`, name: `Card ${s.key}${k + 1}`, type: "Application", cost: v, costs: { lic: v } });
        if (grouped) links.push({ source: 1 + g, target: at, value: v });
        else links.push({ source: 0, target: at, value: v });
      }),
    );
    if (grouped)
      specs.forEach((s, g) =>
        links.push({ source: 0, target: 1 + g, value: s.values.reduce((n, v) => n + v, 0) }),
      );
    return { nodes, links, total: 1, fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 };
  };
  const sankey = () => echartState.byName("Sankey chart view");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- option trees are plain JSON
  const series = (): any => sankey().option.series[0];
  const ids = (): string[] => series().data.map((d: { name: string }) => d.name);
  const backButton = () => screen.queryByRole("button", { name: /back/i });
  const rightClick = (name: string) => act(() => sankey().onContextMenu!({ dataType: "node", name }));

  const open = async (specs: Spec[], grouped = true) => {
    mockTierMetamodel();
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey")) return Promise.resolve(sankeyOf(specs, grouped)) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
    consumedConfig = grouped ? { view: "sankey", groupBy: "field:tier" } : { view: "sankey" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(ids().length).toBeGreaterThan(0));
  };
  // g1 holds 7 cards (700..100); g2..g8 one small card each, so g1 is not folded away.
  const SEVEN: Spec[] = [
    { key: "g1", values: [700, 600, 500, 400, 300, 200, 100] },
    ...Array.from({ length: 7 }, (_, k) => ({ key: `g${k + 2}`, values: [10] })),
  ];

  it("shows the 5 largest cards per group and an Other cards node", async () => {
    await open(SEVEN);
    expect(ids()).toEqual(expect.arrayContaining(["g1c1", "g1c2", "g1c3", "g1c4", "g1c5", "others:g1"]));
    expect(ids()).not.toContain("g1c6");
    expect(ids()).not.toContain("g1c7");
    expect(series().label.formatter({ name: "others:g1" })).toBe("Other cards (2)");
  });

  it("does not fold while a group is drilled, folds again after Back", async () => {
    await open(SEVEN);
    rightClick("group:g1");
    await waitFor(() => expect(backButton()).toBeInTheDocument());
    expect(ids()).toEqual(expect.arrayContaining(["g1c1", "g1c2", "g1c3", "g1c4", "g1c5", "g1c6", "g1c7"]));
    expect(ids()).not.toContain("others:g1");
    await userEvent.click(backButton()!);
    await waitFor(() => expect(ids()).toContain("others:g1"));
    expect(ids()).not.toContain("g1c6");
    expect(ids()).not.toContain("g1c7");
  });

  it("right click on Other cards drills into its group", async () => {
    await open(SEVEN);
    rightClick("others:g1");
    await waitFor(() => expect(backButton()).toBeInTheDocument());
    expect(ids()).toEqual(expect.arrayContaining(["g1c6", "g1c7"]));
  });

  it("left click on Other cards opens nothing", async () => {
    await open(SEVEN);
    act(() => sankey().onClick!({ dataType: "node", name: "others:g1" }));
    expect(screen.queryByTestId("side-panel")).not.toBeInTheDocument();
    expect(backButton()).not.toBeInTheDocument();
  });

  it("the folded-groups Others node folds its cards and drills like Others", async () => {
    // g9 and g10 fold into Others and hold 8 cards together; the merged value ranks them.
    await open([
      ...Array.from({ length: 8 }, (_, k) => ({ key: `g${k + 1}`, values: [1000 - k] })),
      { key: "g9", values: [8, 7, 6, 5] },
      { key: "g10", values: [4, 3, 2, 1] },
    ]);
    expect(ids()).toContain("others:__others__");
    expect(ids()).toEqual(expect.arrayContaining(["g9c1", "g9c2", "g9c3", "g9c4", "g10c1"]));
    expect(ids()).not.toContain("g10c2");
    rightClick("others:__others__");
    await waitFor(() => expect(backButton()).toBeInTheDocument());
    expect(ids()).toEqual(
      expect.arrayContaining(["g9c1", "g9c2", "g9c3", "g9c4", "g10c1", "g10c2", "g10c3", "g10c4"]),
    );
  });

  it("ungrouped Other cards is inert", async () => {
    await open([{ key: "all", values: Array.from({ length: TOP_CARDS_UNGROUPED + 2 }, (_, k) => 100 - k) }], false);
    expect(ids()).toContain("others:");
    rightClick("others:");
    act(() => sankey().onClick!({ dataType: "node", name: "others:" }));
    expect(ids()).toContain("others:");
    expect(backButton()).not.toBeInTheDocument();
    expect(screen.queryByTestId("side-panel")).not.toBeInTheDocument();
  });
});

describe("CostReport table per-item columns, TCO and drill", () => {
  const TREEMAP: Record<string, { id: string; name: string; type: string; cost: number; attributes: object; logo_updated_at?: string }[]> = {
    costTotalAnnual: [
      { id: "crm", name: "CRM", type: "Application", cost: 160, attributes: {} },
      { id: "crm-web", name: "CRM Web", type: "Application", cost: 20, attributes: {} },
      { id: "erp", name: "ERP", type: "Application", cost: 500, attributes: {}, logo_updated_at: "2026-01-01T00:00:00Z" },
    ],
    support: [
      { id: "crm", name: "CRM", type: "Application", cost: 150, attributes: {} },
      { id: "erp", name: "ERP", type: "Application", cost: 100, attributes: {} },
    ],
  };
  const SANKEY_NODES = [
    { id: "crm", name: "CRM", type: "Application", cost: 160, costs: { licenses: 10, support: 150 } },
    { id: "crm-web", name: "CRM Web", type: "Application", cost: 20, costs: { licenses: 20 } },
    { id: "erp", name: "ERP", type: "Application", cost: 500, costs: { licenses: 400, support: 100 } },
  ];
  const mockTable = () =>
    vi.mocked(api.get).mockImplementation((path: string) => {
      const meta = { fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 };
      if (path.startsWith("/reports/cost-treemap")) {
        const field = new URL(path, "http://x").searchParams.get("cost_field") ?? "costTotalAnnual";
        const items = TREEMAP[field] ?? [];
        return Promise.resolve({ items, total: 1, components: ["licenses", "support"], ...meta }) as never;
      }
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({ nodes: SANKEY_NODES, links: [], total: 1, ...meta }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
  const bodyRows = () => screen.getAllByRole("row").slice(1, -1);
  const nameOf = (r: HTMLElement) => within(r).getByTestId("cost-row-name").textContent;
  const rowNamed = (name: string) => bodyRows().find((r) => nameOf(r) === name)!;
  const cellTexts = (row: HTMLElement) => within(row).getAllByRole("cell").map((c) => c.textContent);

  it("shows a column per cost item and a TCO column equal to their sum", async () => {
    mockTable();
    consumedConfig = { view: "table" };
    renderCost();
    const table = await screen.findByRole("table");
    await waitFor(() => expect(cellTexts(rowNamed("ERP"))[1]).toBe("$400"));
    expect(within(table).getAllByRole("columnheader").map((h) => h.textContent)).toEqual(
      expect.arrayContaining(["Licenses", "Support", "TCO"]),
    );
    const [, lic, sup, tco] = cellTexts(rowNamed("ERP"));
    expect([lic, sup, tco]).toEqual(["$400", "$100", "$500"]);
    const [, clic, csup, ctco] = cellTexts(rowNamed("CRM Web"));
    expect([clic, csup, ctco]).toEqual(["$20", "$0", "$20"]);
  });

  it("names the card type in the name cell", async () => {
    mockTable();
    consumedConfig = { view: "table" };
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(rowNamed("ERP")).toHaveTextContent("Application"));
  });

  it("places the card badge before its name in the first column and offers table fullscreen", async () => {
    mockTable();
    consumedConfig = { view: "table" };
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(rowNamed("ERP")).toBeTruthy());
    const cell = within(rowNamed("ERP")).getAllByRole("cell")[0];
    const name = within(cell).getByTestId("cost-row-name");
    const image = cell.querySelector("img")!;
    expect(image).toHaveAttribute("src", expect.stringContaining("/api/v1/cards/erp/logo?v="));
    expect(image.compareDocumentPosition(name) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(rowNamed("CRM")).toHaveTextContent("apps");
    expect(screen.getByTestId("fullscreen-panel")).toContainElement(screen.getByRole("table"));
  });

  it("sorts by the TCO first and, when the cost type changes, by that column descending", async () => {
    mockTable();
    consumedConfig = { view: "table" };
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(bodyRows().map(nameOf)).toEqual(["ERP", "CRM", "CRM Web"]));
    await userEvent.click(screen.getByLabelText("Cost Field"));
    await userEvent.click(await screen.findByRole("option", { name: "Support" }));
    await waitFor(() => expect(bodyRows().map(nameOf)).toEqual(["CRM", "ERP"]));
  });

  it("row right click drills, left click opens the card", async () => {
    mockTable();
    consumedConfig = { view: "table" };
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(cellTexts(rowNamed("ERP"))[3]).toBe("$500"));
    fireEvent.click(rowNamed("ERP"));
    expect(await screen.findByTestId("side-panel")).toHaveTextContent("erp");
    expect(screen.queryByRole("button", { name: /back/i })).not.toBeInTheDocument();
    const notPrevented = fireEvent.contextMenu(rowNamed("ERP"));
    expect(notPrevented).toBe(false);
    expect(await screen.findByRole("button", { name: /back/i })).toBeInTheDocument();
  });

  it("a drilled card shows a single row", async () => {
    mockTable();
    consumedConfig = { view: "table" };
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(cellTexts(rowNamed("ERP"))[3]).toBe("$500"));
    fireEvent.contextMenu(rowNamed("ERP"));
    await waitFor(() => expect(bodyRows()).toHaveLength(1));
    expect(nameOf(bodyRows()[0])).toBe("ERP");
  });

  it("lists the folded groups under one Others header with its swatch", async () => {
    const app = {
      ...APP_TYPE,
      fields_schema: [
        ...APP_TYPE.fields_schema,
        {
          section: "General",
          fields: [{ key: "tier", label: "Tier", type: "single_select", options: [{ key: "gold", label: "Gold" }] }],
        },
      ],
    };
    vi.mocked(useMetamodel).mockReturnValue({
      types: [app, ITC_TYPE],
      relationTypes: [],
      loading: false,
      getType: (key: string) => (key === "Application" ? app : undefined),
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
    const ten = Array.from({ length: 10 }, (_, i) => ({
      id: `c${i + 1}`,
      name: `Card ${i + 1}`,
      type: "Application",
      cost: 1000 - i * 10,
      group: `g${i + 1}`,
      attributes: {},
    }));
    vi.mocked(api.get).mockImplementation((path: string) => {
      const meta = { fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 };
      if (path.startsWith("/reports/cost-treemap")) return Promise.resolve({ items: ten, total: 1, ...meta }) as never;
      if (path.startsWith("/reports/cost-sankey")) return Promise.resolve({ nodes: [], links: [], total: 1, ...meta }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
    consumedConfig = { view: "table", groupBy: "field:tier" };
    renderCost();
    await screen.findByRole("table");
    const swatch = await screen.findByTestId("cost-group-swatch-__others__");
    expect(swatch).toHaveStyle({ backgroundColor: CHART_OTHER.light });
    expect(screen.getByText(/Others \(2 groups\)/)).toBeInTheDocument();
    expect(screen.getByText("Card 10")).toBeInTheDocument();
    expect(screen.queryByText("g9")).not.toBeInTheDocument();
    expect(screen.getByTestId("cost-group-swatch-g1")).toHaveStyle({ backgroundColor: CHART_CATEGORICAL.light[0] });
  });
});

describe("CostReport review fixes", () => {
  const meta = { fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 };
  const NODES = [
    { id: "item:lic", name: "Licences", type: "CostItem" },
    { id: "group:G", name: "G", type: "Group" },
    { id: "crm", name: "CRM", type: "Application", cost: 100, costs: { lic: 100 } },
    { id: "erp", name: "ERP", type: "Application", cost: 60, costs: { lic: 60 } },
  ];
  const LINKS = [
    { source: 0, target: 1, value: 160 },
    { source: 1, target: 2, value: 100 },
    { source: 1, target: 3, value: 60 },
  ];
  const mockSankeyOnly = () =>
    vi.mocked(api.get).mockImplementation((path: string) => {
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({ nodes: NODES, links: LINKS, total: 160, ...meta }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
  const sankeyCalls = () =>
    vi.mocked(api.get).mock.calls.map(([p]) => String(p)).filter((p) => p.startsWith("/reports/cost-sankey"));
  const withTier = (tp: typeof APP_TYPE) => ({
    ...tp,
    fields_schema: [
      ...tp.fields_schema,
      {
        section: "General",
        fields: [{ key: "tier", label: "Tier", type: "single_select", options: [{ key: "gold", label: "Gold" }] }],
      },
    ],
  });
  const mockTier = () => {
    const app = withTier(APP_TYPE);
    vi.mocked(useMetamodel).mockReturnValue({
      types: [app, withTier(ITC_TYPE)],
      relationTypes: [],
      loading: false,
      getType: (key: string) => (key === "Application" ? app : undefined),
      getRelationsForType: () => [],
      invalidateCache: vi.fn(),
    } as never);
  };
  const clickNode = (name: string) =>
    act(() => echartState.byName("Sankey chart view").onContextMenu!({ name, dataType: "node" }));

  it("hands the trend only the selected cost item", async () => {
    consumedConfig = { view: "table", costField: "support", fiscalYearParam: 2027 };
    renderCost();
    const trend = await screen.findByTestId("cost-trend-chart");
    expect(trend).toHaveAttribute("data-components", "support");
  });

  it("names a drilled card in the breadcrumb in the Sankey view", async () => {
    mockSankeyOnly();
    consumedConfig = { view: "sankey" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await clickNode("crm");
    expect(await screen.findByRole("button", { name: /back/i })).toBeInTheDocument();
    expect(screen.getAllByText("CRM").length).toBeGreaterThan(0);
    expect(screen.queryByText("crm")).not.toBeInTheDocument();
  });

  it("requests no breakdown when a card is drilled in the Sankey view", async () => {
    mockSankeyOnly();
    consumedConfig = { view: "sankey" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    const before = sankeyCalls().length;
    await clickNode("crm");
    await screen.findByRole("button", { name: /back/i });
    expect(sankeyCalls()).toHaveLength(before);
  });

  it("flows a drilled card's own cost from the item to its group, not the group sum", async () => {
    mockTier();
    mockSankeyOnly();
    consumedConfig = { view: "sankey", groupBy: "field:tier" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await clickNode("crm");
    await waitFor(() => {
      const links = echartState.byName("Sankey chart view").option.series[0].links;
      const l = links.find((x: { source: string; target: string }) => x.source === "item:lic" && x.target === "group:G");
      expect(l?.value).toBe(100);
    });
  });
});

it("refreshes the current table and breakdown after import, not preview", async () => {
  consumedConfig = { view: "table", cardTypeKey: "Application", fiscalYearParam: 2025, scopeIds: ["erp"] };
  let changed = false;
  const originalGet = vi.mocked(api.get).getMockImplementation()!;
  vi.mocked(api.get).mockImplementation((path: string, ...args: unknown[]) => {
    if (changed && path.startsWith("/reports/cost-treemap")) return Promise.resolve({ items: [{ id: "erp", name: "ERP", cost: 700 }], total: 700, components: ["licenseCost"], fiscal_year: 2025, current_fiscal_year: 2026, fiscal_year_start: 1 }) as never;
    return originalGet(path, ...args as []) as never;
  });
  vi.mocked(api.upload).mockImplementation(async (path) => {
    if (path.includes("dry_run=false")) changed = true;
    return { matched: 1, applied: changed ? 1 : 0, clears_renewal_count: 0, skipped: [] } as never;
  });
  renderCost();
  await waitFor(() => expect(within(chart()).getAllByText("$500").length).toBeGreaterThan(0));
  await userEvent.click(screen.getByRole("button", { name: "Import costs from Excel" }));
  const dialog = await screen.findByRole("dialog");
  const before = vi.mocked(api.get).mock.calls.length;
  await userEvent.upload(document.querySelector('input[type="file"]') as HTMLInputElement, new File(["x"], "costs.xlsx"));
  await within(dialog).findByRole("button", { name: "Apply 1 row" });
  expect(vi.mocked(api.get).mock.calls.length).toBe(before);
  await userEvent.click(within(dialog).getByRole("button", { name: "Apply 1 row" }));
  await waitFor(() => expect(within(chart()).getAllByText("$700").length).toBeGreaterThan(0));
  const paths = vi.mocked(api.get).mock.calls.slice(before).map(([path]) => String(path));
  expect(paths.some((p) => p.includes("cost-sankey") && p.includes("fiscal_year=2025"))).toBe(true);
  expect(paths.some((p) => p.includes("cost-treemap") && p.includes("fiscal_year=2024"))).toBe(true);
  expect(within(toolbar()).getByText(/1 card/)).toBeInTheDocument();
  expect(within(dialog).getByText("1 row applied")).toBeInTheDocument();
  expect(document.querySelector('button[value="table"]')).toHaveAttribute("aria-pressed", "true");
});

it("refreshes forecast, current baseline and trend after applying an import", async () => {
  consumedConfig = { view: "chart", cardTypeKey: "Application", fiscalYearParam: 2027 };
  vi.mocked(api.upload).mockResolvedValue({ matched: 1, applied: 1, clears_renewal_count: 0, skipped: [] } as never);
  renderCost();
  expect(await screen.findByTestId("cost-trend-chart")).toHaveAttribute("data-refresh", "0");
  await userEvent.click(screen.getByRole("button", { name: "Import costs from Excel" }));
  const dialog = await screen.findByRole("dialog");
  await userEvent.upload(document.querySelector('input[type="file"]') as HTMLInputElement, new File(["x"], "costs.xlsx"));
  await within(dialog).findByRole("button", { name: "Apply 1 row" });
  const before = vi.mocked(api.get).mock.calls.length;
  await userEvent.click(within(dialog).getByRole("button", { name: "Apply 1 row" }));
  await waitFor(() => expect(screen.getByTestId("cost-trend-chart")).toHaveAttribute("data-refresh", "1"));
  const paths = vi.mocked(api.get).mock.calls.slice(before).map(([p]) => String(p)).filter((p) => p.startsWith("/reports/cost-treemap"));
  expect(paths.some((p) => p.includes("fiscal_year=2027"))).toBe(true);
  expect(paths.some((p) => !p.includes("fiscal_year="))).toBe(true);
  expect(within(dialog).getByText("1 row applied")).toBeInTheDocument();
});

describe("CostReport group by Provider", () => {
  const meta = { fiscal_year: 2026, current_fiscal_year: 2026, fiscal_year_start: 1 };
  // ERP is paid to two providers, so it comes back once per (card, provider), same card id.
  const SHARES = [
    { id: "erp", name: "ERP", type: "Application", cost: 300, group: "p1", costs: { licenses: 200, support: 100 }, attributes: {} },
    { id: "crm", name: "CRM", type: "Application", cost: 100, group: "p1", costs: { licenses: 100 }, attributes: {} },
    { id: "erp", name: "ERP", type: "Application", cost: 100, group: "p2", costs: { licenses: 100 }, attributes: {} },
    { id: "web", name: "Web", type: "Application", cost: 50, group: "__other__", costs: { support: 50 }, attributes: {} },
  ];
  const NAMES: Record<string, string> = { p1: "Acme", p2: "Globex" };
  const SNODES = [
    { id: "item:licenses", name: "Licenses", type: "CostItem" },
    { id: "item:support", name: "Support", type: "CostItem" },
    { id: "group:p1", name: "Acme", type: "Group" },
    { id: "group:p2", name: "Globex", type: "Group" },
    { id: "group:__other__", name: "__other__", type: "Group" },
    { id: "erp", name: "ERP", type: "Application", cost: 400, costs: { licenses: 300, support: 100 } },
    { id: "crm", name: "CRM", type: "Application", cost: 100, costs: { licenses: 100 } },
    { id: "web", name: "Web", type: "Application", cost: 50, costs: { support: 50 } },
  ];
  const SLINKS = [
    { source: 0, target: 2, value: 300 },
    { source: 1, target: 2, value: 100 },
    { source: 0, target: 3, value: 100 },
    { source: 1, target: 4, value: 50 },
    { source: 2, target: 5, value: 300, costs: { licenses: 200, support: 100 } },
    { source: 3, target: 5, value: 100, costs: { licenses: 100 } },
    { source: 2, target: 6, value: 100, costs: { licenses: 100 } },
    { source: 4, target: 7, value: 50, costs: { support: 50 } },
  ];
  const shareCalls = (prefix: string) =>
    vi.mocked(api.get).mock.calls.map(([p]) => String(p)).filter((p) => p.startsWith(prefix));
  const mockProviders = (
    names: Record<string, string> = NAMES,
    over: (path: string) => unknown = () => undefined,
  ) =>
    vi.mocked(api.get).mockImplementation((path: string) => {
      const custom = over(path);
      if (custom !== undefined) return Promise.resolve(custom) as never;
      if (path.startsWith("/reports/cost-treemap"))
        return Promise.resolve({ items: SHARES, total: 550, group_names: names, components: ["licenses", "support"], ...meta }) as never;
      if (path.startsWith("/reports/cost-sankey"))
        return Promise.resolve({
          nodes: SNODES.map((n) => (n.id.startsWith("group:") && names[n.id.slice(6)] ? { ...n, name: names[n.id.slice(6)] } : n)),
          links: SLINKS,
          total: 550,
          ...meta,
        }) as never;
      if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
      return Promise.resolve({ items: HIERARCHY, total: HIERARCHY.length }) as never;
    });
  const treemap = () => echartState.byName("Running costs");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- option trees are plain JSON
  const tiles = (): any[] => treemap().option.series[0].data.flatMap((g: any) => g.children);
  const sankey = () => echartState.byName("Sankey chart view");
  // eslint-disable-next-line @typescript-eslint/no-explicit-any -- option trees are plain JSON
  const sankeySeries = (): any => sankey().option.series[0];
  const sankeyIds = (): string[] => sankeySeries().data.map((d: { name: string }) => d.name);
  const texts = (row: HTMLElement) => within(row).getAllByRole("cell").map((c) => c.textContent);

  beforeEach(() => {
    mockProviders();
  });

  it("offers Provider in Group by for the Application, IT Component and combined views", async () => {
    for (const cardTypeKey of ["Application", "ITComponent", "Application+ITComponent"]) {
      consumedConfig = { view: "table", cardTypeKey };
      const { unmount } = renderCost();
      await userEvent.click(await screen.findByLabelText("Group By"));
      expect(await screen.findByRole("option", { name: "Provider" })).toBeInTheDocument();
      unmount();
    }
  });

  it("group_by=provider is sent and tiles are one per card and provider", async () => {
    consumedConfig = { view: "chart", groupBy: "provider" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    expect(shareCalls("/reports/cost-treemap").at(-1)).toContain("group_by=provider");
    expect(tiles().map((d) => d.id).sort()).toEqual(["crm|p1", "erp|p1", "erp|p2", "web|__other__"]);
    expect(tiles().filter((d) => d.cardId === "erp")).toHaveLength(2);
  });

  it("a tile click opens the card and right click drills into the tile's own provider group", async () => {
    consumedConfig = { view: "chart", groupBy: "provider" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    act(() => treemap().onClick!({ data: { id: "erp|p2", cardId: "erp" } }));
    expect(await screen.findByTestId("side-panel")).toHaveTextContent("erp");
    act(() => treemap().onContextMenu!({ data: { id: "erp|p2", cardId: "erp" } }));
    const back = await screen.findByRole("button", { name: /back/i });
    expect(back.parentElement).toHaveTextContent("Globex");
    expect(back.parentElement).not.toHaveTextContent("Acme");
  });

  it("the group legend names providers from group_names and keeps two same-name providers apart", async () => {
    mockProviders({ p1: "Acme", p2: "Acme" });
    consumedConfig = { view: "chart", groupBy: "provider" };
    renderCost();
    const legend = await screen.findByTestId("cost-legend");
    expect(within(legend).getAllByText("Acme")).toHaveLength(2);
    expect(within(legend).getByText("Unspecified")).toBeInTheDocument();
    expect(within(legend).queryByText("p1")).not.toBeInTheDocument();
  });

  it("the delta badge uses the baseline of the same card and provider", async () => {
    mockProviders(NAMES, (path) =>
      path.startsWith("/reports/cost-treemap") && !path.includes("fiscal_year")
        ? { items: [{ ...SHARES[0], cost: 200 }, { ...SHARES[2], cost: 50 }], total: 250, group_names: NAMES, ...meta }
        : undefined,
    );
    consumedConfig = { view: "chart", groupBy: "provider", fiscalYearParam: 2025 };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() => expect(tiles().find((d) => d.id === "erp|p1").deltaPct).toBe(0.5));
    expect(tiles().find((d) => d.id === "erp|p2").deltaPct).toBe(1);
    expect(tiles().find((d) => d.id === "crm|p1").deltaPct).toBeNull();
    expect(shareCalls("/reports/cost-treemap").some((p) => !p.includes("fiscal_year") && p.includes("group_by=provider"))).toBe(true);
  });

  it("the year-on-year % of a row uses the prior year's share of the same card and provider", async () => {
    mockProviders(NAMES, (path) =>
      path.includes("fiscal_year=2024")
        ? { items: [{ ...SHARES[0], cost: 300 }, { ...SHARES[2], cost: 50 }], total: 350, group_names: NAMES, ...meta }
        : undefined,
    );
    consumedConfig = { view: "table", groupBy: "provider", fiscalYearParam: 2025 };
    renderCost();
    await screen.findByTestId("cost-group-swatch-p2");
    const globexRow = screen.getByTestId("cost-group-swatch-p2").closest("tr")!.nextElementSibling as HTMLElement;
    await waitFor(() => expect(texts(globexRow).at(-1)).toBe("+100.0%"));
    expect(shareCalls("/reports/cost-treemap").some((p) => p.includes("fiscal_year=2024") && p.includes("group_by=provider"))).toBe(true);
  });

  it("the table shows one row per card and provider with the share's own columns, subtotals and a footer that count every cost once", async () => {
    consumedConfig = { view: "table", groupBy: "provider" };
    renderCost();
    await screen.findByTestId("cost-group-swatch-p1");
    const header = (key: string) => screen.getByTestId(`cost-group-swatch-${key}`).closest("tr")!;
    await waitFor(() => expect(texts(header("p1")).slice(1, 4)).toEqual(["$300", "$100", "$400"]));
    expect(texts(header("p2")).slice(1, 4)).toEqual(["$100", "$0", "$100"]);
    const rows = screen.getAllByRole("row").filter((r) => within(r).queryByTestId("cost-row-name"));
    expect(rows.map((r) => [within(r).getByTestId("cost-row-name").textContent, ...texts(r).slice(1, 4)])).toEqual([
      ["ERP", "$200", "$100", "$300"],
      ["CRM", "$100", "$0", "$100"],
      ["ERP", "$100", "$0", "$100"],
      ["Web", "$0", "$50", "$50"],
    ]);
    expect(texts(screen.getAllByRole("row").at(-1)!).slice(1, 4)).toEqual(["$400", "$150", "$550"]);
  });

  it("in the Sankey view the legend and tooltips name providers from the group nodes, not their ids", async () => {
    consumedConfig = { view: "sankey", groupBy: "provider" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(sankeyIds()).toContain("group:p1"));
    const legend = within(await screen.findByTestId("cost-legend"));
    expect(legend.getByText("Acme")).toBeInTheDocument();
    expect(legend.getByText("Globex")).toBeInTheDocument();
    expect(sankeySeries().label.formatter({ name: "group:p2" })).toBe("Globex");
    const tip = sankey().option.tooltip.formatter({ dataType: "edge", value: 100, data: { source: "group:p2", target: "erp" } });
    expect(tip).toContain("Globex");
    expect(tip).not.toContain("p2");
  });

  it("Sankey: a card hanging under two providers shows one node and two links, and takes the colour of its larger share", async () => {
    consumedConfig = { view: "sankey", groupBy: "provider" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(sankeyIds()).toContain("erp"));
    expect(sankeyIds().filter((id) => id === "erp")).toHaveLength(1);
    const into = sankeySeries()
      .links.filter((l: { target: string }) => l.target === "erp")
      .map((l: { source: string; value: number }) => [l.source, l.value]);
    expect(into).toEqual([["group:p1", 300], ["group:p2", 100]]);
    const colour = (id: string) => sankeySeries().data.find((d: { name: string }) => d.name === id).itemStyle.color;
    expect(colour("erp")).toBe(memberShade(CHART_CATEGORICAL.light[0], 0, 2));
  });

  it("Sankey: drilling a card that hangs under two providers keeps every share of it", async () => {
    consumedConfig = { view: "sankey", groupBy: "provider" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(sankeyIds()).toContain("erp"));
    act(() => sankey().onContextMenu!({ dataType: "node", name: "erp" }));
    await waitFor(() => expect(sankeyIds()).not.toContain("crm"));
    expect(sankeyIds().sort()).toEqual(["erp", "group:p1", "group:p2", "item:licenses", "item:support"]);
    expect(flowOf("group:p1", "erp")).toBe(300);
    expect(flowOf("group:p2", "erp")).toBe(100);
    expect(flowOf("item:licenses", "group:p1")).toBe(200);
    expect(flowOf("item:licenses", "group:p2")).toBe(100);
  });

  it("a right click on one share's tile shows the whole card in the treemap, the table and the trend", async () => {
    consumedConfig = { view: "chart", groupBy: "provider", fiscalYearParam: 2027 };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    act(() => treemap().onContextMenu!({ data: { id: "erp|p1", cardId: "erp" } }));
    await waitFor(() =>
      expect(echartState.byName("Running costs").option.series[0].data.map((d: { value: number }) => d.value)).toEqual([300, 100]),
    );
    expect(await screen.findByTestId("cost-trend-chart")).toHaveAttribute("data-selection", "card:erp");
    await userEvent.click(screen.getByRole("button", { name: /table view/i }));
    await screen.findByRole("table");
    const rows = screen.getAllByRole("row");
    expect(texts(rows.at(-1)!).slice(1, 4)).toEqual(["$300", "$100", "$400"]);
    expect(rows.filter((r) => within(r).queryByTestId("cost-row-name"))).toHaveLength(2);
  });

  it("a group drill still shows only that group's shares", async () => {
    consumedConfig = { view: "chart", groupBy: "provider" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    act(() => treemap().onContextMenu!({ data: { key: "p2" } }));
    await userEvent.click(await screen.findByRole("button", { name: /table view/i }));
    await screen.findByRole("table");
    const rows = screen.getAllByRole("row");
    expect(rows.filter((r) => within(r).queryByTestId("cost-row-name"))).toHaveLength(1);
    expect(texts(rows.at(-1)!).slice(1, 4)).toEqual(["$100", "$0", "$100"]);
  });

  it("the table under Provider grouping makes no per-item breakdown request; without it, it does", async () => {
    consumedConfig = { view: "table", groupBy: "provider" };
    const { unmount } = renderCost();
    await screen.findByTestId("cost-group-swatch-p1");
    expect(shareCalls("/reports/cost-sankey")).toHaveLength(0);
    unmount();
    consumedConfig = { view: "table" };
    renderCost();
    await waitFor(() => expect(shareCalls("/reports/cost-sankey").length).toBeGreaterThan(0));
  });

  const flowOf = (from: string, to: string) =>
    sankeySeries().links.find((l: { source: string; target: string }) => l.source === from && l.target === to)?.value;

  it("Sankey: a drill into one provider sums the exact link costs of its shares, not a proportional scaling", async () => {
    consumedConfig = { view: "sankey", groupBy: "provider" };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(sankeyIds()).toContain("erp"));
    act(() => sankey().onContextMenu!({ dataType: "node", name: "group:p1" }));
    await waitFor(() => expect(sankeyIds()).not.toContain("group:p2"));
    expect(flowOf("item:licenses", "group:p1")).toBe(300);
    expect(flowOf("item:support", "group:p1")).toBe(100);
  });

  it("Sankey: a scope sums the exact link costs of each provider's share of the kept card", async () => {
    consumedConfig = { view: "sankey", groupBy: "provider", scopeIds: ["erp"] };
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(sankeyIds()).not.toContain("crm"));
    expect(flowOf("item:licenses", "group:p1")).toBe(200);
    expect(flowOf("item:support", "group:p1")).toBe(100);
    expect(flowOf("item:licenses", "group:p2")).toBe(100);
  });

  it("table: with one item selected, another item's column shows the provider's own amount", async () => {
    consumedConfig = { view: "table", groupBy: "provider", costField: "support" };
    renderCost();
    await screen.findByTestId("cost-group-swatch-p1");
    const rows = screen.getAllByRole("row").filter((r) => within(r).queryByTestId("cost-row-name"));
    const erpP1 = rows.find((r) => within(r).getByTestId("cost-row-name").textContent === "ERP")!;
    expect(texts(erpP1).slice(1, 3)).toEqual(["$200", "$100"]);
  });
});

describe("CostReport field and relation filters", () => {
  const costCalls = () =>
    vi.mocked(api.get).mock.calls
      .map(([p]) => String(p))
      .filter((p) => p.startsWith("/reports/cost-treemap") || p.startsWith("/reports/cost-sankey"));
  const param = (path: string) => new URL(path, "http://x").searchParams.get("card_filters");

  const fy = (path: string) => new URL(path, "http://x").searchParams.get("fiscal_year");
  const kinds = (view: string): [string, (p: string) => boolean][] =>
    view === "sankey"
      ? [["sankey", (p) => p.startsWith("/reports/cost-sankey") && fy(p) === "2027"]]
      : [
          ["treemap", (p) => p.startsWith("/reports/cost-treemap") && fy(p) === "2027"],
          ...(view === "table"
            ? ([
                ["prior-year", (p) => p.startsWith("/reports/cost-treemap") && fy(p) === null],
                ["breakdown", (p) => p.startsWith("/reports/cost-sankey")],
              ] as [string, (p: string) => boolean][])
            : ([["baseline", (p) => p.startsWith("/reports/cost-treemap") && fy(p) === null]] as [
                string,
                (p: string) => boolean,
              ][])),
        ];

  // The first render fetches before the saved config lands, so the last request of each kind is the one that counts.
  it.each(["table", "chart", "sankey"])("sends card_filters on every %s view request and to the trend chart", async (view) => {
    consumedConfig = { view, fiscalYearParam: 2027, cardFilters: ACME_FILTER };
    renderCost();
    for (const [name, matches] of kinds(view)) {
      await waitFor(() => {
        const last = costCalls().filter(matches).at(-1);
        expect(last, name).toBeDefined();
        expect(param(last!), name).toBe(ACME_PARAM);
      });
    }
    await waitFor(() => expect(screen.getByTestId("cost-trend-chart")).toHaveAttribute("data-card-filters", ACME_PARAM));
  });

  it("sends no card_filters while nothing is filtered", async () => {
    consumedConfig = { view: "table" };
    renderCost();
    await waitFor(() => expect(costCalls().length).toBeGreaterThan(0));
    expect(costCalls().every((p) => param(p) === null)).toBe(true);
  });

  const pickAcme = async () => {
    const [provider] = await screen.findAllByRole("combobox", { name: "Provider" });
    fireEvent.mouseDown(provider);
    fireEvent.click(within(screen.getByRole("listbox")).getByText("Acme"));
  };

  it("a filter change resets the drill and refetches with the filter", async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    act(() => echartState.byName("Running costs").onContextMenu!({ data: { id: "crm" } }));
    await screen.findByRole("button", { name: /back/i });
    await pickAcme();
    await waitFor(() => expect(screen.queryByRole("button", { name: /back/i })).not.toBeInTheDocument());
    // Key order differs from a restored filter, the content does not.
    await waitFor(() => expect(JSON.parse(param(treemapPaths().at(-1)!) ?? "null")).toEqual(JSON.parse(ACME_PARAM)));
  });

  it("the filter and its collapsed state are saved with the report config and restored", async () => {
    consumedConfig = { view: "table", cardFilters: ACME_FILTER, filtersCollapsed: true };
    renderCost();
    await waitFor(() => expect(vi.mocked(useSavedReport).mock.results.at(-1)?.value.persistConfig).toHaveBeenLastCalledWith(
      expect.objectContaining({ cardFilters: { Application: JSON.parse(ACME_PARAM).Application }, filtersCollapsed: true }),
    ));
    expect(await screen.findByRole("button", { name: /Application Filters/ })).toHaveAttribute("aria-expanded", "false");
  });

  it("toggling a type off stops sending its filter and keeps its stored value", async () => {
    consumedConfig = { view: "table", cardTypeKey: "Application+ITComponent", cardFilters: ACME_FILTER };
    renderCost();
    await waitFor(() => expect(param(treemapPaths().at(-1)!)).toBe(ACME_PARAM));
    await screen.findByRole("group", { name: /card type/i });
    await userEvent.click(typeButton("Application"));
    await waitFor(() => expect(lastTreemapType()).toBe("ITComponent"));
    await waitFor(() => expect(param(treemapPaths().at(-1)!)).toBeNull());
    await userEvent.click(typeButton("Application"));
    await waitFor(() => expect(param(treemapPaths().at(-1)!)).toBe(ACME_PARAM));
  });

  it("keeps the report working and says filters are unavailable when the options fail", async () => {
    const defaultGet = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path: string, ...args: unknown[]) =>
      path.startsWith("/reports/cost-filter-options")
        ? (Promise.reject(new Error("boom")) as never)
        : (defaultGet(path, ...(args as [])) as never),
    );
    consumedConfig = { view: "table" };
    renderCost();
    expect(await screen.findByText("Filters are unavailable right now")).toBeInTheDocument();
    expect((await screen.findAllByText("ERP")).length).toBeGreaterThan(0);
  });

  it("clears the filters with the page reset", async () => {
    consumedConfig = { view: "table", cardFilters: ACME_FILTER };
    renderCost();
    await waitFor(() => expect(param(treemapPaths().at(-1)!)).toBe(ACME_PARAM));
    await userEvent.click(await screen.findByRole("button", { name: /reset/i }));
    await waitFor(() => expect(param(treemapPaths().at(-1)!)).toBeNull());
  });
});

describe("CostReport keeps the answers it loaded", () => {
  const reportPaths = () =>
    vi.mocked(api.get).mock.calls.map(([p]) => String(p)).filter((p) => /^\/reports\/cost-(treemap|sankey)/.test(p));
  const costFieldOf = (p: string) => new URL(p, "http://x").searchParams.get("cost_field");
  const pickItem = async (name: string) => {
    await userEvent.click(screen.getByLabelText("Cost Field"));
    await userEvent.click(await screen.findByRole("option", { name }));
  };
  const forecast = (view: string) => {
    consumedConfig = { view, cardTypeKey: "Application", fiscalYearParam: 2027 };
  };
  /** Picks the item and returns the report requests that went out once its own main request is in. */
  const newRequestsAfterPicking = async (name: string, field: string) => {
    const before = reportPaths().length;
    await pickItem(name);
    await waitFor(() => expect(reportPaths().slice(before).some((p) => costFieldOf(p) === field)).toBe(true));
    return reportPaths().slice(before);
  };

  it("sends one request for a new cost item in the Sankey view", async () => {
    forecast("sankey");
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    const sent = await newRequestsAfterPicking("Licenses", "licenses");
    expect(sent).toHaveLength(1);
    expect(sent[0]).toMatch(/^\/reports\/cost-sankey\?/);
    expect(sent[0]).toContain("fiscal_year=2027");
  });

  it("sends the main request and the baseline for a new cost item in the treemap view", async () => {
    forecast("chart");
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() => expect(reportPaths()).toHaveLength(2));
    const sent = await newRequestsAfterPicking("Licenses", "licenses");
    expect(sent.filter((p) => p.startsWith("/reports/cost-treemap"))).toHaveLength(2);
    expect(sent.filter((p) => p.includes("fiscal_year=2027"))).toHaveLength(1);
    expect(sent.filter((p) => !p.includes("fiscal_year"))).toHaveLength(1);
    expect(sent).toHaveLength(2);
  });

  it("sends the main request and the previous year for a new cost item in the table view", async () => {
    forecast("table");
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(within(chart()).getAllByText("ERP").length).toBeGreaterThan(0));
    const sent = await newRequestsAfterPicking("Licenses", "licenses");
    expect(sent.filter((p) => p.includes("fiscal_year=2027"))).toHaveLength(1);
    expect(sent.filter((p) => !p.includes("fiscal_year"))).toHaveLength(1);
    expect(sent).toHaveLength(2);
  });

  it("sends nothing when the cost item is one already shown", async () => {
    forecast("chart");
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await newRequestsAfterPicking("Licenses", "licenses");
    const before = reportPaths().length;
    await pickItem("TCO");
    await waitFor(() => expect(echartState.byName("Running costs")).toBeDefined());
    expect(reportPaths()).toHaveLength(before);
  });

  it("sends nothing when going to a fiscal year already shown and back", async () => {
    forecast("chart");
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    await waitFor(() => expect(reportPaths()).toHaveLength(2));
    await yearSlider();
    await prevYear();
    await waitFor(() => expect(screen.getByRole("slider", { name: "Fiscal year" })).toHaveAttribute("aria-valuenow", "2026"));
    await nextYear();
    await waitFor(() => expect(screen.getByRole("slider", { name: "Fiscal year" })).toHaveAttribute("aria-valuenow", "2027"));
    expect(reportPaths()).toHaveLength(2);
  });

  it("still requests again for another card type", async () => {
    forecast("chart");
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    const before = reportPaths().length;
    await userEvent.click(typeButton("IT Component"));
    await waitFor(() => expect(reportPaths().slice(before).some((p) => p.includes("ITComponent"))).toBe(true));
  });

  it("still requests again for another group-by", async () => {
    mockTierMetamodel();
    forecast("chart");
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    const before = reportPaths().length;
    await userEvent.click(screen.getByLabelText("Group By"));
    await userEvent.click(await screen.findByRole("option", { name: "Tier" }));
    await waitFor(() => expect(reportPaths().slice(before).some((p) => p.includes("group_by=field%3Atier"))).toBe(true));
  });

  it("still requests again for another filter", async () => {
    forecast("chart");
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    const before = reportPaths().length;
    const [provider] = await screen.findAllByRole("combobox", { name: "Provider" });
    fireEvent.mouseDown(provider);
    fireEvent.click(within(screen.getByRole("listbox")).getByText("Acme"));
    await waitFor(() => expect(reportPaths().slice(before).some((p) => p.includes("card_filters="))).toBe(true));
  });
});

describe("CostReport reload", () => {
  const treemapCalls = () => vi.mocked(api.get).mock.calls.filter(([p]) => String(p).startsWith("/reports/cost-treemap")).length;
  const treemapAnswer = (cost: number) => ({
    items: [{ id: "erp", name: "ERP", cost, attributes: {} }],
    total: cost,
    components: [],
    fiscal_year: 2026,
    current_fiscal_year: 2026,
    fiscal_year_start: 1,
  });
  /** From now on every main request waits for the test; returns the resolvers in call order. */
  const holdTreemap = () => {
    const held: { resolve: (v: unknown) => void; reject: (e: Error) => void }[] = [];
    const defaultGet = vi.mocked(api.get).getMockImplementation()!;
    vi.mocked(api.get).mockImplementation((path: string, ...args: unknown[]) =>
      path.startsWith("/reports/cost-treemap")
        ? (new Promise((resolve, reject) => held.push({ resolve, reject })) as never)
        : (defaultGet(path, ...args as []) as never),
    );
    return { held, defaultGet };
  };
  const refreshButton = () => screen.getByRole("button", { name: "Refresh" });
  const loaded = async () => {
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(screen.getAllByText("ERP").length).toBeGreaterThan(0));
  };
  const openErpInChartView = async () => {
    consumedConfig = { view: "chart" };
    renderCost();
    await screen.findByRole("img", { name: "Running costs" });
    act(() => echartState.byName("Running costs").onClick!({ data: { id: "erp" } }));
    await screen.findByTestId("side-panel");
  };

  it("offers a Refresh button among the shell's actions, which print.css hides in print", async () => {
    await loaded();
    expect(refreshButton().closest(".report-actions")).not.toBeNull();
  });

  it("re-sends the main request when Refresh is pressed", async () => {
    await loaded();
    const before = treemapCalls();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(treemapCalls()).toBe(before + 1));
  });

  it("keeps the old figures, shows progress and disables Refresh while it reloads", async () => {
    await loaded();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    const { held } = holdTreemap();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(held).toHaveLength(1));
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(refreshButton()).toBeDisabled();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getAllByText("ERP").length).toBeGreaterThan(0);
    await act(async () => held[0].resolve(treemapAnswer(777)));
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
    expect(refreshButton()).toBeEnabled();
    expect(screen.getAllByText("$777").length).toBeGreaterThan(0);
  });

  it("names the reload progress bar for assistive technology", async () => {
    await loaded();
    const { held } = holdTreemap();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(held).toHaveLength(1));
    expect(await screen.findByRole("progressbar", { name: "Loading..." })).toBeInTheDocument();
    await act(async () => held[0].resolve(treemapAnswer(500)));
  });

  it("reloads when the card side panel is closed, the old figures staying on screen", async () => {
    await openErpInChartView();
    const before = treemapCalls();
    const { held } = holdTreemap();
    await userEvent.click(screen.getByRole("button", { name: "close panel" }));
    expect(screen.queryByTestId("side-panel")).not.toBeInTheDocument();
    await waitFor(() => expect(held).toHaveLength(1));
    expect(treemapCalls()).toBe(before + 1);
    expect(screen.getByRole("img", { name: "Running costs" })).toBeInTheDocument();
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    await act(async () => held[0].resolve(treemapAnswer(500)));
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
    expect(JSON.stringify(echartState.byName("Running costs").option)).toContain("500");
  });

  it("ends the progress and re-enables Refresh when a reload fails, the old figures staying", async () => {
    await loaded();
    const quiet = vi.spyOn(console, "error").mockImplementation(() => {});
    const { held } = holdTreemap();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(held).toHaveLength(1));
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    await act(async () => held[0].reject(new Error("offline")));
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
    expect(refreshButton()).toBeEnabled();
    expect(screen.getByRole("table")).toBeInTheDocument();
    expect(screen.getAllByText("ERP").length).toBeGreaterThan(0);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "The report could not be reloaded. The figures shown may be out of date.",
    );
    quiet.mockRestore();
  });

  it("removes the reload alert when a later Refresh succeeds", async () => {
    await loaded();
    const quiet = vi.spyOn(console, "error").mockImplementation(() => {});
    const { held } = holdTreemap();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(held).toHaveLength(1));
    await act(async () => held[0].reject(new Error("offline")));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(held).toHaveLength(2));
    await act(async () => held[1].resolve(treemapAnswer(500)));
    await waitFor(() => expect(screen.queryByRole("alert")).not.toBeInTheDocument());
    quiet.mockRestore();
  });

  it("does not leave the progress on when costs.view is lost during a reload and granted again", async () => {
    const view = renderCost();
    await screen.findByRole("table");
    const { held, defaultGet } = holdTreemap();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(held).toHaveLength(1));
    authPermissions = {};
    view.rerender(<MemoryRouter><CostReport /></MemoryRouter>);
    expect(await screen.findByText("Cost data restricted")).toBeInTheDocument();
    expect(screen.queryByRole("progressbar")).not.toBeInTheDocument();
    authPermissions = { "costs.view": true };
    vi.mocked(api.get).mockImplementation(defaultGet);
    view.rerender(<MemoryRouter><CostReport /></MemoryRouter>);
    await screen.findByRole("table");
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
    expect(refreshButton()).toBeEnabled();
  });

  it("shows the last answer and ends the progress when the panel closes during a Refresh", async () => {
    await openErpInChartView();
    const { held } = holdTreemap();
    await userEvent.click(refreshButton());
    await waitFor(() => expect(held).toHaveLength(1));
    await userEvent.click(screen.getByRole("button", { name: "close panel" }));
    await waitFor(() => expect(held).toHaveLength(2));
    await act(async () => held[1].resolve(treemapAnswer(777)));
    await act(async () => held[0].resolve(treemapAnswer(111)));
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
    expect(refreshButton()).toBeEnabled();
    const drawn = JSON.stringify(echartState.byName("Running costs").option);
    expect(drawn).toContain("777");
    expect(drawn).not.toContain("111");
  });
});

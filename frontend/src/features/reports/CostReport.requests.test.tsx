/**
 * What the Running costs page asks the server, with the real history chart (CostReport.test.tsx
 * stubs it): the history shares the page's cache, so an answer already loaded is never asked twice.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { createRef } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import i18n from "@/i18n";
import { installResizeObserver } from "@/test/dom";
import CostReport from "./CostReport";

vi.mock("react-router", async () => ({
  ...(await vi.importActual("react-router")),
  useNavigate: () => vi.fn(),
  useSearchParams: () => [new URLSearchParams(), vi.fn()],
}));
vi.mock("@/api/client", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/api/client")>()), api: { get: vi.fn(), post: vi.fn(), upload: vi.fn() } }));
vi.mock("@/hooks/useMetamodel", () => ({ useMetamodel: vi.fn() }));
vi.mock("@/hooks/useSavedReport", () => ({ useSavedReport: vi.fn() }));
vi.mock("@/hooks/useThumbnailCapture", () => ({ useThumbnailCapture: vi.fn() }));
vi.mock("@/hooks/useCurrency", () => ({
  useCurrency: () => ({
    fmt: { format: (v: number) => `$${v}` },
    fmtShort: (v: number) => `$${v}`,
    symbol: "$",
    currency: "USD",
    loading: false,
    invalidate: () => {},
  }),
}));
vi.mock("@/components/charts/EChart", () => import("@/test/echartMock").then((m) => m.echartModule()));
vi.mock("./SaveReportDialog", () => ({ default: () => null }));
vi.mock("@/hooks/useAuth", () => ({
  useAuth: () => ({ user: { permissions: { "costs.view": true } } }),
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
  has_hierarchy: false,
  fields_schema: [
    { section: "Costs", fields: [{ key: "costTotalAnnual", label: "Total Annual Cost", type: "cost" }] },
  ],
};
const CATALOGUE = [
  { id: "1", key: "licenses", label: "Licenses", sort_order: 1, archived: false, translations: {} },
  { id: "2", key: "support", label: "Support", sort_order: 2, archived: false, translations: {} },
];
const ITEMS = [{ id: "erp", name: "ERP", cost: 500, attributes: {} }];

let consumedConfig: Record<string, unknown> | null = null;
let restoreResizeObserver: () => void;

const yearOf = (path: string) => Number(new URL(path, "http://x").searchParams.get("fiscal_year") ?? 2026);
const reportCalls = (kind: "sankey" | "treemap") =>
  vi.mocked(api.get).mock.calls.map(([p]) => String(p)).filter((p) => p.startsWith(`/reports/cost-${kind}`));
const fieldOf = (p: string) => new URL(p, "http://x").searchParams.get("cost_field");

beforeEach(async () => {
  await i18n.changeLanguage("en");
  vi.clearAllMocks();
  echartState.reset();
  restoreResizeObserver = installResizeObserver();
  vi.mocked(api.get).mockImplementation((path: string) => {
    const meta = { fiscal_year: yearOf(path), current_fiscal_year: 2026, fiscal_year_start: 1 };
    if (path.startsWith("/reports/cost-treemap")) {
      return Promise.resolve({ items: ITEMS, total: 500, components: [], ...meta }) as never;
    }
    if (path.startsWith("/reports/cost-sankey")) {
      return Promise.resolve({
        nodes: [{ id: "erp", name: "ERP", type: "Application", costs: { licenses: 300, support: 200 } }],
        links: [],
        total: 500,
        ...meta,
      }) as never;
    }
    if (path.startsWith("/metamodel/cost-item-types")) return Promise.resolve(CATALOGUE) as never;
    if (path.startsWith("/reports/cost-filter-options")) {
      return Promise.resolve({ fields_schema: [], relation_types: [], groupable_types: {}, tag_groups: [] }) as never;
    }
    return Promise.resolve({ items: [], total: 0 }) as never;
  });
  vi.mocked(useMetamodel).mockReturnValue({
    types: [APP_TYPE],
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
  vi.mocked(useThumbnailCapture).mockReturnValue({ chartRef: createRef(), thumbnail: undefined, captureAndSave: vi.fn() } as never);
});
afterEach(() => restoreResizeObserver());

const renderCost = () =>
  render(
    <MemoryRouter>
      <CostReport />
    </MemoryRouter>,
  );
const forecast = (view: string) => {
  consumedConfig = { view, cardTypeKey: "Application", fiscalYearParam: 2027 };
};
const pickItem = async (name: string) => {
  await userEvent.click(screen.getByLabelText("Cost Field"));
  await userEvent.click(await screen.findByRole("option", { name }));
};

describe("CostReport requests with the history chart", () => {
  it("asks for six Sankey answers in the Forecast year, the main request among them", async () => {
    forecast("sankey");
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(reportCalls("sankey")).toHaveLength(6));
    expect(new Set(reportCalls("sankey")).size).toBe(6);
  });

  it("shares the breakdown with the history's Forecast year in the table view", async () => {
    forecast("table");
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(reportCalls("sankey")).toHaveLength(6));
    expect(reportCalls("sankey").filter((p) => p.includes("fiscal_year=2027"))).toHaveLength(1);
  });

  it("asks nothing the history already holds when the cost item changes or the current year is picked", async () => {
    forecast("table");
    renderCost();
    await screen.findByRole("table");
    await waitFor(() => expect(reportCalls("sankey")).toHaveLength(6));
    const sankeyBefore = reportCalls("sankey").length;
    const treemapBefore = reportCalls("treemap").length;
    await pickItem("Licenses");
    await waitFor(() => expect(reportCalls("treemap").slice(treemapBefore).some((p) => fieldOf(p) === "licenses")).toBe(true));
    expect(reportCalls("sankey")).toHaveLength(sankeyBefore);
    const newTreemap = reportCalls("treemap").slice(treemapBefore);
    expect(newTreemap).toHaveLength(2);
    expect(newTreemap.every((p) => fieldOf(p) === "licenses")).toBe(true);

    await userEvent.click(screen.getByRole("button", { name: "Previous fiscal year" }));
    await waitFor(() => expect(screen.getByRole("slider", { name: "Fiscal year" })).toHaveAttribute("aria-valuenow", "2026"));
    expect(reportCalls("sankey")).toHaveLength(sankeyBefore);
  });

  it("re-sends the main request and the six history requests when Refresh is pressed in the Forecast year", async () => {
    forecast("sankey");
    renderCost();
    await screen.findByTestId("cost-sankey-panel");
    await waitFor(() => expect(reportCalls("sankey")).toHaveLength(6));
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    await waitFor(() => expect(reportCalls("sankey")).toHaveLength(12));
    await waitFor(() => expect(screen.queryByRole("progressbar")).not.toBeInTheDocument());
  });
});

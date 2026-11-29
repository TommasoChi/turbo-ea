import { beforeEach, describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { PpmFinancials, PpmRollupOut } from "@/types";
import type { ComponentProps } from "react";

const query = vi.hoisted(() => ({ data: undefined as PpmFinancials | undefined, loading: false, error: null as Error | null, refetch: vi.fn() }));
const completion = vi.hoisted(() => ({ data: { completion: 50, wbs_count: 2 } as { completion: number; wbs_count: number } | undefined }));
const chartOptions = vi.hoisted(() => ({ titles: [] as unknown[] }));
vi.mock("@/components/charts/EChart", () => ({
  EXPORT_DPR: 2,
  default: ({ option }: { option: unknown }) => { chartOptions.titles.push(option); return <div role="img" />; },
}));
vi.mock("./usePpmFinancials", () => ({
  usePpmFinancials: () => query,
  usePpmCompletion: () => completion,
  usePpmFinancialAmount: () => (value: string | number | null | undefined) => value == null ? "—" : "$" + String(value),
}));
vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("@/hooks/useIsRtl", () => import("@/test/hooks").then((m) => m.useIsRtlModule()));
vi.mock("./PpmFinancialRowForm", () => ({ default: () => null }));

import PpmCostTab from "./PpmCostTab";

const financials: PpmFinancials = {
  initiative_id: "i1",
  budget_lines: [{ id: "b1", fiscal_year: 2026, category: "opex", description: "Software", amount: "100.13", total_cost_items: "100.13", total_invoiced: "30.11", remaining_to_invoice: "70.02" }],
  budget_subtotals: [],
  budget_totals: { amount: "100.13", total_cost_items: "100.13", total_invoiced: "30.11", remaining_to_invoice: "70.02" },
  cost_items: [{ id: "c1", budget_line_id: "b1", description: "Renewal", category: "opex", planned: "0", actual: "100.13", date: null, total_invoiced: "30.11", remaining_to_invoice: "70.02" }],
  invoice_access: true,
  invoices: [],
  actual_invoiced: "30.11",
  field_definitions: {},
};

beforeEach(() => { chartOptions.titles = []; completion.data = { completion: 50, wbs_count: 2 }; query.data = financials; query.error = null; query.loading = false; query.refetch.mockReset(); });

describe("PpmCostTab financial projection", () => {
  it("uses exact server budget and invoice amounts", async () => {
    render(<PpmCostTab initiativeId="i1" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit />);
    expect(screen.getAllByText("$100.13").length).toBeGreaterThan(0);
    expect(screen.getAllByText("$30.11").length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
    expect(screen.getByText("Renewal")).toBeInTheDocument();
  });

  it("does not display the prior initiative while the current query is unavailable", () => {
    query.data = undefined;
    query.loading = true;
    render(<PpmCostTab initiativeId="i2" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit />);
    expect(screen.queryByText("Software")).not.toBeInTheDocument();
    expect(screen.queryByText("$100.13")).not.toBeInTheDocument();
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
  });

  it("hides financial data when the current request fails", () => {
    query.data = undefined;
    query.error = new Error("Denied");
    render(<PpmCostTab initiativeId="i2" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit />);
    expect(screen.getByRole("alert")).toHaveTextContent("Denied");
    expect(screen.queryByText("Software")).not.toBeInTheDocument();
  });
});

describe("PpmCostTab charts", () => {
  it("hands the charts the same option while the data does not change", () => {
    const { rerender } = render(<PpmCostTab initiativeId="i1" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit />);
    rerender(<PpmCostTab initiativeId="i1" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit />);
    const options = chartOptions.titles;
    expect(options.length).toBeGreaterThanOrEqual(2);
    expect(options[options.length - 1]).toBe(options[options.length - 2]);
  });
});

describe("PpmCostTab write access", () => {
  it("offers adding a budget line when canEdit", () => {
    render(<PpmCostTab initiativeId="i1" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit />);
    expect(screen.getByRole("button", { name: "Add Budget Line" })).toBeInTheDocument();
  });

  it("is read-only without canEdit, whatever the user's app permissions", () => {
    render(<PpmCostTab initiativeId="i1" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit={false} />);
    expect(screen.queryByRole("button", { name: "Add Budget Line" })).not.toBeInTheDocument();
    expect(screen.getAllByText("$100.13").length).toBeGreaterThan(0);
  });

  it("renders when the server sends no budget totals", () => {
    query.data = { ...financials, budget_totals: null };
    render(<PpmCostTab initiativeId="i1" costLines={[]} rollup={null} onRefresh={vi.fn()} canEdit={false} />);
    expect(screen.queryByText(/NaN/)).not.toBeInTheDocument();
    expect(screen.getByText("Software")).toBeInTheDocument();
  });
});

const renderTab = (rollup: PpmRollupOut | null = null, props: Partial<ComponentProps<typeof PpmCostTab>> = {}) =>
  render(<PpmCostTab initiativeId="i1" costLines={[]} rollup={rollup} onRefresh={vi.fn()} canEdit {...props} />);

describe("PpmCostTab strip and Provider charts", () => {
  it("the strip shows Total Cost, invoicing and earned value", () => {
    renderTab();
    for (const label of ["Total Budget", "Total Cost", "Variance", "Total Invoiced", "Remaining to Invoice", "Earned value (estimate)"]) {
      expect(screen.getAllByText(label).length).toBeGreaterThan(0);
    }
    expect(screen.queryByText("Total Actual")).not.toBeInTheDocument();
  });

  it("Spend over time is gone and the Provider charts are in", () => {
    renderTab();
    expect(screen.queryByText("Spend over time")).not.toBeInTheDocument();
    expect(screen.getByText("Are we invoiced as we spend?")).toBeInTheDocument();
  });

  it("a derived cost side reads invoices and Providers from the rollup", () => {
    query.data = { ...financials, budget_lines: [], budget_totals: null, cost_items: [], actual_invoiced: "0", field_definitions: { budget: { provider_field_key: "prov" } } as never };
    const rollup: PpmRollupOut = {
      descendant_count: 2, start_date: null, end_date: null,
      capex_planned: 0, capex_actual: 0, opex_planned: 0, opex_actual: 400, total_planned: 0, total_actual: 400,
      has_budget_lines: false, has_cost_lines: true,
      by_year: [{ year: 2026, capex_budget: 0, opex_budget: 0, capex_actual: 0, opex_actual: 400 }],
      total_invoiced: 123,
      by_provider: [{ parent: { id: "pp", name: "Parent Rollup", status: "OK" } as never, provider: { id: "p1", name: "Acme Cloud", status: "OK" } as never, actual: 400, invoiced: 123 }],
    };
    renderTab(rollup);
    expect(screen.getAllByText("$123").length).toBeGreaterThan(0);
    const dump = JSON.stringify(chartOptions.titles);
    expect(dump).toContain("Acme Cloud");
    expect(dump).toContain("Parent Rollup");
  });

  it("charts get the budget line provider as parent", () => {
    query.data = {
      ...financials,
      budget_lines: [{ ...financials.budget_lines[0], provider: { id: "bp", name: "Parent Prov", status: "OK" } } as never],
      cost_items: [{ ...financials.cost_items[0], provider: { id: "cp", name: "Child Prov", status: "OK" } } as never],
      field_definitions: { budget: { provider_field_key: "prov" } } as never,
    };
    renderTab();
    const dump = JSON.stringify(chartOptions.titles);
    expect(dump).toContain("Parent Prov");
    expect(dump).toContain("Child Prov");
  });

  it("the derived tooltip counts the initiatives beneath", async () => {
    query.data = { ...financials, budget_lines: [], budget_totals: null, cost_items: [], actual_invoiced: "0" };
    const rollup: PpmRollupOut = {
      descendant_count: 3, start_date: null, end_date: null,
      capex_planned: 0, capex_actual: 0, opex_planned: 0, opex_actual: 400, total_planned: 0, total_actual: 400,
      has_budget_lines: false, has_cost_lines: true,
      by_year: [{ year: 2026, capex_budget: 0, opex_budget: 0, capex_actual: 0, opex_actual: 400 }],
      total_invoiced: 0, by_provider: [],
    };
    renderTab(rollup);
    await userEvent.setup().hover(document.querySelector("[data-derived='true']") as HTMLElement);
    expect(await screen.findByText(/actuals of the 3 initiatives beneath it/)).toBeInTheDocument();
  });
});


/**
 * PpmManageDialog, cost tab, with the real PpmCostTab: the strip and the
 * Provider charts render, and the tab waits for the rollup request to settle.
 */
import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Card } from "@/types";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
vi.mock("@/components/charts/EChart", () => ({
  EXPORT_DPR: 2,
  default: () => <div role="img" />,
}));

import { mockApi } from "@/test/apiMock";
import PpmManageDialog from "./PpmManageDialog";

const CARD = { id: "i1", type: "Initiative", name: "ERP" } as unknown as Card;

const FINANCIALS = {
  initiative_id: "i1",
  budget_lines: [],
  budget_subtotals: [],
  budget_totals: null,
  cost_items: [],
  invoice_access: true,
  invoices: [],
  actual_invoiced: "0",
  field_definitions: {},
};

beforeEach(() => {
  mockApi.reset();
  mockApi.on("get", "/ppm/initiatives/i1/financials", FINANCIALS);
  mockApi.on("get", "/ppm/initiatives/i1/completion", { completion: 0, wbs_count: 0 });
});

describe("PpmManageDialog cost tab", () => {
  it("the cost tab shows the strip and the charts", async () => {
    mockApi.on("get", "/ppm/initiatives/i1/rollup", { descendant_count: 0, start_date: null, end_date: null });
    render(<PpmManageDialog card={CARD} tab="cost" onClose={vi.fn()} onChanged={vi.fn()} />);
    expect(await screen.findByText("Total Cost")).toBeInTheDocument();
    expect(screen.getByText("Total Invoiced")).toBeInTheDocument();
    expect(screen.getByText("Earned value (estimate)")).toBeInTheDocument();
  });

  it("hands the tab the rollup: a derived cost side reads the invoices beneath", async () => {
    mockApi.on("get", "/ppm/initiatives/i1/rollup", {
      descendant_count: 2,
      start_date: null,
      end_date: null,
      capex_planned: 0, capex_actual: 0, opex_planned: 0, opex_actual: 400, total_planned: 0, total_actual: 400,
      has_budget_lines: false,
      has_cost_lines: true,
      by_year: [{ year: 2026, capex_budget: 0, opex_budget: 0, capex_actual: 0, opex_actual: 400 }],
      total_invoiced: 123,
      by_provider: [],
    });
    render(<PpmManageDialog card={CARD} tab="cost" onClose={vi.fn()} onChanged={vi.fn()} />);
    const label = await screen.findByText("Total Invoiced");
    expect(label.closest(".MuiPaper-root")).toHaveTextContent("123");
  });

  it("does not mount the tab while the rollup is pending", () => {
    mockApi.on("get", "/ppm/initiatives/i1/rollup", new Promise(() => {}));
    render(<PpmManageDialog card={CARD} tab="cost" onClose={vi.fn()} onChanged={vi.fn()} />);
    expect(screen.queryByText("Total Cost")).not.toBeInTheDocument();
    expect(mockApi.callsOf("get", "/ppm/initiatives/i1/financials")).toHaveLength(0);
  });

  it("mounts the tab after a failed rollup request", async () => {
    mockApi.fail("get", "/ppm/initiatives/i1/rollup", 500);
    render(<PpmManageDialog card={CARD} tab="cost" onClose={vi.fn()} onChanged={vi.fn()} />);
    expect(await screen.findByText("Total Cost")).toBeInTheDocument();
  });
});

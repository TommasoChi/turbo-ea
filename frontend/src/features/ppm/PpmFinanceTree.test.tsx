import {
  invalidateFiscalYearStart,
  resetFiscalYearStart,
} from "@/hooks/useFiscalYearStart";
import { describe, expect, it, vi } from "vitest";
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import PpmFinanceTree from "./PpmFinanceTree";

vi.mock("./PpmFinancialRowForm", () => ({
  default: ({
    kind,
    mode,
    parentId,
  }: {
    kind: string;
    mode: string;
    parentId?: string;
  }) => (
    <div data-testid="row-form">
      {kind}:{mode}:{parentId}
    </div>
  ),
}));

const data = {
  initiative_id: "initiative",
  budget_lines: [
    {
      id: "aaaaaaaa-1",
      fiscal_year: 2026,
      category: "opex",
      description: "Software",
      amount: "100.13",
      total_cost_items: "100.13",
      total_invoiced: "30.11",
      remaining_to_invoice: "70.02",
      provider: { name: "Contoso Development", id: "provider", status: "ACTIVE" },
      field_values: {},
      calculated_values: {},
      reference_display: {},
    },
  ],
  budget_subtotals: [
    {
      fiscal_year: 2026,
      category: "opex",
      amount: "100.13",
      total_cost_items: "100.13",
      total_invoiced: "30.11",
      remaining_to_invoice: "70.02",
    },
  ],
  budget_totals: {
    amount: "100.13",
    total_cost_items: "100.13",
    total_invoiced: "30.11",
    remaining_to_invoice: "70.02",
  },
  cost_items: [
    {
      id: "cost-1",
      budget_line_id: "aaaaaaaa-1",
      description: "Renewal",
      category: "opex",
      planned: "0",
      actual: "100.13",
      erp: "88.4",
      date: "2026-10-01",
      total_invoiced: "30.11",
      remaining_to_invoice: "70.02",
      provider: {
        name: "Contoso Development / Licensing",
        id: "child",
        status: "ACTIVE",
      },
      field_values: {},
      calculated_values: {},
      reference_display: {},
    },
    {
      id: "cost-legacy",
      budget_line_id: null,
      description: "Legacy",
      category: "opex",
      planned: "0",
      actual: "10",
      date: null,
      total_invoiced: "3",
      remaining_to_invoice: "7",
      field_values: {},
      calculated_values: {},
      reference_display: {},
    },
  ],
  invoice_access: true,
  invoices: [
    {
      id: "inv-1",
      initiative_id: "initiative",
      cost_item_id: "cost-1",
      invoice_date: "2026-11-01",
      invoice_id: "INV-001",
      amount: "30.11",
      field_values: {},
      calculated_values: {},
      reference_display: {},
    },
    {
      id: "inv-legacy",
      initiative_id: "initiative",
      cost_item_id: "cost-legacy",
      invoice_date: "2026-11-02",
      invoice_id: "INV-002",
      amount: "3",
      field_values: {},
      calculated_values: {},
      reference_display: {},
    },
  ],
  actual_invoiced: "33.11",
  field_definitions: {},
};

describe("PpmFinanceTree", () => {
  it("shows aligned budget totals and configured fields in separate nested tables", () => {
    const nested = {
      ...data,
      budget_lines: data.budget_lines.map((row) => ({
        ...row,
        remaining_budget: "-20.25",
      })),
      cost_items: data.cost_items.map((row) => ({
        ...row,
        field_values: { purchase: "PO-42" },
      })),
      field_definitions: {
        cost_item: {
          fields: [{ key: "purchase", label: "OdA", kind: "text" as const }],
          visible_columns: ["purchase"],
        },
      },
    };
    render(<PpmFinanceTree data={nested} rollup={null} onChanged={vi.fn()} />);
    expect(
      screen.getByRole("columnheader", { name: /remaining budget/i }),
    ).toBeInTheDocument();
    expect(screen.getByText(/-[^0-9]*20[.,]25/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
    const costs = screen.getByRole("table", { name: /cost items/i });
    expect(
      within(costs).getByRole("columnheader", { name: "OdA" }),
    ).toBeInTheDocument();
    expect(within(costs).getByText("PO-42")).toBeInTheDocument();
    fireEvent.click(
      within(costs).getByRole("button", { name: /expand renewal/i }),
    );
    const invoices = screen.getByRole("table", { name: /invoices/i });
    expect(
      within(invoices).getByRole("columnheader", { name: /invoice date/i }),
    ).toBeInTheDocument();
    expect(within(invoices).getByText("INV-001")).toBeInTheDocument();
  });

  it("shows exact totals when collapsed, then expands budget, cost and invoices", () => {
    render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
    expect(screen.getAllByText(/30[.,]11/).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/70[.,]02/).length).toBeGreaterThan(0);
    fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
    expect(screen.getByText("Contoso Development / Licensing")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /expand renewal/i }));
    expect(screen.getByText("INV-001")).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: /invoice date/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: /cost date/i }),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /expand costs without a budget/i }),
    );
    fireEvent.click(screen.getByRole("button", { name: /expand legacy/i }));
    expect(screen.getByText("INV-002")).toBeInTheDocument();
  });

  it("shows each cost line's ERP value next to Actual", () => {
    render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
    const costs = screen.getByRole("table", { name: /cost items/i });
    const headers = within(costs).getAllByRole("columnheader").map((h) => h.textContent);
    expect(headers.indexOf("ERP")).toBe(headers.indexOf("Actual") + 1);
    expect(within(costs).getByText(/88[.,]4/)).toBeInTheDocument();
  });

  it("passes the selected budget and cost as immutable create contexts", () => {
    render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
    fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
    fireEvent.click(
      screen.getByRole("button", { name: /add cost item to software/i }),
    );
    expect(screen.getByTestId("row-form")).toHaveTextContent(
      "cost:create:aaaaaaaa-1",
    );
  });

  it("omits invoice actions for a user without invoice access", () => {
    render(
      <PpmFinanceTree
        data={{ ...data, invoice_access: false, invoices: undefined }}
        rollup={null}
        onChanged={vi.fn()}
      />,
    );
    fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
    expect(
      screen.queryByRole("button", { name: /record invoice/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /expand renewal/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /delete cost item/i }),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /move cost item/i }),
    ).not.toBeInTheDocument();
  });

  it("expands all rows in read-only print view", () => {
    render(
      <PpmFinanceTree
        data={data}
        rollup={null}
        readOnly
        expandAll
        onChanged={vi.fn()}
      />,
    );
    expect(screen.getByText("INV-001")).toBeInTheDocument();
    expect(screen.getByText("INV-002")).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /add cost item/i }),
    ).not.toBeInTheDocument();
  });
});

describe("PpmFinanceTree totals and transitions", () => {
  it("keeps a budget expanded during a data refresh without showing stale financial values", () => {
    const view = render(
      <PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />,
    );
    fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
    expect(screen.getByText("Renewal")).toBeInTheDocument();
    view.rerender(
      <PpmFinanceTree data={undefined} rollup={null} onChanged={vi.fn()} />,
    );
    expect(screen.queryByText("Software")).not.toBeInTheDocument();
    view.rerender(
      <PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />,
    );
    expect(screen.getByText("Renewal")).toBeInTheDocument();
  });

  it("shows descendant actual as a separate fallback even when this budget has no linked cost", () => {
    const ownBudget = {
      ...data.budget_lines[0],
      total_cost_items: "0",
      total_invoiced: "0",
    };
    const rollup = {
      descendant_count: 1,
      capex_planned: 0,
      opex_planned: 0,
      total_planned: 0,
      capex_actual: 25,
      opex_actual: 0,
      total_actual: 25,
      start_date: null,
      end_date: null,
      has_budget_lines: true,
      has_cost_lines: false,
      by_year: [
        {
          year: 2026,
          capex_budget: 0,
          opex_budget: 0,
          capex_actual: 25,
          opex_actual: 0,
        },
      ],
    };
    render(
      <PpmFinanceTree
        data={{
          ...data,
          budget_lines: [ownBudget],
          cost_items: [],
          invoices: [],
        }}
        rollup={rollup}
        readOnly
        onChanged={vi.fn()}
      />,
    );
    const fallback = screen
      .getByText(/actual costs from initiatives beneath/i)
      .closest("tr");
    expect(fallback).not.toBeNull();
    expect(within(fallback!).getAllByText("—")).toHaveLength(4);
    expect(within(fallback!).getByText(/25/)).toBeInTheDocument();
    const budgetRow = screen.getByText("Software").closest("tr");
    expect(within(budgetRow!).getAllByText(/0/).length).toBeGreaterThan(0);
  });

  it("requires confirmation before deleting a budget", async () => {
    const { api } = await import("@/api/client");
    const del = vi.spyOn(api, "delete").mockResolvedValue(undefined);
    render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
    fireEvent.click(
      screen.getByRole("button", { name: /delete budget software/i }),
    );
    expect(del).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog")).toHaveTextContent("Delete this entry?");
  });
});

describe("budget hierarchy actions", () => {
  it("displays subtotals from the server per fiscal year and category", () => {
    const second = {
      fiscal_year: 2027,
      category: "capex",
      amount: "17.50",
      total_cost_items: "12.05",
      total_invoiced: "3.02",
      remaining_to_invoice: "9.03",
    };
    render(
      <PpmFinanceTree
        data={{ ...data, budget_subtotals: [...data.budget_subtotals, second] }}
        rollup={null}
        readOnly
        expandAll
        onChanged={vi.fn()}
      />,
    );
    const subtotal = screen.getByText(/2027/).closest("tr");
    expect(subtotal).not.toBeNull();
    expect(within(subtotal!).getByText(/17[.,]50/)).toBeInTheDocument();
    expect(within(subtotal!).getByText(/12[.,]05/)).toBeInTheDocument();
    expect(within(subtotal!).getByText(/9[.,]03/)).toBeInTheDocument();
  });

  it("keeps the dialog open and reports a failed delete, then refreshes after success", async () => {
    const { api } = await import("@/api/client");
    const del = vi
      .spyOn(api, "delete")
      .mockRejectedValueOnce(new Error("Deletion failed"))
      .mockResolvedValueOnce(undefined);
    const refresh = vi.fn();
    render(<PpmFinanceTree data={data} rollup={null} onChanged={refresh} />);
    fireEvent.click(
      screen.getByRole("button", { name: /delete budget software/i }),
    );
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: /^delete$/i,
      }),
    );
    expect(await screen.findByText("Deletion failed")).toBeInTheDocument();
    expect(refresh).not.toHaveBeenCalled();
    fireEvent.click(
      within(screen.getByRole("dialog")).getByRole("button", {
        name: /^delete$/i,
      }),
    );
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    expect(del).toHaveBeenCalledWith("/ppm/budgets/aaaaaaaa-1");
    await waitFor(() =>
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument(),
    );
  });

  it("shows a budget prompt and no cost creation when none exist", () => {
    render(
      <PpmFinanceTree
        data={{ ...data, budget_lines: [], cost_items: [], invoices: [] }}
        rollup={null}
        onChanged={vi.fn()}
      />,
    );
    expect(
      screen.getByText(/add a budget before creating/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: /add cost item to/i }),
    ).not.toBeInTheDocument();
  });

  it("disambiguates unnamed rows even when their short identifiers collide", () => {
    const first = {
      ...data.budget_lines[0],
      description: null,
      id: "aaaaaaaa-1111",
    };
    const second = { ...first, id: "aaaaaaaa-2222" };
    render(
      <PpmFinanceTree
        data={{ ...data, budget_lines: [first, second], cost_items: [] }}
        rollup={null}
        onChanged={vi.fn()}
      />,
    );
    expect(
      screen.getByRole("button", { name: /expand FY 2026.*aaaaaaaa-1111/i }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /expand FY 2026.*aaaaaaaa-2222/i }),
    ).toBeInTheDocument();
  });
});

it("keeps expansion controls for a read-only viewer without editing actions", () => {
  render(
    <PpmFinanceTree data={data} rollup={null} readOnly onChanged={vi.fn()} />,
  );
  expect(screen.queryByText("Renewal")).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
  expect(screen.getByText("Renewal")).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /edit cost/i }),
  ).not.toBeInTheDocument();
});

it("expands the legacy group, whose cost items offer edit and delete only", () => {
  render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
  expect(screen.queryByText("Legacy")).not.toBeInTheDocument();
  fireEvent.click(
    screen.getByRole("button", { name: /expand costs without a budget/i }),
  );
  const row = screen.getByText("Legacy").closest("tr")!;
  expect(
    within(row).getByRole("button", { name: /edit cost item legacy/i }),
  ).toBeInTheDocument();
  expect(
    within(row).getByRole("button", { name: /delete cost item legacy/i }),
  ).toBeInTheDocument();
  expect(
    within(row).queryByRole("button", { name: /assign|move/i }),
  ).not.toBeInTheDocument();
});

it("the budget table shows FY, Category and Provider columns", () => {
  render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
  const headers = screen
    .getAllByRole("columnheader")
    .map((header) => header.textContent);
  expect(headers.slice(0, 9)).toEqual([
    "Budget, costs and invoices",
    "Fiscal year",
    "Category",
    "Provider",
    "Planned Budget",
    "Cost Items",
    "Remaining Budget",
    "Total invoiced",
    "Remaining to invoice",
  ]);
  const budget = screen.getByText("Software").closest("tr");
  expect(within(budget!).getByText("FY 2026")).toBeInTheDocument();
  expect(within(budget!).getByText("OPEX")).toBeInTheDocument();
  expect(within(budget!).getByText("Contoso Development")).toBeInTheDocument();
});

it("the Provider cell is empty for a budget without a readable Provider", () => {
  render(
    <PpmFinanceTree
      data={{
        ...data,
        budget_lines: [{ ...data.budget_lines[0], provider: null }],
      }}
      rollup={null}
      onChanged={vi.fn()}
    />,
  );
  const cells = within(screen.getByText("Software").closest("tr")!).getAllByRole(
    "cell",
  );
  expect(cells[3]).toBeEmptyDOMElement();
});

it("the custom field block skips the Provider field named by provider_field_key", () => {
  const budget = {
    ...data.budget_lines[0],
    field_values: { origin: "p", note: "N-1" },
  };
  render(
    <PpmFinanceTree
      data={{
        ...data,
        budget_lines: [budget],
        field_definitions: {
          budget: {
            fields: [
              { key: "origin", label: "Origin", kind: "text" as const },
              { key: "note", label: "Note", kind: "text" as const },
            ],
            visible_columns: ["origin", "note"],
            provider_field_key: "origin",
          },
        },
      }}
      rollup={null}
      onChanged={vi.fn()}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
  const details = screen.getByRole("table", { name: /budget details/i });
  expect(
    within(details).getByRole("columnheader", { name: "Note" }),
  ).toBeInTheDocument();
  expect(
    within(details).queryByRole("columnheader", { name: "Origin" }),
  ).not.toBeInTheDocument();
});

it("no cost item or invoice has a move or assign action anywhere in the tree", () => {
  render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
  fireEvent.click(screen.getByRole("button", { name: /expand software/i }));
  fireEvent.click(screen.getByRole("button", { name: /expand renewal/i }));
  expect(screen.getByText("INV-001")).toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /move (cost item|invoice)/i }),
  ).not.toBeInTheDocument();
  expect(
    screen.queryByRole("button", { name: /assign renewal/i }),
  ).not.toBeInTheDocument();
  for (const text of ["Renewal", "INV-001"]) {
    expect(screen.getByText(text).closest("tr")).not.toHaveTextContent(
      "drive_file_move",
    );
  }
  fireEvent.click(
    screen.getByRole("button", { name: /expand costs without a budget/i }),
  );
  expect(screen.getByText("Legacy").closest("tr")).not.toHaveTextContent(
    "drive_file_move",
  );
  expect(document.body).not.toHaveTextContent("drive_file_move");
});

it.each([
  ["editable", false],
  ["read-only", true],
])("the spanning rows cover every column when %s", (_label, readOnly) => {
  render(
    <PpmFinanceTree
      data={data}
      rollup={null}
      readOnly={readOnly}
      onChanged={vi.fn()}
    />,
  );
  const region = screen.getByRole("region", { name: "Budget, costs and invoices" });
  const columns = region.querySelector("thead tr")!.children.length;
  expect(columns).toBe(readOnly ? 9 : 10);
  const spans = [...region.querySelectorAll<HTMLTableCellElement>("td")]
    .map((cell) => cell.colSpan)
    .filter((span) => span > 4);
  expect(spans).toHaveLength(3);
  expect(new Set(spans)).toEqual(new Set([columns]));
});

it("has no Initiative total invoiced line", () => {
  render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
  expect(screen.queryByText(/initiative total invoiced/i)).not.toBeInTheDocument();
});

it("the Planned Budget totals are unchanged by the new columns", () => {
  render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
  const cells = within(screen.getByText("Total").closest("tr")!).getAllByRole(
    "cell",
  );
  expect(cells[1]).toHaveTextContent(/100[.,]13/);
  expect(cells[2]).toHaveTextContent(/100[.,]13/);
  expect(cells[4]).toHaveTextContent(/30[.,]11/);
  expect(cells[5]).toHaveTextContent(/70[.,]02/);
});

it("scrolls horizontally on screen, with an auto-layout table", () => {
  render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
  const region = screen.getByRole("region", { name: "Budget, costs and invoices" });
  expect(getComputedStyle(region).overflowX).toBe("auto");
  expect(
    getComputedStyle(within(region).getAllByRole("table")[0]).tableLayout,
  ).not.toBe("fixed");
});

it("expandAll renders without a scroll container", () => {
  render(
    <PpmFinanceTree
      data={data}
      rollup={null}
      readOnly
      expandAll
      onChanged={vi.fn()}
    />,
  );
  const region = screen.getByRole("region", { name: "Budget, costs and invoices" });
  expect(getComputedStyle(region).overflowX).not.toBe("auto");
});

it("shows the Cost Item's own category when it differs from its budget", () => {
  const capexCost = { ...data.cost_items[0], category: "capex" };
  render(
    <PpmFinanceTree
      data={{ ...data, cost_items: [capexCost] }}
      rollup={null}
      readOnly
      expandAll
      onChanged={vi.fn()}
    />,
  );
  const row = screen.getByText("Renewal").closest("tr");
  expect(within(row!).getByText("CAPEX")).toBeInTheDocument();
  const budget = screen.getByText("Software").closest("tr");
  expect(within(budget!).getByText(/OPEX/)).toBeInTheDocument();
});

it("labels budgets and subtotals with the configured fiscal year span", () => {
  invalidateFiscalYearStart(10);
  try {
    render(<PpmFinanceTree data={data} rollup={null} onChanged={vi.fn()} />);
    expect(screen.getAllByText(/FY 2025–2026/)).toHaveLength(2);
  } finally {
    resetFiscalYearStart();
  }
});

it("does not build invoice rows before their cost is expanded", () => {
  const amountRead = vi.fn(() => "30.11");
  const invoice = { ...data.invoices[0], get amount() { return amountRead(); } };
  render(<PpmFinanceTree data={{ ...data, invoices: [invoice] }} rollup={null} onChanged={vi.fn()} />);
  expect(amountRead).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /expand Software/i }));
  expect(amountRead).not.toHaveBeenCalled();
  fireEvent.click(screen.getByRole("button", { name: /expand Renewal/i }));
  expect(amountRead).toHaveBeenCalled();
});

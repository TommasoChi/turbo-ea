/**
 * PpmCostSummary: the totals strip of the Budget & Costs tab (and of the
 * printable report), with invoicing and the earned-value estimate.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import type { ReactElement } from "react";

vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("./usePpmFinancials", () => ({
  usePpmFinancialAmount: () => (value: string | number | null | undefined) =>
    value == null ? "—" : `$${String(value)}`,
}));

import { hookState } from "@/test/hooks";
import PpmCostSummary, { CapexOpexTable } from "./PpmCostSummary";
import { costSummary } from "./costSummary";
import type { FinancialTotals } from "./derivedFinancials";

function totals(over: {
  budget?: Partial<FinancialTotals["budget"]>;
  actual?: Partial<FinancialTotals["actual"]>;
} = {}): FinancialTotals {
  return {
    budget: { capex: 800_000, opex: 400_000, total: 1_200_000, derived: false, ...over.budget },
    actual: { capex: 600_000, opex: 380_000, total: 980_000, derived: false, ...over.actual },
  };
}

const theme = createTheme();

function renderStrip(ui: ReactElement) {
  return render(<ThemeProvider theme={theme}>{ui}</ThemeProvider>);
}

function tile(label: string): HTMLElement {
  const caption = screen.getByText(label, { selector: "span" });
  return caption.closest(".MuiPaper-root") as HTMLElement;
}

beforeEach(() => {
  hookState.reset();
});

describe("PpmCostSummary", () => {
  it("shows the five totals with percentages", () => {
    renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={490_000}
        completion={{ completion: 62, wbs_count: 4 }}
        descendantCount={0}
      />,
    );
    expect(within(tile("Total Budget")).getByText(/^1[.,]2 MUSD$/)).toBeInTheDocument();
    expect(within(tile("Total Cost")).getByText("980 kUSD")).toBeInTheDocument();
    const variance = tile("Variance");
    expect(within(variance).getByText("-220 kUSD")).toBeInTheDocument();
    expect(within(variance).getByText(/18\.3\s?%.*budget/)).toBeInTheDocument();
    expect(within(variance).getByText("cost − budget")).toBeInTheDocument();
    const invoiced = tile("Total Invoiced");
    expect(within(invoiced).getByText("490 kUSD")).toBeInTheDocument();
    expect(within(invoiced).getByText(/50\s?%.*Total Cost/)).toBeInTheDocument();
    const remaining = tile("Remaining to Invoice");
    expect(within(remaining).getByText("490 kUSD")).toBeInTheDocument();
    expect(within(remaining).getByText(/50\s?%.*Total Cost/)).toBeInTheDocument();
  });

  it("variance is amber above budget, green below and uncoloured at zero", () => {
    const { rerender } = renderStrip(
      <PpmCostSummary
        totals={totals({ actual: { total: 1_300_000 } })}
        invoiced={0}
        completion={null}
        descendantCount={0}
      />,
    );
    const border = (el: HTMLElement) => getComputedStyle(el).borderLeftColor;
    expect(border(tile("Variance"))).toBe("rgb(237, 108, 2)");
    rerender(
      <ThemeProvider theme={theme}>
        <PpmCostSummary totals={totals()} invoiced={0} completion={null} descendantCount={0} />
      </ThemeProvider>,
    );
    expect(border(tile("Variance"))).toBe("rgb(46, 125, 50)");
    rerender(
      <ThemeProvider theme={theme}>
        <PpmCostSummary
          totals={totals({ actual: { total: 1_200_000 } })}
          invoiced={0}
          completion={null}
          descendantCount={0}
        />
      </ThemeProvider>,
    );
    expect(tile("Variance")).not.toHaveStyle({ borderLeft: "4px solid" });
    expect(screen.getByText("Total Cost")).toBeInTheDocument();
  });

  it("clicking Total Budget opens the Capex / Opex table, also from the keyboard", async () => {
    const user = userEvent.setup();
    renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={0}
        completion={null}
        descendantCount={0}
      />,
    );
    const button = screen.getByRole("button", { name: /Total Budget/ });
    expect(button).toHaveAttribute("aria-haspopup", "dialog");
    await user.click(button);
    expect(await screen.findByRole("table")).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await vi.waitFor(() => expect(screen.queryByRole("table")).not.toBeInTheDocument());
    button.focus();
    await user.keyboard("{Enter}");
    expect(await screen.findByRole("table")).toBeInTheDocument();
  });

  it("earned value tiles from completion, budget and cost", () => {
    renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={0}
        completion={{ completion: 62, wbs_count: 4 }}
        descendantCount={0}
      />,
    );
    expect(screen.getByText("Earned value (estimate)")).toBeInTheDocument();
    expect(within(tile("Cost performance (CPI)")).getByText("0.76")).toBeInTheDocument();
    expect(within(tile("Estimate at completion (EAC)")).getByText(/^1[.,]6 MUSD$/)).toBeInTheDocument();
    const vac = tile("Variance at completion");
    expect(within(vac).getByText(/^380[.,]6 kUSD$/)).toBeInTheDocument();
    expect(getComputedStyle(vac).borderLeftColor).toBe("rgb(237, 108, 2)");
  });

  it("is n/a without work packages, while completion is loading and with a null invoiced", () => {
    const { rerender } = renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={null}
        completion={{ completion: 0, wbs_count: 0 }}
        descendantCount={0}
      />,
    );
    expect(within(tile("Cost performance (CPI)")).getByText("n/a")).toBeInTheDocument();
    expect(within(tile("Estimate at completion (EAC)")).getByText("n/a")).toBeInTheDocument();
    expect(within(tile("Variance at completion")).getByText("n/a")).toBeInTheDocument();
    expect(within(tile("Total Invoiced")).getByText("—")).toBeInTheDocument();
    expect(within(tile("Remaining to Invoice")).getByText("—")).toBeInTheDocument();
    rerender(
      <ThemeProvider theme={theme}>
        <PpmCostSummary
          totals={totals()}
          invoiced={0}
          completion={undefined}
          descendantCount={0}
        />
      </ThemeProvider>,
    );
    expect(within(tile("Cost performance (CPI)")).getByText("n/a")).toBeInTheDocument();
  });

  it("the (i) explains the formula with the live example", async () => {
    const user = userEvent.setup();
    renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={0}
        completion={{ completion: 62, wbs_count: 4 }}
        descendantCount={0}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Cost performance (CPI)" }));
    const popover = await screen.findByRole("dialog");
    expect(popover).toHaveTextContent(/62\s?%/);
    expect(popover).toHaveTextContent("$744000");
    expect(popover).toHaveTextContent("0.76");
    expect(popover).toHaveTextContent(/fiscal year/i);
  });

  it("the (i) of EAC and variance at completion are separate buttons with their own text", async () => {
    const user = userEvent.setup();
    renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={0}
        completion={{ completion: 62, wbs_count: 4 }}
        descendantCount={0}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Variance at completion" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent(/EAC/);
  });

  it("print renders the Capex / Opex table, the rows as export units and no buttons", () => {
    const { container } = renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={100}
        completion={{ completion: 62, wbs_count: 4 }}
        descendantCount={0}
        print
      />,
    );
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByRole("table")).toBeInTheDocument();
    const rows = container.querySelectorAll(".ppm-report-tiles[data-export-row]");
    expect(rows).toHaveLength(2);
    for (const row of rows) {
      expect(row.children.length).toBeGreaterThan(0);
      for (const child of row.children) expect(child.classList.contains("MuiPaper-root")).toBe(true);
    }
    expect(container.querySelector("[data-export-row]:not(.ppm-report-tiles)")).toContainElement(
      screen.getByRole("table"),
    );
  });

  it("derived tooltips on a derived side", async () => {
    const user = userEvent.setup();
    renderStrip(
      <PpmCostSummary
        totals={totals({ budget: { derived: true }, actual: { derived: true } })}
        invoiced={0}
        completion={null}
        descendantCount={3}
      />,
    );
    const derived = document.querySelectorAll("[data-derived='true']");
    expect(derived).toHaveLength(2);
    await user.hover(derived[1] as HTMLElement);
    expect(await screen.findByText(/actuals of the 3 initiatives beneath it/)).toBeInTheDocument();
  });
});

describe("CapexOpexTable", () => {
  it("lists budget, cost and variance for Capex, Opex and the total", () => {
    renderStrip(<CapexOpexTable summary={costSummary(totals(), 0)} />);
    const table = screen.getByRole("table");
    const rows = within(table).getAllByRole("row");
    expect(rows).toHaveLength(4);
    expect(rows[1]).toHaveTextContent("$800000");
    expect(rows[1]).toHaveTextContent("$600000");
    expect(rows[1]).toHaveTextContent("$-200000");
  });
});

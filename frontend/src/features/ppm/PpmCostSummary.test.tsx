/**
 * PpmCostSummary: the totals strip of the Budget & Costs tab (and of the
 * printable report), with invoicing and the earned-value estimate.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import type { ReactElement } from "react";

vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("./usePpmFinancials", () => ({
  usePpmFinancialAmount: () => (value: string | number | null | undefined) =>
    value == null ? "—" : `$${String(value)}`,
}));

import i18n from "@/i18n";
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
    expect(popover).toHaveTextContent("$744,000");
    expect(popover).toHaveTextContent("CPI 0.8,");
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

  it("formats the CPI in the language of the page, in the tile and in the example", async () => {
    const user = userEvent.setup();
    try {
      await act(() => i18n.changeLanguage("de"));
      renderStrip(
        <PpmCostSummary
          totals={totals()}
          invoiced={0}
          completion={{ completion: 62, wbs_count: 4 }}
          descendantCount={0}
        />,
      );
      expect(screen.getByText("0,76")).toBeInTheDocument();
      expect(screen.queryByText("0.76")).not.toBeInTheDocument();
      await user.click(screen.getAllByRole("button", { name: /CPI/ })[0]);
      expect(await screen.findByRole("dialog")).toHaveTextContent("CPI 0,8,");
    } finally {
      await act(() => i18n.changeLanguage("en"));
    }
  });

  it("the (i) of variance at completion ends its example with VAC = EAC - Budget", async () => {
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
    const dialog = await screen.findByRole("dialog");
    // EAC 1,580,645 against a budget of 1,200,000: the example gives the VAC itself.
    expect(dialog).toHaveTextContent(/VAC = EAC . Total Budget = \$380,645\.2/);
    await user.keyboard("{Escape}");
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Estimate at completion (EAC)" }));
    expect(await screen.findByRole("dialog")).not.toHaveTextContent(/VAC =/);
  });

  it("each popover is named for what it explains and its opener says whether it is expanded", async () => {
    const user = userEvent.setup();
    renderStrip(
      <PpmCostSummary
        totals={totals()}
        invoiced={0}
        completion={{ completion: 62, wbs_count: 4 }}
        descendantCount={0}
      />,
    );
    const opener = screen.getByRole("button", { name: "Estimate at completion (EAC)" });
    expect(opener).toHaveAttribute("aria-expanded", "false");
    await user.click(opener);
    expect(await screen.findByRole("dialog", { name: /EAC/ })).toBeInTheDocument();
    expect(opener).toHaveAttribute("aria-expanded", "true");
    await user.keyboard("{Escape}");
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: /Total Budget/ }));
    expect(await screen.findByRole("dialog", { name: "CapEx / OpEx" })).toBeInTheDocument();
  });

  it("print marks the earned value heading so a slide never ends on it", () => {
    const { rerender } = renderStrip(
      <PpmCostSummary totals={totals()} invoiced={0} completion={null} descendantCount={0} print />,
    );
    expect(screen.getByText("Earned value (estimate)")).toHaveAttribute("data-export-heading");
    rerender(
      <ThemeProvider theme={theme}>
        <PpmCostSummary totals={totals()} invoiced={0} completion={null} descendantCount={0} />
      </ThemeProvider>,
    );
    expect(screen.getByText("Earned value (estimate)")).not.toHaveAttribute("data-export-heading");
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

describe("PpmCostSummary details", () => {
  const strip = (over: Partial<React.ComponentProps<typeof PpmCostSummary>> = {}) => (
    <PpmCostSummary
      totals={totals()}
      invoiced={0}
      completion={{ completion: 62, wbs_count: 4 }}
      descendantCount={0}
      {...over}
    />
  );

  it("colours the variance figure itself by its verdict", () => {
    const { rerender } = renderStrip(strip({ totals: totals({ actual: { total: 1_300_000 } }) }));
    const figure = () => within(tile("Variance")).getByText("100 kUSD");
    expect(getComputedStyle(figure()).color).toBe("rgb(237, 108, 2)");
    rerender(<ThemeProvider theme={theme}>{strip()}</ThemeProvider>);
    expect(getComputedStyle(within(tile("Variance")).getByText("-220 kUSD")).color).toBe(
      "rgb(46, 125, 50)",
    );
  });

  it("each earned value tile carries its own icon", () => {
    renderStrip(strip());
    expect(within(tile("Cost performance (CPI)")).getByText("speed")).toBeInTheDocument();
    expect(within(tile("Estimate at completion (EAC)")).getByText("trending_up")).toBeInTheDocument();
    expect(within(tile("Variance at completion")).getByText("difference")).toBeInTheDocument();
  });

  it("the Total Budget button says whether its table is open", async () => {
    const user = userEvent.setup();
    renderStrip(strip());
    const button = screen.getByRole("button", { name: /Total Budget/ });
    expect(button).toHaveAttribute("aria-expanded", "false");
    await user.click(button);
    expect(button).toHaveAttribute("aria-expanded", "true");
    expect(await screen.findByRole("table")).toBeInTheDocument();
    expect(screen.getByRole("dialog")).not.toHaveTextContent(/fiscal year/i);
  });

  it("every figure of the (i) example is rounded to one decimal", async () => {
    const user = userEvent.setup();
    renderStrip(
      <PpmCostSummary
        totals={totals({ budget: { total: 1_000_000 } })}
        invoiced={0}
        completion={{ completion: 33.3, wbs_count: 4 }}
        descendantCount={0}
      />,
    );
    await user.click(screen.getByRole("button", { name: "Estimate at completion (EAC)" }));
    const text = (await screen.findByRole("dialog")).textContent ?? "";
    expect(text).toContain("earned value $333,000 ");
    expect(text).toContain("CPI 0.3,");
    expect(text).toMatch(/EAC \$2,942,942.\d\./);
    expect(text).not.toMatch(/\d\.\d{2,}/);
  });

  it("an earned value popover holds its explanation and no table", async () => {
    const user = userEvent.setup();
    renderStrip(strip());
    await user.click(screen.getByRole("button", { name: "Estimate at completion (EAC)" }));
    const dialog = await screen.findByRole("dialog");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(dialog).toHaveTextContent("EAC = Total Budget ÷ CPI.");
    expect(dialog).toHaveTextContent(/Example with these figures: earned value \$744,000/);
    expect(dialog).toHaveTextContent("EAC $1,580,645.2.");
  });

  it("without work packages the popover says what is needed instead of an example", async () => {
    const user = userEvent.setup();
    renderStrip(strip({ completion: null }));
    await user.click(screen.getByRole("button", { name: "Cost performance (CPI)" }));
    const dialog = await screen.findByRole("dialog");
    expect(dialog).toHaveTextContent("Needs work packages, a budget and a cost above zero.");
    expect(dialog).not.toHaveTextContent("Example with these figures");
    await user.keyboard("{Escape}");
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Variance at completion" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent(
      "Needs work packages, a budget and a cost above zero.",
    );
  });

  it("with work packages all open, the examples say n/a for the EAC and the VAC it cannot give", async () => {
    const user = userEvent.setup();
    renderStrip(strip({ completion: { completion: 0, wbs_count: 2 } }));
    await user.click(screen.getByRole("button", { name: "Cost performance (CPI)" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent("CPI 0, EAC n/a.");
    await user.keyboard("{Escape}");
    await vi.waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
    await user.click(screen.getByRole("button", { name: "Variance at completion" }));
    expect(await screen.findByRole("dialog")).toHaveTextContent("EAC n/a, so VAC = EAC − Total Budget = n/a.");
  });

  it("an invoicing tile shows no share when the invoices are unknown or there is no cost", () => {
    const { rerender } = renderStrip(strip({ invoiced: null }));
    expect(within(tile("Total Invoiced")).queryByText(/of Total Cost/)).not.toBeInTheDocument();
    expect(within(tile("Remaining to Invoice")).queryByText(/of Total Cost/)).not.toBeInTheDocument();
    rerender(
      <ThemeProvider theme={theme}>
        {strip({
          invoiced: 5,
          totals: totals({ actual: { capex: 0, opex: 0, total: 0 } }),
        })}
      </ThemeProvider>,
    );
    expect(within(tile("Total Invoiced")).queryByText(/of Total Cost/)).not.toBeInTheDocument();
    expect(within(tile("Remaining to Invoice")).queryByText(/of Total Cost/)).not.toBeInTheDocument();
  });

  it("the variance tile shows no share of a budget of 0", () => {
    renderStrip(strip({ totals: totals({ budget: { capex: 0, opex: 0, total: 0 } }) }));
    expect(within(tile("Variance")).queryByText(/of budget/)).not.toBeInTheDocument();
  });

  it("print marks both tile rows as export units", () => {
    const { container } = renderStrip(strip({ print: true }));
    const rows = container.querySelectorAll(".ppm-report-tiles");
    expect(rows).toHaveLength(2);
    for (const row of rows) expect(row.getAttribute("data-export-row")).toBe("true");
  });
});

describe("CapexOpexTable labels", () => {
  it("names its columns and its rows", () => {
    renderStrip(<CapexOpexTable summary={costSummary(totals(), 0)} />);
    const table = screen.getByRole("table");
    expect(within(table).getAllByRole("columnheader").map((c) => c.textContent)).toEqual([
      "Category",
      "Total Budget",
      "Total Cost",
      "Variance",
    ]);
    const rows = within(table).getAllByRole("row").slice(1);
    expect(rows.map((r) => r.querySelector("td")?.textContent)).toEqual(["CapEx", "OpEx", "Total"]);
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

describe("CapexOpexTable variance", () => {
  const cell = (row: HTMLElement) => row.querySelectorAll("td")[3] as HTMLElement;

  it("shows the percentage of the budget and colours it: amber above budget, green below", () => {
    renderStrip(
      <CapexOpexTable
        summary={costSummary(
          totals({ actual: { capex: 900_000, opex: 380_000, total: 1_280_000 } }),
          0,
        )}
      />,
    );
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(cell(rows[1])).toHaveTextContent(/\$100000.*12\.5\s?%/);
    expect(cell(rows[1])).toHaveStyle({ color: "rgb(237, 108, 2)" });
    expect(cell(rows[2])).toHaveTextContent(/\$-20000.*-5\s?%/);
    expect(cell(rows[2])).toHaveStyle({ color: "rgb(46, 125, 50)" });
    expect(cell(rows[3])).toHaveTextContent(/\$80000.*6\.7\s?%/);
    expect(cell(rows[3])).toHaveStyle({ color: "rgb(237, 108, 2)" });
  });

  it("a budget of 0 has no percentage and a variance of 0 keeps the default colour", () => {
    renderStrip(
      <CapexOpexTable
        summary={costSummary(
          totals({
            budget: { capex: 0, opex: 380_000, total: 380_000 },
            actual: { capex: 600_000, opex: 380_000, total: 980_000 },
          }),
          0,
        )}
      />,
    );
    const rows = within(screen.getByRole("table")).getAllByRole("row");
    expect(cell(rows[1])).not.toHaveTextContent("%");
    expect(cell(rows[2])).toHaveTextContent(/^\$0\s?0\s?%$|^\$0$/);
    expect(cell(rows[2])).not.toHaveStyle({ color: "rgb(237, 108, 2)" });
    expect(cell(rows[2])).not.toHaveStyle({ color: "rgb(46, 125, 50)" });
  });
});

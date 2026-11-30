import { describe, expect, it, vi } from "vitest";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { BuildCostInitiative, BuildCostTotals } from "@/types";

vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));

import BuildCostTiles from "./BuildCostTiles";

const TOTALS: BuildCostTotals = {
  initiatives: 3,
  budget: 1000,
  cost: 250,
  erp: 100,
  budgetUsed: 0.25,
  remainingBudget: 750,
  overBudget: 1,
};

const LABELS = [
  "Initiatives",
  "Budget allocated",
  "Total cost allocated",
  "Total ERP",
  "Budget used",
  "Remaining budget",
  "Initiatives over budget",
];

describe("BuildCostTiles", () => {
  it("shows the seven tiles with their meaning lines", () => {
    render(<BuildCostTiles totals={TOTALS} initiatives={[]} />);
    const shown = screen.getAllByText(new RegExp(`^(${LABELS.join("|")})$`));
    expect(shown.map((n) => n.textContent)).toEqual(LABELS);
    expect(screen.getByText("cost ÷ budget")).toBeInTheDocument();
    expect(screen.getByText("cost > budget")).toBeInTheDocument();
    expect(screen.getByText("$1000")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("every tile says what it counts and lays out as a wrapping row", () => {
    const { container } = render(<BuildCostTiles totals={TOTALS} initiatives={[]} />);
    for (const meaning of [
      "In the report",
      "Budget lines of the year",
      "Actual cost of the cost lines",
      "ERP value of the cost lines",
      "budget − cost",
    ]) {
      expect(screen.getByText(meaning)).toBeInTheDocument();
    }
    const style = getComputedStyle(container.firstElementChild as Element);
    expect([style.display, style.flexWrap, style.gap]).toEqual(["flex", "wrap", "16px"]);
  });

  it("has no invoice tile", () => {
    render(<BuildCostTiles totals={TOTALS} initiatives={[]} />);
    expect(screen.queryByText(/invoice/i)).not.toBeInTheDocument();
  });

  it("budget used reads n/a without budget", () => {
    render(<BuildCostTiles totals={{ ...TOTALS, budget: 0, budgetUsed: null }} initiatives={[]} />);
    const used = screen.getByText("Budget used").closest(".MuiPaper-root") as HTMLElement;
    expect(within(used).getByText("n/a")).toBeInTheDocument();
    expect(screen.queryByText("NaN%")).not.toBeInTheDocument();
  });

  it("tiles show net amounts with a credit note", () => {
    render(
      <BuildCostTiles
        totals={{ ...TOTALS, cost: 70, erp: -20, remainingBudget: 930 }}
        initiatives={[]}
      />,
    );
    expect(screen.getByText("$70")).toBeInTheDocument();
    expect(screen.getByText("$-20")).toBeInTheDocument();
    expect(screen.getByText("$930")).toBeInTheDocument();
  });

  describe("earned value row", () => {
    const init = (
      id: string,
      completion: number | null,
      lifetime_budget: number,
      lifetime_cost: number,
    ): BuildCostInitiative => ({
      id,
      name: id,
      lifetime_budget,
      lifetime_cost,
      undated_cost: 0,
      undated_erp: 0,
      completion,
    });
    const renderEv = (initiatives: BuildCostInitiative[]) =>
      render(<BuildCostTiles totals={TOTALS} initiatives={initiatives} />);
    const tile = (label: string) => screen.getByText(label).closest(".MuiPaper-root") as HTMLElement;

    it("shows CPI, EAC and Variance from the lifetime map", () => {
      // EV 50 + 200 = 250; cost 160; budget 300 -> CPI 1.5625, EAC 192, VAC -108
      renderEv([init("a", 50, 100, 60), init("b", 100, 200, 100)]);
      expect(within(tile("CPI (estimate)")).getByText("1.56")).toBeInTheDocument();
      expect(within(tile("EAC (estimate)")).getByText("$192")).toBeInTheDocument();
      expect(within(tile("Variance at completion (estimate)")).getByText("$-108")).toBeInTheDocument();
    });

    it("an initiative with 0 % completion is included with EV 0", () => {
      // EV 0 + 100 = 100; cost 100 + 100 -> CPI 0.5, EAC 400, VAC 200
      renderEv([init("a", 0, 100, 100), init("b", 100, 100, 100)]);
      expect(within(tile("CPI (estimate)")).getByText("0.50")).toBeInTheDocument();
      expect(within(tile("EAC (estimate)")).getByText("$400")).toBeInTheDocument();
      expect(within(tile("Variance at completion (estimate)")).getByText("$200")).toBeInTheDocument();
    });

    it("every included initiative at 0 % gives CPI 0 and EAC and Variance n/a", () => {
      renderEv([init("a", 0, 100, 100)]);
      expect(within(tile("CPI (estimate)")).getByText("0.00")).toBeInTheDocument();
      expect(within(tile("EAC (estimate)")).getByText("n/a")).toBeInTheDocument();
      expect(within(tile("Variance at completion (estimate)")).getByText("n/a")).toBeInTheDocument();
    });

    it("n/a with nothing included", () => {
      renderEv([init("a", null, 100, 100)]);
      for (const l of ["CPI (estimate)", "EAC (estimate)", "Variance at completion (estimate)"]) {
        expect(within(tile(l)).getByText("n/a")).toBeInTheDocument();
      }
    });

    it("initiatives without Completion, cost or budget are excluded and counted in the (i)", async () => {
      renderEv([
        init("ok", 50, 100, 100),
        init("no-completion", null, 100, 100),
        init("no-cost", 50, 100, 0),
        init("no-budget", 50, 0, 100),
        init("credit-only", 50, 0, -50),
      ]);
      expect(within(tile("CPI (estimate)")).getByText("0.50")).toBeInTheDocument();
      await userEvent.setup().click(within(tile("CPI (estimate)")).getByRole("button"));
      const dialog = await screen.findByRole("dialog", { name: "CPI (estimate)" });
      expect(within(dialog).getByText(/4 initiatives left out/)).toBeInTheDocument();
      expect(within(dialog).getByText(/Budget 100 000, Cost 60 000, Completion 50 %/)).toBeInTheDocument();
      expect(within(dialog).getByText(/own lines only/)).toBeInTheDocument();
    });

    it("an initiative with zero lifetime amounts is neither included nor counted as excluded", async () => {
      renderEv([init("ok", 50, 100, 100), init("narrowed-away", 80, 0, 0)]);
      await userEvent.setup().click(within(tile("CPI (estimate)")).getByRole("button"));
      const dialog = await screen.findByRole("dialog", { name: "CPI (estimate)" });
      expect(within(dialog).queryByText(/left out/)).not.toBeInTheDocument();
    });

    it.each([
      ["CPI (estimate)", /CPI = earned value ÷ cost/],
      ["EAC (estimate)", /EAC = budget ÷ CPI/],
      ["Variance at completion (estimate)", /EAC − budget\. Positive means over budget \(the reverse/],
    ])("the (i) of %s explains its own formula and is the only opener expanded", async (label, formula) => {
      const user = userEvent.setup();
      renderEv([init("a", 50, 100, 60)]);
      const opener = within(tile(label)).getByRole("button");
      const expandedOpeners = () =>
        screen.getAllByRole("button", { hidden: true }).filter((b) => b.getAttribute("aria-expanded") === "true");
      expect(expandedOpeners()).toHaveLength(0);
      await user.click(opener);
      const dialog = await screen.findByRole("dialog", { name: label });
      expect(within(dialog).getByText(formula)).toBeInTheDocument();
      expect(expandedOpeners()).toEqual([opener]);
      await user.keyboard("{Escape}");
      await waitFor(() => expect(screen.queryByRole("dialog")).not.toBeInTheDocument());
      expect(opener).toHaveAttribute("aria-expanded", "false");
    });

    it("colours CPI and Variance by verdict and leaves EAC plain", () => {
      const amber = "rgb(237, 108, 2)";
      const green = "rgb(46, 125, 50)";
      const { unmount } = renderEv([init("a", 50, 100, 100)]);
      expect(getComputedStyle(tile("CPI (estimate)")).borderLeftColor).toBe(amber);
      expect(getComputedStyle(tile("Variance at completion (estimate)")).borderLeftColor).toBe(amber);
      const eacBorder = getComputedStyle(tile("EAC (estimate)")).borderLeftColor;
      expect([amber, green]).not.toContain(eacBorder);
      unmount();
      renderEv([init("a", 100, 100, 50)]);
      expect(getComputedStyle(tile("CPI (estimate)")).borderLeftColor).toBe(green);
      expect(getComputedStyle(tile("Variance at completion (estimate)")).borderLeftColor).toBe(green);
      expect(getComputedStyle(tile("EAC (estimate)")).borderLeftColor).toBe(eacBorder);
    });

    it("keeps the (i) buttons out of a captured picture and hides them in print", () => {
      renderEv([init("a", 50, 100, 60)]);
      const css = Array.from(document.styleSheets)
        .flatMap((sheet) => Array.from(sheet.cssRules))
        .map((r) => r.cssText)
        .join("\n");
      for (const label of ["CPI (estimate)", "EAC (estimate)", "Variance at completion (estimate)"]) {
        const button = within(tile(label)).getByRole("button");
        expect(button).toHaveAttribute("data-capture-ignore");
        const cls = Array.from(button.classList).find((c) => c.startsWith("css-"));
        expect(css).toMatch(new RegExp(String.raw`@media print \{[^}]*\.${cls}[^}]*display: none`));
      }
    });

    it("recomputes the row when the initiatives change", () => {
      const { rerender } = renderEv([init("a", 50, 100, 100)]);
      expect(within(tile("CPI (estimate)")).getByText("0.50")).toBeInTheDocument();
      rerender(<BuildCostTiles totals={TOTALS} initiatives={[init("a", 100, 100, 100)]} />);
      expect(within(tile("CPI (estimate)")).getByText("1.00")).toBeInTheDocument();
    });

    it("names each (i) button after its tile and marks it for capture", () => {
      renderEv([init("a", 50, 100, 60)]);
      for (const label of ["CPI (estimate)", "EAC (estimate)", "Variance at completion (estimate)"]) {
        const button = within(tile(label)).getByRole("button", { name: label });
        expect(button).toHaveAttribute("aria-haspopup", "dialog");
        expect(button).toHaveAttribute("data-capture-ignore", "");
        expect(getComputedStyle(button).verticalAlign).toBe("baseline");
      }
    });

    it("draws each earned value tile with its icon and tinted figure", () => {
      renderEv([init("a", 50, 100, 100)]);
      expect(within(tile("CPI (estimate)")).getByText("speed")).toBeInTheDocument();
      expect(within(tile("EAC (estimate)")).getByText("trending_up")).toBeInTheDocument();
      expect(within(tile("Variance at completion (estimate)")).getByText("difference")).toBeInTheDocument();
      const figure = within(tile("CPI (estimate)")).getByText("0.50");
      expect(getComputedStyle(figure).color).toBe("rgb(237, 108, 2)");
    });

    it("lays the earned value row out as a full-width wrapping row", () => {
      renderEv([init("a", 50, 100, 60)]);
      const row = tile("CPI (estimate)").parentElement as HTMLElement;
      const style = getComputedStyle(row);
      expect([style.display, style.flexBasis, style.flexWrap, style.gap]).toEqual([
        "flex",
        "100%",
        "wrap",
        "16px",
      ]);
      const note = screen.getByText(/does not follow the fiscal year/);
      expect(note).toHaveClass("MuiTypography-caption");
      expect(getComputedStyle(note).flexBasis).toBe("100%");
      expect(getComputedStyle(note).color).toBe("rgba(0, 0, 0, 0.6)");
    });

    it("the (i) popover is padded, capped in width and spaces its paragraphs", async () => {
      renderEv([init("a", 50, 100, 60), init("b", null, 100, 100)]);
      await userEvent.setup().click(within(tile("EAC (estimate)")).getByRole("button"));
      const dialog = await screen.findByRole("dialog", { name: "EAC (estimate)" });
      expect(getComputedStyle(dialog).padding).toBe("16px");
      expect(getComputedStyle(dialog).maxWidth).toBe("420px");
      for (const text of [/EAC = budget/, /^Example:/, /1 initiative left out/]) {
        expect(getComputedStyle(within(dialog).getByText(text)).marginBottom).toBe("8px");
      }
    });

    it("says under the row that earned value does not follow the fiscal year", () => {
      renderEv([init("a", 50, 100, 60)]);
      expect(
        screen.getByText("Earned value uses lifetime totals; it does not follow the fiscal year"),
      ).toBeInTheDocument();
    });
  });
});

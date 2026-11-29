import { describe, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import type { BuildCostTotals } from "@/types";

vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));

import BuildCostTiles from "./BuildCostTiles";

const TOTALS: BuildCostTotals = {
  initiatives: 3,
  budget: 1000,
  cost: 250,
  invoiced: 100,
  budgetUsed: 0.25,
  remainingBudget: 750,
  remainingToInvoice: 150,
  overInvoiced: 0,
  overBudget: 1,
};

const LABELS = [
  "Initiatives",
  "Budget allocated",
  "Total cost allocated",
  "Total invoiced",
  "Budget used",
  "Remaining budget",
  "Remaining to invoice",
  "Initiatives over budget",
];

describe("BuildCostTiles", () => {
  it("shows the eight tiles with their meaning lines", () => {
    render(<BuildCostTiles totals={TOTALS} />);
    const shown = screen.getAllByText(new RegExp(`^(${LABELS.join("|")})$`));
    expect(shown.map((n) => n.textContent)).toEqual(LABELS);
    expect(screen.getByText("cost ÷ budget")).toBeInTheDocument();
    expect(screen.getByText("cost > budget")).toBeInTheDocument();
    expect(screen.getByText("$1000")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
  });

  it("budget used reads n/a without budget", () => {
    render(<BuildCostTiles totals={{ ...TOTALS, budget: 0, budgetUsed: null }} />);
    expect(screen.getByText("n/a")).toBeInTheDocument();
    expect(screen.queryByText("NaN%")).not.toBeInTheDocument();
  });

  it("tiles show net amounts with a credit note", () => {
    render(
      <BuildCostTiles
        totals={{ ...TOTALS, cost: 70, invoiced: -20, remainingBudget: 930, remainingToInvoice: 90 }}
      />,
    );
    expect(screen.getByText("$70")).toBeInTheDocument();
    expect(screen.getByText("$-20")).toBeInTheDocument();
    expect(screen.getByText("$930")).toBeInTheDocument();
  });
});

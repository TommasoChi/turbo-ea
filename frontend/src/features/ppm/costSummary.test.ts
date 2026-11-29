import { describe, expect, it } from "vitest";
import type { PpmFinancials, PpmRollupOut } from "@/types";
import {
  costSummary,
  cpiTone,
  invoicedTotal,
  percentOf,
  toneColor,
  varianceTone,
} from "./costSummary";
import type { FinancialTotals } from "./derivedFinancials";

function totals(
  budget: [number, number],
  actual: [number, number],
  derived = false,
): FinancialTotals {
  const side = ([capex, opex]: [number, number]) => ({
    capex,
    opex,
    total: capex + opex,
    derived,
  });
  return { budget: side(budget), actual: side(actual) };
}

describe("costSummary", () => {
  it("variance is cost minus budget with a percentage of the budget", () => {
    const s = costSummary(totals([800_000, 400_000], [600_000, 380_000]), 0);
    expect(s.total.budget).toBe(1_200_000);
    expect(s.total.cost).toBe(980_000);
    expect(s.total.variance).toBe(-220_000);
    expect(s.total.pct).toBeCloseTo(-18.3333, 3);
  });

  it("no percentage when the budget is 0", () => {
    const s = costSummary(totals([0, 0], [50, 0]), 0);
    expect(s.total.variance).toBe(50);
    expect(s.total.pct).toBeNull();
  });

  it("capex and opex figures", () => {
    const s = costSummary(totals([100, 200], [150, 100]), 0);
    expect(s.capex).toEqual({ budget: 100, cost: 150, variance: 50, pct: 50 });
    expect(s.opex).toEqual({ budget: 200, cost: 100, variance: -100, pct: -50 });
  });

  it("invoiced and remaining are percentages of cost", () => {
    const s = costSummary(totals([0, 0], [300, 100]), 100);
    expect(s.invoiced).toBe(100);
    expect(s.remaining).toBe(300);
    expect(s.invoicedPct).toBe(25);
    expect(s.remainingPct).toBe(75);
  });

  it("remaining can be negative", () => {
    const s = costSummary(totals([0, 0], [50, 0]), 80);
    expect(s.remaining).toBe(-30);
    expect(s.remainingPct).toBe(-60);
  });

  it("invoiced and remaining percentages are none when the cost is 0", () => {
    const s = costSummary(totals([0, 0], [0, 0]), 10);
    expect(s.invoicedPct).toBeNull();
    expect(s.remainingPct).toBeNull();
  });
});

describe("tones", () => {
  it("variance: below 0 success, above 0 warning, 0 default", () => {
    expect(varianceTone(-1)).toBe("success");
    expect(varianceTone(1)).toBe("warning");
    expect(varianceTone(0)).toBe("default");
    expect(varianceTone(null)).toBe("default");
  });

  it("cpi: below 1 warning, above 1 success, 1 or n/a default", () => {
    expect(cpiTone(0.9)).toBe("warning");
    expect(cpiTone(1.1)).toBe("success");
    expect(cpiTone(1)).toBe("default");
    expect(cpiTone(null)).toBe("default");
  });

  it("cpi is judged as displayed, to 2 decimals", () => {
    expect(cpiTone(0.999)).toBe("default");
    expect(cpiTone(1.001)).toBe("default");
    expect(cpiTone(0.99)).toBe("warning");
    expect(cpiTone(1.01)).toBe("success");
  });
});

describe("percentOf", () => {
  it("is none when the whole is 0 or less", () => {
    expect(percentOf(5, 0)).toBeNull();
    expect(percentOf(5, -1)).toBeNull();
    expect(percentOf(5, 20)).toBe(25);
  });
});

describe("invoicedTotal", () => {
  const financials = { actual_invoiced: "42.5" } as PpmFinancials;
  const rollup = { total_invoiced: 99 } as PpmRollupOut;

  it("reads the rollup on a derived side and the own invoices otherwise", () => {
    expect(invoicedTotal(financials, rollup, true)).toBe(99);
    expect(invoicedTotal(financials, rollup, false)).toBe(42.5);
  });

  it("is 0 when the figure is withheld or missing", () => {
    expect(invoicedTotal(financials, { descendant_count: 0 } as PpmRollupOut, true)).toBe(0);
    expect(invoicedTotal(null, null, true)).toBe(0);
    expect(invoicedTotal({} as PpmFinancials, null, false)).toBe(0);
    expect(invoicedTotal(undefined, null, false)).toBe(0);
  });
});

describe("toneColor", () => {
  const palette = { success: { main: "S" }, warning: { main: "W" } } as never;

  it("is the palette colour of a verdict and undefined for the default tone", () => {
    expect(toneColor(palette, "success")).toBe("S");
    expect(toneColor(palette, "warning")).toBe("W");
    expect(toneColor(palette, "default")).toBeUndefined();
  });
});

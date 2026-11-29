/** The figures of the Budget & Costs strip, from the totals the page already derives. */
import type { Palette } from "@mui/material/styles";
import type { PpmFinancials, PpmRollupOut } from "@/types";
import type { FinancialTotals, SideTotals } from "./derivedFinancials";

export type Tone = "success" | "warning" | "default";

/** Cost over budget is bad news, under it good; null (variance at completion n/a) is neutral. */
export function varianceTone(value: number | null): Tone {
  if (value == null || value === 0) return "default";
  return value < 0 ? "success" : "warning";
}

/** The palette colour of a verdict; undefined for the default tone, so the text keeps its own. */
export function toneColor(palette: Pick<Palette, "success" | "warning">, tone: Tone): string | undefined {
  return tone === "default" ? undefined : palette[tone].main;
}

/** Judged on the CPI as displayed (2 decimals), so 0.999 reads "1.00" and is never amber. */
export function cpiTone(cpi: number | null): Tone {
  if (cpi == null) return "default";
  const shown = Number(cpi.toFixed(2));
  if (shown === 1) return "default";
  return shown < 1 ? "warning" : "success";
}

export function percentOf(part: number, whole: number): number | null {
  return whole > 0 ? (part / whole) * 100 : null;
}

export interface VarianceFigure {
  budget: number;
  cost: number;
  variance: number;
  pct: number | null;
}

export interface CostSummary {
  budget: SideTotals;
  cost: SideTotals;
  total: VarianceFigure;
  capex: VarianceFigure;
  opex: VarianceFigure;
  invoiced: number;
  remaining: number;
  invoicedPct: number | null;
  remainingPct: number | null;
}

function figure(budget: number, cost: number): VarianceFigure {
  const variance = cost - budget;
  return { budget, cost, variance, pct: percentOf(variance, budget) };
}

export function costSummary(totals: FinancialTotals, invoiced: number): CostSummary {
  const { budget, actual: cost } = totals;
  const remaining = cost.total - invoiced;
  return {
    budget,
    cost,
    total: figure(budget.total, cost.total),
    capex: figure(budget.capex, cost.capex),
    opex: figure(budget.opex, cost.opex),
    invoiced,
    remaining,
    invoicedPct: percentOf(invoiced, cost.total),
    remainingPct: percentOf(remaining, cost.total),
  };
}

/** A derived side reads the invoices of the initiatives beneath; otherwise the page's own. */
export function invoicedTotal(
  financials: PpmFinancials | null | undefined,
  rollup: PpmRollupOut | null,
  costDerived: boolean,
): number {
  if (costDerived) return rollup?.total_invoiced ?? 0;
  return Number(financials?.actual_invoiced ?? 0);
}

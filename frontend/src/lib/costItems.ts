import { parseIsoDate, todayIsoDate } from "@/lib/dates";
import { CATEGORICAL_COLORS, STATUS_COLORS } from "@/theme/tokens";

/** Card types whose cost is a list of cost items (mirrors `COST_ITEM_TYPES` in the backend). */
export const COST_ITEM_TYPES: readonly string[] = ["Application", "ITComponent"];

/** The derived total those types keep in `attributes`: read-only, the items are the source. */
export const DERIVED_COST_FIELD = "costTotalAnnual";

/** A renewal this many days away (or already past) is flagged on its tile. */
export const RENEWAL_NEAR_DAYS = 90;

export const isCostItemType = (typeKey: string): boolean => COST_ITEM_TYPES.includes(typeKey);

/** `FY26` for the fiscal year 2026 (named after the calendar year it ends in). */
export const shortFiscalYear = (fy: number): string => `FY${String(fy % 100).padStart(2, "0")}`;

/** Whether an ISO renewal date falls within `RENEWAL_NEAR_DAYS` of `today` (past dates included). */
export function isRenewalNear(date: string | null | undefined, today: string = todayIsoDate()): boolean {
  const d = parseIsoDate(date);
  const t = parseIsoDate(today);
  if (!d || !t) return false;
  const days = Math.round((d.getTime() - t.getTime()) / 86_400_000);
  return days <= RENEWAL_NEAR_DAYS;
}

/** A calculated-fields map with the derived cost total added for the cost-item types. */
export function withDerivedCostFields(map: Record<string, string[]>): Record<string, string[]> {
  const out = { ...map };
  for (const type of COST_ITEM_TYPES) {
    const keys = out[type] ?? [];
    if (!keys.includes(DERIVED_COST_FIELD)) out[type] = [...keys, DERIVED_COST_FIELD];
  }
  return out;
}

/**
 * A cost item's colour, the same on the card and in the report: its index among the active
 * catalogue items (catalogue order) picks from the palette; archived or unknown items are grey.
 */
export function costItemColorOf(
  catalogue: readonly { key: string; archived: boolean }[] | null | undefined,
): (key: string) => string {
  const index = new Map((catalogue ?? []).filter((c) => !c.archived).map((c, i) => [c.key, i]));
  return (key) => {
    const i = index.get(key);
    return i === undefined ? STATUS_COLORS.neutral : CATEGORICAL_COLORS[i % CATEGORICAL_COLORS.length];
  };
}

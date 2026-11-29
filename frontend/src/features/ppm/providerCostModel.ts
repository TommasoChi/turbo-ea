/**
 * Groups cost by Provider for the three Budget & Costs charts.
 *
 * Chart 1 groups by the budget line's (parent) Provider, charts 2 and 3 by the
 * cost item's effective Provider. A Provider the reader cannot see is one
 * unnamed "hidden" group, so totals add up without revealing a name.
 */
import type { PmlReferenceDisplay, PpmFinancials, PpmRollupOut } from "@/types";

export interface ProviderCostRow {
  parent: PmlReferenceDisplay | null;
  provider: PmlReferenceDisplay | null;
  actual: number;
  invoiced: number;
}

export type SliceKind = "provider" | "unspecified" | "hidden" | "other";

/** Chart 1 slices; also the legend of charts 1-3. */
export interface ProviderLegendEntry {
  key: string;
  kind: SliceKind;
  name?: string;
  actual: number;
}

/** Bars of charts 2-3. */
export interface ProviderBar {
  key: string;
  kind: SliceKind;
  name?: string;
  actual: number;
  invoiced: number;
}

export interface ProviderSegment {
  barKey: string;
  parentKey: string;
  actual: number;
  invoiced: number;
}

export interface ProviderCostModel {
  parents: ProviderLegendEntry[];
  bars: ProviderBar[];
  segments: ProviderSegment[];
  excludedParents: { kind: SliceKind; name?: string; actual: number }[];
  excludedBars: { kind: SliceKind; name?: string; actual: number; invoiced: number }[];
  total: number;
}

export const PARENT_SLICE_CAP = 6;
export const BAR_CAP = 10;

const UNSPECIFIED = "__unspecified";
const HIDDEN = "__hidden";
const OTHER = "__other";

export function providerRowsFromFinancials(data: PpmFinancials): ProviderCostRow[] {
  const parentByBudget = new Map(data.budget_lines.map((b) => [b.id, b.provider ?? null]));
  return data.cost_items.map((c) => ({
    parent: c.budget_line_id ? (parentByBudget.get(c.budget_line_id) ?? null) : null,
    provider: c.provider ?? null,
    actual: Number(c.actual ?? 0),
    invoiced: Number(c.total_invoiced ?? 0),
  }));
}

export function providerRowsFromRollup(rollup: PpmRollupOut): ProviderCostRow[] {
  return rollup.by_provider ?? [];
}

/** A derived cost side reads the Providers of the initiatives beneath; otherwise the page's own. */
export function providerCostRows(
  financials: PpmFinancials,
  rollup: PpmRollupOut | null,
  costDerived: boolean,
): ProviderCostRow[] {
  return costDerived && rollup
    ? providerRowsFromRollup(rollup)
    : providerRowsFromFinancials(financials);
}

function keyOf(ref: PmlReferenceDisplay | null): string {
  if (ref === null) return UNSPECIFIED;
  return ref.status === "UNAVAILABLE" || !ref.id ? HIDDEN : ref.id;
}

function kindOf(key: string): SliceKind {
  if (key === UNSPECIFIED) return "unspecified";
  if (key === HIDDEN) return "hidden";
  return key === OTHER ? "other" : "provider";
}

interface Group {
  key: string;
  name?: string;
  actual: number;
  invoiced: number;
}

function group(
  rows: readonly ProviderCostRow[],
  pick: (r: ProviderCostRow) => PmlReferenceDisplay | null,
) {
  const groups = new Map<string, Group>();
  for (const r of rows) {
    const ref = pick(r);
    const key = keyOf(ref);
    const g = groups.get(key) ?? {
      key,
      name: kindOf(key) === "provider" ? ref?.name : undefined,
      actual: 0,
      invoiced: 0,
    };
    g.actual += r.actual;
    g.invoiced += r.invoiced;
    groups.set(key, g);
  }
  return [...groups.values()];
}

/** Drops groups with net cost <= 0 (listed apart) and folds all but the `cap` largest Providers. */
function arrange(groups: Group[], cap: number) {
  const excluded = groups.filter((g) => !(g.actual > 0));
  const live = groups.filter((g) => g.actual > 0);
  const providers = live
    .filter((g) => kindOf(g.key) === "provider")
    .sort((a, b) => b.actual - a.actual || (a.name ?? a.key).localeCompare(b.name ?? b.key));
  const kept = providers.slice(0, cap);
  const folded = providers.slice(cap);
  const entries: Group[] = [...kept];
  if (folded.length > 0) {
    entries.push({
      key: OTHER,
      actual: folded.reduce((s, g) => s + g.actual, 0),
      invoiced: folded.reduce((s, g) => s + g.invoiced, 0),
    });
  }
  for (const k of [UNSPECIFIED, HIDDEN]) {
    const g = live.find((x) => x.key === k);
    if (g) entries.push(g);
  }
  const keptKeys = new Set(kept.map((g) => g.key));
  const excludedKeys = new Set(excluded.map((g) => g.key));
  const fold = (key: string) =>
    kindOf(key) !== "provider" || keptKeys.has(key) || excludedKeys.has(key) ? key : OTHER;
  return { entries, excluded, fold, excludedKeys };
}

export function buildProviderCostModel(rows: readonly ProviderCostRow[]): ProviderCostModel {
  const p = arrange(
    group(rows, (r) => r.parent),
    PARENT_SLICE_CAP,
  );
  const b = arrange(
    group(rows, (r) => r.provider),
    BAR_CAP,
  );

  const segments = new Map<string, ProviderSegment>();
  for (const r of rows) {
    const rawBar = keyOf(r.provider);
    if (b.excludedKeys.has(rawBar)) continue;
    const barKey = b.fold(rawBar);
    const parentKey = p.fold(keyOf(r.parent));
    const id = `${barKey}\u0000${parentKey}`;
    const s = segments.get(id) ?? { barKey, parentKey, actual: 0, invoiced: 0 };
    s.actual += r.actual;
    s.invoiced += r.invoiced;
    segments.set(id, s);
  }

  return {
    parents: p.entries.map((g) => ({
      key: g.key,
      kind: kindOf(g.key),
      name: g.name,
      actual: g.actual,
    })),
    bars: b.entries.map((g) => ({
      key: g.key,
      kind: kindOf(g.key),
      name: g.name,
      actual: g.actual,
      invoiced: g.invoiced,
    })),
    segments: [...segments.values()],
    excludedParents: p.excluded.map((g) => ({
      kind: kindOf(g.key),
      name: g.name,
      actual: g.actual,
    })),
    excludedBars: b.excluded.map((g) => ({
      kind: kindOf(g.key),
      name: g.name,
      actual: g.actual,
      invoiced: g.invoiced,
    })),
    total: rows.reduce((s, r) => s + r.actual, 0),
  };
}

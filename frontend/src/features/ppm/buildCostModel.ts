import type {
  BuildCostInitiative,
  BuildCostResponse,
  BuildCostRow,
  BuildCostTotals,
  InitiativeBar,
  ProviderShare,
} from "@/types";

/** What a click on a chart element selects: the initiatives that make it up. `key` toggles it off on a second click. */
export interface ChartSelection {
  key: string;
  label: string;
  ids: Set<string>;
}

export const PROVIDER_LIMIT = 6;
export const UNSPECIFIED = "__unspecified__";
export const OTHER = "__other__";
const TOP_LIMIT = 10;

// Sums of decimal amounts drift (0.1 + 0.2): round every sum before it is compared or clamped.
// The `+ 0` turns a -0 into 0.
export const toCents = (x: number) => Math.round(x * 100) / 100 + 0;

const addTo = (map: Map<string, number>, key: string, amount: number) =>
  map.set(key, (map.get(key) ?? 0) + amount);

export function inScope(data: BuildCostResponse, scope: Set<string> | null) {
  const keep = (id: string) => scope === null || scope.has(id);
  const rows = data.rows.filter((r) => keep(r.initiative_id));
  const allInitiatives = (data.initiatives ?? []).filter((i) => keep(i.id));
  const withRows = new Set(rows.map((r) => r.initiative_id));
  const initiatives = allInitiatives.filter((i) => withRows.has(i.id));
  return { rows, initiatives, allInitiatives };
}

function sumKind(rows: BuildCostRow[], kind: BuildCostRow["kind"]): number {
  let total = 0;
  for (const r of rows) if (r.kind === kind) total += r.amount;
  return toCents(total);
}

export function buildCostTotals(
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
): BuildCostTotals {
  const budget = sumKind(rows, "budget");
  const cost = sumKind(rows, "cost");
  const erp = sumKind(rows, "erp");
  const perBudget = new Map<string, number>();
  const perCost = new Map<string, number>();
  for (const r of rows) {
    if (r.kind === "budget") addTo(perBudget, r.initiative_id, r.amount);
    if (r.kind === "cost") addTo(perCost, r.initiative_id, r.amount);
  }
  const overBudget = initiatives.filter(
    (i) => toCents(perCost.get(i.id) ?? 0) > toCents(perBudget.get(i.id) ?? 0),
  ).length;
  return {
    initiatives: initiatives.length,
    budget,
    cost,
    erp,
    budgetUsed: budget === 0 ? null : cost / budget,
    remainingBudget: toCents(budget - cost),
    overBudget,
  };
}

export function undatedErpTotal(allInitiatives: BuildCostInitiative[]): number {
  return toCents(allInitiatives.reduce((sum, i) => sum + i.undated_erp, 0));
}

export function undatedTotal(allInitiatives: BuildCostInitiative[]): number {
  return toCents(allInitiatives.reduce((sum, i) => sum + i.undated_cost, 0));
}

function providerOf(r: BuildCostRow, by: "parent" | "effective") {
  return by === "parent"
    ? { id: r.parent_provider_id, name: r.parent_provider_name }
    : { id: r.provider_id, name: r.provider_name };
}

interface ProviderBucket {
  share: ProviderShare;
  initiatives: Set<string>;
}

function providerBuckets(rows: BuildCostRow[], by: "parent" | "effective"): ProviderBucket[] {
  const named = new Map<string, ProviderBucket>();
  let unspecified: { value: number; initiatives: Set<string> } | null = null;
  for (const r of rows) {
    if (r.kind !== "cost") continue;
    const { id, name } = providerOf(r, by);
    if (id === null) {
      unspecified ??= { value: 0, initiatives: new Set() };
      unspecified.value += r.amount;
      unspecified.initiatives.add(r.initiative_id);
      continue;
    }
    const bucket = named.get(id) ?? { share: { key: id, name, value: 0 }, initiatives: new Set() };
    bucket.share.value += r.amount;
    bucket.initiatives.add(r.initiative_id);
    named.set(id, bucket);
  }
  const ranked = [...named.values()]
    .map((b) => ({ ...b, share: { ...b.share, value: toCents(b.share.value) } }))
    .sort((a, b) => b.share.value - a.share.value || (a.share.key < b.share.key ? -1 : 1));
  const out = ranked.slice(0, PROVIDER_LIMIT);
  const rest = ranked.slice(PROVIDER_LIMIT);
  if (rest.length) {
    out.push({
      share: { key: OTHER, name: null, value: toCents(rest.reduce((s, x) => s + x.share.value, 0)) },
      initiatives: new Set(rest.flatMap((x) => [...x.initiatives])),
    });
  }
  if (unspecified !== null) {
    out.push({
      share: { key: UNSPECIFIED, name: null, value: toCents(unspecified.value) },
      initiatives: unspecified.initiatives,
    });
  }
  return out;
}

export function providerShares(rows: BuildCostRow[], by: "parent" | "effective"): ProviderShare[] {
  return providerBuckets(rows, by).map((b) => b.share);
}

/** The initiatives whose cost rows make up each slice (`providerShares` keys, Other and Unspecified included). */
export function providerShareInitiatives(
  rows: BuildCostRow[],
  by: "parent" | "effective",
): Map<string, Set<string>> {
  return new Map(providerBuckets(rows, by).map((b) => [b.share.key, b.initiatives]));
}

export function donutSlices<T extends { value: number }>(slices: T[]) {
  return {
    shown: slices.filter((s) => s.value > 0),
    leftOut: slices.filter((s) => s.value <= 0),
  };
}

export function providerColors(
  rows: BuildCostRow[],
  palette: { categorical: readonly string[]; other: string; unspecified: string },
): Record<string, string> {
  const effective = new Map<string, number>();
  for (const r of rows) {
    if (r.kind === "cost" && r.provider_id !== null) addTo(effective, r.provider_id, r.amount);
  }
  const isNamed = (s: ProviderShare) => s.key !== OTHER && s.key !== UNSPECIFIED;
  const shown = new Set(
    (["parent", "effective"] as const).flatMap((by) =>
      providerShares(rows, by)
        .filter(isNamed)
        .map((s) => s.key),
    ),
  );
  const net = (id: string) => toCents(effective.get(id) ?? 0);
  const ranked = [...shown].sort((a, b) => net(b) - net(a) || (a < b ? -1 : 1));
  const colors: Record<string, string> = {
    [OTHER]: palette.other,
    [UNSPECIFIED]: palette.unspecified,
  };
  ranked.forEach((id, i) => {
    colors[id] = palette.categorical[i % palette.categorical.length];
  });
  return colors;
}

export interface InitiativeFigures {
  budget: number;
  cost: number;
  erp: number;
}

/** Budget, cost and ERP of every listed initiative; a row of an unlisted one is ignored. */
export function initiativeFigures(
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
): Map<string, InitiativeFigures> {
  const byId = new Map<string, InitiativeFigures>(
    initiatives.map((i) => [i.id, { budget: 0, cost: 0, erp: 0 }]),
  );
  for (const r of rows) {
    const figures = byId.get(r.initiative_id);
    if (figures) figures[r.kind] += r.amount;
  }
  for (const f of byId.values()) {
    f.budget = toCents(f.budget);
    f.cost = toCents(f.cost);
    f.erp = toCents(f.erp);
  }
  return byId;
}

export function perInitiative(
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
): InitiativeBar[] {
  const figures = initiativeFigures(rows, initiatives);
  return initiatives
    .map((i) => ({ key: i.id, name: i.name, ...(figures.get(i.id) as InitiativeFigures) }))
    .sort((a, b) => b.cost - a.cost || (a.key < b.key ? -1 : 1))
    .slice(0, TOP_LIMIT);
}

import type {
  BuildCostInitiative,
  BuildCostResponse,
  BuildCostRow,
  BuildCostTotals,
  InitiativeBar,
  ProviderShare,
} from "@/types";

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
  const invoiced = sumKind(rows, "invoice");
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
    invoiced,
    budgetUsed: budget === 0 ? null : cost / budget,
    remainingBudget: toCents(budget - cost),
    remainingToInvoice: Math.max(0, toCents(cost - invoiced)),
    overInvoiced: Math.max(0, toCents(invoiced - cost)),
    overBudget,
  };
}

export function undatedTotal(allInitiatives: BuildCostInitiative[]): number {
  return toCents(allInitiatives.reduce((sum, i) => sum + i.undated_cost, 0));
}

function providerOf(r: BuildCostRow, by: "parent" | "effective") {
  return by === "parent"
    ? { id: r.parent_provider_id, name: r.parent_provider_name }
    : { id: r.provider_id, name: r.provider_name };
}

export function providerShares(rows: BuildCostRow[], by: "parent" | "effective"): ProviderShare[] {
  const named = new Map<string, ProviderShare>();
  let unspecified: number | null = null;
  for (const r of rows) {
    if (r.kind !== "cost") continue;
    const { id, name } = providerOf(r, by);
    if (id === null) {
      unspecified = (unspecified ?? 0) + r.amount;
      continue;
    }
    const share = named.get(id) ?? { key: id, name, value: 0 };
    share.value += r.amount;
    named.set(id, share);
  }
  const ranked = [...named.values()]
    .map((s) => ({ ...s, value: toCents(s.value) }))
    .sort((a, b) => b.value - a.value || (a.key < b.key ? -1 : 1));
  const out = ranked.slice(0, PROVIDER_LIMIT);
  const rest = ranked.slice(PROVIDER_LIMIT);
  if (rest.length) {
    out.push({ key: OTHER, name: null, value: toCents(rest.reduce((s, x) => s + x.value, 0)) });
  }
  if (unspecified !== null) {
    out.push({ key: UNSPECIFIED, name: null, value: toCents(unspecified) });
  }
  return out;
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

export function perInitiative(
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
  grouped: boolean,
): InitiativeBar[] {
  const keyFor = (i: BuildCostInitiative) => (grouped ? (i.group_id ?? UNSPECIFIED) : i.id);
  const byKey = new Map<string, InitiativeBar>();
  for (const i of initiatives) {
    const key = keyFor(i);
    if (!byKey.has(key)) {
      byKey.set(key, {
        key,
        name: grouped ? i.group_name : i.name,
        budget: 0,
        cost: 0,
        invoiced: 0,
      });
    }
  }
  const keyOf = new Map(initiatives.map((i) => [i.id, keyFor(i)]));
  for (const r of rows) {
    const bar = byKey.get(keyOf.get(r.initiative_id) ?? "");
    if (!bar) continue;
    if (r.kind === "budget") bar.budget += r.amount;
    else if (r.kind === "cost") bar.cost += r.amount;
    else bar.invoiced += r.amount;
  }
  const ranked = [...byKey.values()]
    .map((b) => ({
      ...b,
      budget: toCents(b.budget),
      cost: toCents(b.cost),
      invoiced: toCents(b.invoiced),
    }))
    .sort((a, b) => b.cost - a.cost || (a.key < b.key ? -1 : 1));
  const top = ranked.slice(0, TOP_LIMIT);
  const rest = ranked.slice(TOP_LIMIT);
  if (grouped && rest.length) {
    const sum = (pick: (b: InitiativeBar) => number) =>
      toCents(rest.reduce((s, b) => s + pick(b), 0));
    top.push({
      key: OTHER,
      name: null,
      budget: sum((b) => b.budget),
      cost: sum((b) => b.cost),
      invoiced: sum((b) => b.invoiced),
    });
  }
  return top;
}

export function cumulativeByMonth(rows: BuildCostRow[], startMonth: number) {
  const cost = new Array<number>(12).fill(0);
  const invoiced = new Array<number>(12).fill(0);
  for (const r of rows) {
    if (r.date === null) continue;
    const month = Number(r.date.slice(5, 7));
    const index = (month - startMonth + 12) % 12;
    (r.kind === "cost" ? cost : invoiced)[index] += r.amount;
  }
  for (let i = 1; i < 12; i++) {
    cost[i] += cost[i - 1];
    invoiced[i] += invoiced[i - 1];
  }
  return { cost: cost.map(toCents), invoiced: invoiced.map(toCents) };
}

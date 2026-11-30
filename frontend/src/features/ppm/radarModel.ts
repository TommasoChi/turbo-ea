import type { BuildCostInitiative, BuildCostRow, RadarCatalogue, RadarField } from "@/types";
import { OTHER, toCents, UNSPECIFIED } from "./buildCostModel";

export type RadarMeasure = "initiatives" | "budget" | "cost" | "erp";
export type Radar2Measure = "cost" | "erp";
export type RadarScale = "total" | "subtotal";
export interface RadarSpoke {
  key: string;
  label: string;
  inactive: boolean;
}
export interface RadarSeries {
  key: string;
  label: string;
  values: number[];
}
export interface MinMax {
  min: { spoke: RadarSpoke; value: number } | null;
  max: { spoke: RadarSpoke; value: number } | null;
  spread: number | null;
}
export interface RadarData {
  spokes: RadarSpoke[];
  series: RadarSeries[];
  max: number;
  minMax: MinMax;
  fallback: boolean;
  zeroSpokes: RadarSpoke[];
  /** The initiatives behind each drawn series, one set per spoke (same order as `spokes`). */
  members: Map<string, Set<string>[]>;
}

const MAX_SPOKES = 12;
const MAX_SERIES = 6;
const KIND = { budget: "budget", cost: "cost", erp: "erp" } as const;

const byLabel = (a: { label: string }, b: { label: string }) => a.label.localeCompare(b.label);

/** The id a row (or an initiative, for initiative-level fields) holds for a field; a value the
 *  catalogue does not list, and an absent key, read as null (Unspecified). */
function read(
  field: RadarField,
  row: BuildCostRow | undefined,
  init: BuildCostInitiative | undefined,
): { id: string | null; name: string | null } {
  const k = field.key;
  let id: string | null | undefined;
  let name: string | null | undefined;
  if (k === "provider" && row) {
    const own = row.kind === "budget";
    id = own ? row.parent_provider_id : row.provider_id;
    name = own ? row.parent_provider_name : row.provider_name;
  } else if (k === "organization") {
    id = init?.organization_id;
    name = init?.organization_name;
  } else if (k.startsWith("initiative:")) id = init?.fields[k];
  else if (k === "category") id = row?.category;
  else if (field.source === "cost_item" && row?.kind === "budget") id = null;
  else id = row?.fields[k];
  if (!id) return { id: null, name: null };
  if (field.options.length > 0 && !field.options.some((o) => o.id === id)) {
    return { id: null, name: null };
  }
  return { id, name: name ?? null };
}

function optionLabel(field: RadarField, id: string, name: string | null): string {
  return field.options.find((o) => o.id === id)?.label ?? name ?? id;
}

const marker = (key: string): RadarSpoke => ({ key, label: key, inactive: false });

function spokeModel(field: RadarField, rows: BuildCostRow[], initiatives: BuildCostInitiative[]) {
  const initById = new Map(initiatives.map((i) => [i.id, i]));
  const perRow = field.source === "provider";
  const ids = new Map<string, Set<string>>();
  const names = new Map<string, string | null>();
  const note = (id: string | null, name: string | null, initiativeId: string) => {
    const key = id ?? UNSPECIFIED;
    if (!ids.has(key)) ids.set(key, new Set());
    ids.get(key)?.add(initiativeId);
    if (id) names.set(id, name);
  };
  if (perRow) {
    for (const r of rows) {
      const { id, name } = read(field, r, initById.get(r.initiative_id));
      note(id, name, r.initiative_id);
    }
  } else {
    for (const i of initiatives) {
      const { id, name } = read(field, undefined, i);
      note(id, name, i.id);
    }
  }
  const count = (key: string) => ids.get(key)?.size ?? 0;

  let natural: RadarSpoke[];
  if (field.options.length > 0) {
    natural = field.options
      .filter((o) => o.active || count(o.id) > 0)
      .map((o) => ({ key: o.id, label: o.label, inactive: !o.active }));
  } else {
    natural = [...names.entries()]
      .map(([key, name]) => ({ key, label: optionLabel(field, key, name), inactive: false }))
      .sort((a, b) => count(b.key) - count(a.key) || byLabel(a, b));
  }
  if (count(UNSPECIFIED) > 0) natural.push(marker(UNSPECIFIED));

  const keep = new Set(
    [...natural]
      .sort((a, b) => count(b.key) - count(a.key) || byLabel(a, b))
      .slice(0, MAX_SPOKES)
      .map((s) => s.key),
  );
  const spokes = natural.filter((s) => keep.has(s.key));
  if (keep.size < natural.length) spokes.push(marker(OTHER));

  const keyOf = (r: BuildCostRow): string => {
    const { id } = read(field, r, initById.get(r.initiative_id));
    const key = id ?? UNSPECIFIED;
    return keep.has(key) ? key : OTHER;
  };
  return { spokes, keyOf };
}

function spokeSetup(
  catalogue: RadarCatalogue,
  spokeField: string,
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
) {
  const field =
    catalogue.spoke_fields.find((f) => f.key === spokeField) ?? catalogue.spoke_fields[0];
  if (!field) return null;
  const model = spokeModel(field, rows, initiatives);
  const index = new Map(model.spokes.map((s, i) => [s.key, i]));
  return { ...model, index };
}

const sumValues = (xs: number[]) => toCents(xs.reduce((a, b) => a + b, 0));

export function minMax(spokes: RadarSpoke[], totals: number[]): MinMax {
  const result: MinMax = { min: null, max: null, spread: null };
  for (let i = 0; i < spokes.length; i++) {
    const value = totals[i];
    if (!(value > 0)) continue;
    if (!result.min || value < result.min.value) result.min = { spoke: spokes[i], value };
    if (!result.max || value > result.max.value) result.max = { spoke: spokes[i], value };
  }
  if (result.min && result.max) result.spread = result.max.value / result.min.value;
  return result;
}

function finish(
  spokes: RadarSpoke[],
  series: RadarSeries[],
  totals: number[],
  max: number,
  allTotals: number[] = totals,
  members: Map<string, Set<string>[]> = new Map(),
): RadarData {
  const counted = spokes.filter((s, i) => s.key !== UNSPECIFIED || allTotals[i] !== 0).length;
  return {
    spokes,
    series,
    max,
    minMax: minMax(spokes, totals),
    fallback: counted < 3,
    zeroSpokes: spokes.filter((_, i) => !(totals[i] > 0)),
    members,
  };
}

/** The initiatives behind a spoke, a series, or one bar (both): what a click on it selects. */
export function radarMembers(
  data: RadarData,
  at: { spoke?: number; series?: string },
): Set<string> {
  const out = new Set<string>();
  for (const [key, perSpoke] of data.members) {
    if (at.series !== undefined && key !== at.series) continue;
    perSpoke.forEach((ids, i) => {
      if (at.spoke === undefined || at.spoke === i) for (const id of ids) out.add(id);
    });
  }
  return out;
}

export function seriesFieldsFor(measure: RadarMeasure, catalogue: RadarCatalogue): RadarField[] {
  return catalogue.series_fields.filter(
    (f) => measure !== "budget" || f.source === "budget" || f.source === "category",
  );
}

type Cell = { cents: number; ids: Set<string> };

export function radar1(
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
  catalogue: RadarCatalogue,
  spokeField: string,
  measure: RadarMeasure,
  seriesField: string,
  scale: RadarScale,
  visible: ReadonlySet<string> | null,
): RadarData {
  const setup = spokeSetup(catalogue, spokeField, rows, initiatives);
  const field =
    seriesFieldsFor(measure, catalogue).find((f) => f.key === seriesField) ??
    catalogue.series_fields.find((f) => f.key === "category");
  if (!setup || !field) return finish([], [], [], 0);
  const { spokes, keyOf, index } = setup;

  const labels = new Map<string, string>();
  const cells = new Map<string, Map<string, Cell>>();
  for (const r of rows) {
    if (measure !== "initiatives" && r.kind !== KIND[measure]) continue;
    const pKey = keyOf(r);
    if (!index.has(pKey)) continue;
    const { id, name } = read(field, r, undefined);
    const sKey = id ?? UNSPECIFIED;
    if (id) labels.set(id, optionLabel(field, id, name));
    const bySpoke = cells.get(sKey) ?? new Map<string, Cell>();
    cells.set(sKey, bySpoke);
    const cell = bySpoke.get(pKey) ?? { cents: 0, ids: new Set<string>() };
    bySpoke.set(pKey, cell);
    cell.cents += Math.round(r.amount * 100);
    cell.ids.add(r.initiative_id);
  }

  const valueOf = (c: Cell) => (measure === "initiatives" ? c.ids.size : toCents(c.cents / 100));
  const totalOf = (bySpoke: Map<string, Cell>) => sumValues([...bySpoke.values()].map(valueOf));
  const label = (key: string) => (key === UNSPECIFIED ? key : (labels.get(key) ?? key));
  const ranked = [...cells.entries()]
    .map(([key, bySpoke]) => ({ key, label: label(key), total: totalOf(bySpoke) }))
    .sort(
      (a, b) =>
        b.total - a.total ||
        Number(a.key === UNSPECIFIED) - Number(b.key === UNSPECIFIED) ||
        byLabel(a, b),
    );
  const kept = new Set(ranked.slice(0, MAX_SERIES).map((s) => s.key));

  const merged = new Map<string, Map<string, Cell>>();
  for (const [sKey, bySpoke] of cells) {
    const target = kept.has(sKey) ? sKey : OTHER;
    const into = merged.get(target) ?? new Map<string, Cell>();
    merged.set(target, into);
    for (const [pKey, c] of bySpoke) {
      const cell = into.get(pKey) ?? { cents: 0, ids: new Set<string>() };
      into.set(pKey, cell);
      cell.cents += c.cents;
      for (const id of c.ids) cell.ids.add(id);
    }
  }

  const members = new Map<string, Set<string>[]>();
  const series: RadarSeries[] = ranked
    .filter((s) => kept.has(s.key))
    .map((s) => s.key)
    .concat(kept.size < ranked.length ? [OTHER] : [])
    .map((key) => {
      const values = spokes.map(() => 0);
      const ids = spokes.map(() => new Set<string>());
      for (const [pKey, c] of merged.get(key) ?? []) {
        const at = index.get(pKey);
        if (at === undefined) continue;
        values[at] = valueOf(c);
        ids[at] = c.ids;
      }
      members.set(key, ids);
      return { key, label: label(key), values };
    });

  const stack = (list: RadarSeries[]) =>
    spokes.map((_, i) => sumValues(list.map((s) => s.values[i])));
  const totals = stack(series.filter((s) => visible === null || visible.has(s.key)));
  const max = Math.max(0, ...totals, scale === "total" ? sumValues(totals) : 0);
  return finish(spokes, series, totals, max, stack(series), members);
}

export function radar2(
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
  catalogue: RadarCatalogue,
  spokeField: string,
  measure: Radar2Measure,
  scale: RadarScale,
): RadarData {
  const setup = spokeSetup(catalogue, spokeField, rows, initiatives);
  if (!setup) return finish([], [], [], 0);
  const { spokes, keyOf, index } = setup;
  const drawn: (keyof typeof KIND)[] =
    measure === "cost" ? ["cost", "budget"] : ["erp", "cost", "budget"];

  const members = new Map<string, Set<string>[]>();
  const series: RadarSeries[] = drawn.map((key) => {
    const cents = spokes.map(() => 0);
    const ids = spokes.map(() => new Set<string>());
    members.set(key, ids);
    for (const r of rows) {
      const at = index.get(keyOf(r));
      if (r.kind !== KIND[key] || at === undefined) continue;
      cents[at] += Math.round(r.amount * 100);
      ids[at].add(r.initiative_id);
    }
    return { key, label: key, values: cents.map((c) => toCents(c / 100)) };
  });
  const totals = series[0].values;
  const points = series.flatMap((s) => s.values);
  const max = Math.max(
    0,
    ...points,
    scale === "total" ? Math.max(...series.map((s) => sumValues(s.values))) : 0,
  );
  const drawnTotals = spokes.map((_, i) => sumValues(series.map((s) => s.values[i])));
  return finish(spokes, series, totals, max, drawnTotals, members);
}

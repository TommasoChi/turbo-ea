import { describe, expect, it } from "vitest";
import type {
  BuildCostInitiative,
  BuildCostRow,
  RadarCatalogue,
  RadarField,
  RadarOption,
} from "@/types";
import { OTHER, UNSPECIFIED } from "./buildCostModel";
import { minMax, radar1, radar2, radarMembers, seriesFieldsFor } from "./radarModel";

const opts = (...ids: string[]): RadarOption[] =>
  ids.map((id) => ({ id, label: id.toUpperCase(), active: !id.startsWith("old") }));

const sel = (
  key: string,
  source: RadarField["source"],
  options: RadarOption[] = [],
): RadarField => ({ key, label: key, source, options });

const init = (
  id: string,
  fields: Record<string, string | null> = {},
  extra: Partial<BuildCostInitiative> = {},
): BuildCostInitiative => ({
  id,
  name: id,
  lifetime_budget: 0,
  lifetime_cost: 0,
  undated_cost: 0,
  undated_erp: 0,
  completion: null,
  organization_id: null,
  organization_name: null,
  fields,
  ...extra,
});

let n = 0;
const row = (
  kind: BuildCostRow["kind"],
  initiative_id: string,
  amount: number,
  extra: Partial<BuildCostRow> = {},
): BuildCostRow => ({
  id: `r${n++}`,
  kind,
  initiative_id,
  category: "capex",
  amount,
  fiscal_year: 2026,
  date: null,
  parent_provider_id: null,
  parent_provider_name: null,
  provider_id: null,
  provider_name: null,
  fields: {},
  ...extra,
});

const STATUS = sel("initiative:status", "initiative", opts("a", "b", "old"));
const CAT = sel("category", "category", opts("capex", "opex"));
const catalogue = (
  spokes: RadarField[] = [STATUS],
  series: RadarField[] = [CAT],
): RadarCatalogue => ({
  spoke_fields: spokes,
  series_fields: series,
});
const spokesFor = (
  field: RadarField,
  rows: BuildCostRow[],
  initiatives: BuildCostInitiative[],
) =>
  radar1(rows, initiatives, catalogue([field]), field.key, "cost", "category", "total", null)
    .spokes;
const keys = (xs: { key: string }[]) => xs.map((x) => x.key);

describe("the spokes of a radar", () => {
  it("spokes are active options, inactive with data, Unspecified when missing", () => {
    const rows = [row("cost", "1", 1), row("cost", "2", 1), row("cost", "3", 1)];
    const initiatives = [
      init("1", { "initiative:status": "a" }),
      init("2", { "initiative:status": "old" }),
      init("3", { "initiative:status": null }),
    ];
    const spokes = spokesFor(STATUS, rows, initiatives);
    expect(spokes).toEqual([
      { key: "a", label: "A", inactive: false },
      { key: "b", label: "B", inactive: false },
      { key: "old", label: "OLD", inactive: true },
      { key: UNSPECIFIED, label: UNSPECIFIED, inactive: false },
    ]);
  });

  it("an inactive option without data is not a spoke and no Unspecified when nothing is missing", () => {
    const initiatives = [init("1", { "initiative:status": "a" })];
    expect(keys(spokesFor(STATUS, [row("cost", "1", 1)], initiatives))).toEqual(["a", "b"]);
  });

  it("an option id missing from the catalogue reads Unspecified, never the raw id", () => {
    const initiatives = [init("1", { "initiative:status": "ghost" })];
    const spokes = spokesFor(STATUS, [row("cost", "1", 1)], initiatives);
    expect(keys(spokes)).toEqual(["a", "b", UNSPECIFIED]);
  });

  it("more than 12 spokes fold into Other, kept by number of initiatives then label", () => {
    const ids = Array.from({ length: 14 }, (_, i) => `o${String(i).padStart(2, "0")}`);
    const field = sel("initiative:big", "initiative", opts(...[...ids].reverse()));
    // o13 has two initiatives, o00 none: o00 and o01 (zero, then label order) are dropped
    const initiatives = [
      init("x", { "initiative:big": "o13" }),
      init("y", { "initiative:big": "o13" }),
      ...ids.slice(2, 13).map((id) => init(id, { "initiative:big": id })),
    ];
    const spokes = spokesFor(field, [], initiatives);
    expect(spokes).toHaveLength(13);
    expect(spokes[12].key).toBe(OTHER);
    expect(keys(spokes)).not.toContain("o00");
    expect(keys(spokes)).not.toContain("o01");
    expect(keys(spokes).slice(0, 12)).toEqual(ids.slice(2).reverse());
  });

  it("provider spoke lists the providers found in the data, by their names", () => {
    const rows = [
      row("budget", "1", 1, { parent_provider_id: "p1", parent_provider_name: "Acme" }),
      row("cost", "1", 1, { provider_id: "p2", provider_name: "Zed" }),
      row("cost", "1", 1),
    ];
    const spokes = spokesFor(sel("provider", "provider"), rows, [init("1")]);
    expect(spokes).toEqual([
      { key: "p1", label: "Acme", inactive: false },
      { key: "p2", label: "Zed", inactive: false },
      { key: UNSPECIFIED, label: UNSPECIFIED, inactive: false },
    ]);
  });
});

describe("radar1", () => {
  const initiatives = [
    init("1", { "initiative:status": "a" }),
    init("2", { "initiative:status": "b" }),
  ];

  it("stacks the measure per spoke and series, amounts summed in cents", () => {
    const rows = [
      row("cost", "1", 0.1),
      row("cost", "1", 0.2),
      row("cost", "2", 5, { category: "opex" }),
      row("budget", "1", 999),
    ];
    const d = radar1(
      rows,
      initiatives,
      catalogue(),
      "initiative:status",
      "cost",
      "category",
      "total",
      null,
    );
    expect(keys(d.spokes)).toEqual(["a", "b"]);
    expect(d.series).toEqual([
      { key: "opex", label: "OPEX", values: [0, 5] },
      { key: "capex", label: "CAPEX", values: [0.3, 0] },
    ]);
    expect(d.max).toBe(5.3);
  });

  it("series are ordered by the radar 1 measure total", () => {
    const rows = [
      row("cost", "1", 1, { category: "capex" }),
      row("cost", "2", 9, { category: "opex" }),
    ];
    const d = radar1(
      rows,
      initiatives,
      catalogue(),
      "initiative:status",
      "cost",
      "category",
      "total",
      null,
    );
    expect(keys(d.series)).toEqual(["opex", "capex"]);
  });

  it("more than 6 series fold into Other", () => {
    const sf = sel("budget:t", "budget", opts("s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"));
    const rows = ["s1", "s2", "s3", "s4", "s5", "s6", "s7", "s8"].map((s, i) =>
      row("budget", "1", 10 - i, { fields: { "budget:t": s } }),
    );
    const d = radar1(
      rows,
      initiatives,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "budget",
      "budget:t",
      "total",
      null,
    );
    expect(keys(d.series)).toEqual(["s1", "s2", "s3", "s4", "s5", "s6", OTHER]);
    // s7 + s8 = 4 + 3
    expect(d.series[6].values).toEqual([7, 0]);
  });

  it("a key missing from row.fields reads Unspecified, like null", () => {
    const sf = sel("budget:t", "budget", opts("s1"));
    const rows = [
      row("cost", "1", 2, { fields: { "budget:t": null } }),
      row("cost", "1", 3),
      row("cost", "1", 4, { fields: { "budget:t": "s1" } }),
    ];
    const d = radar1(
      rows,
      initiatives,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "cost",
      "budget:t",
      "total",
      null,
    );
    expect(d.series).toEqual([
      { key: UNSPECIFIED, label: UNSPECIFIED, values: [5, 0] },
      { key: "s1", label: "S1", values: [4, 0] },
    ]);
  });

  it("a cost_item series puts budget lines in Unspecified", () => {
    const sf = sel("cost_item:v", "cost_item", opts("v1"));
    const rows = [row("budget", "1", 4), row("cost", "1", 6, { fields: { "cost_item:v": "v1" } })];
    const d = radar1(
      rows,
      initiatives,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "initiatives",
      "cost_item:v",
      "total",
      null,
    );
    expect(d.series).toEqual([
      { key: "v1", label: "V1", values: [1, 0] },
      { key: UNSPECIFIED, label: UNSPECIFIED, values: [1, 0] },
    ]);
  });

  it("number of initiatives counts an initiative once per spoke and per series where it has a line", () => {
    const rows = [
      row("cost", "1", 1),
      row("cost", "1", 1),
      row("budget", "1", 1, { category: "opex" }),
      row("cost", "2", 1),
    ];
    const d = radar1(
      rows,
      initiatives,
      catalogue(),
      "initiative:status",
      "initiatives",
      "category",
      "total",
      null,
    );
    expect(d.series).toEqual([
      { key: "capex", label: "CAPEX", values: [1, 1] },
      { key: "opex", label: "OPEX", values: [1, 0] },
    ]);
    expect(d.max).toBe(3);
  });

  it("provider spoke uses the budget line's own provider and the cost line's effective provider", () => {
    const rows = [
      row("budget", "1", 100, {
        parent_provider_id: "p1",
        parent_provider_name: "Acme",
        provider_id: "px",
      }),
      row("cost", "1", 30, { provider_id: "p2", provider_name: "Zed", parent_provider_id: "p1" }),
      row("cost", "1", 20, { provider_id: "p1", provider_name: "Acme" }),
    ];
    const pc = catalogue([sel("provider", "provider")]);
    const b = radar1(rows, initiatives, pc, "provider", "budget", "category", "total", null);
    expect(b.spokes.map((s) => s.label)).toEqual(["Acme", "Zed"]);
    expect(b.series[0].values).toEqual([100, 0]);
    const c = radar1(rows, initiatives, pc, "provider", "cost", "category", "total", null);
    expect(c.series[0].values).toEqual([20, 30]);
    expect(c.max).toBe(50);
  });

  it("organization spoke uses the initiative's organization", () => {
    const inits = [
      init("1", {}, { organization_id: "o1", organization_name: "Org One" }),
      init("2"),
    ];
    const rows = [row("cost", "1", 7), row("cost", "2", 3)];
    const d = radar1(
      rows,
      inits,
      catalogue([sel("organization", "organization")]),
      "organization",
      "cost",
      "category",
      "total",
      null,
    );
    expect(d.spokes.map((s) => s.label)).toEqual(["Org One", UNSPECIFIED]);
    expect(d.series[0].values).toEqual([7, 3]);
  });

  it("stacked spoke totals and scale total vs subtotal follow the visible series", () => {
    const rows = [
      row("cost", "1", 10, { category: "capex" }),
      row("cost", "1", 4, { category: "opex" }),
      row("cost", "2", 6, { category: "opex" }),
    ];
    const args = [rows, initiatives, catalogue(), "initiative:status", "cost", "category"] as const;
    const all = radar1(...args, "total", null);
    expect(all.max).toBe(20);
    expect(radar1(...args, "subtotal", null).max).toBe(14);
    const onlyOpex = radar1(...args, "total", new Set(["opex"]));
    expect(onlyOpex.max).toBe(10);
    expect(onlyOpex.minMax.max?.value).toBe(6);
    expect(radar1(...args, "subtotal", new Set(["opex"])).max).toBe(6);
    expect(radar1(...args, "total", new Set()).max).toBe(0);
  });

  it("falls back to the first spoke field and to Category for unknown keys", () => {
    const rows = [row("cost", "1", 5)];
    const d = radar1(rows, initiatives, catalogue(), "nope", "cost", "nope", "total", null);
    expect(keys(d.spokes)).toEqual(["a", "b"]);
    expect(keys(d.series)).toEqual(["capex"]);
  });

  it("fallback is true with fewer than 3 spokes, counting Unspecified only when it has a value", () => {
    const rows = [row("cost", "1", 5), row("cost", "2", 5), row("budget", "3", 5)];
    const inits = [
      init("1", { "initiative:two": "a" }),
      init("2", { "initiative:two": "b" }),
      init("3", { "initiative:two": null }),
    ];
    const two = sel("initiative:two", "initiative", opts("a", "b"));
    const withUnspec = radar1(
      rows,
      [init("1", { "initiative:two": "a" }), init("2", { "initiative:two": "b" }), init("3")],
      catalogue([two]),
      "initiative:two",
      "cost",
      "category",
      "total",
      null,
    );
    expect(keys(withUnspec.spokes)).toEqual(["a", "b", UNSPECIFIED]);
    expect(withUnspec.fallback).toBe(true);
    const valued = radar1(
      [...rows, row("cost", "3", 1)],
      inits,
      catalogue([two]),
      "initiative:two",
      "cost",
      "category",
      "total",
      null,
    );
    expect(valued.fallback).toBe(false);
  });

  it("measure budget offers budget fields and category only", () => {
    const b = sel("budget:x", "budget");
    const c = sel("cost_item:y", "cost_item");
    const cat = catalogue([STATUS], [b, c, CAT]);
    expect(keys(seriesFieldsFor("budget", cat))).toEqual(["budget:x", "category"]);
    expect(keys(seriesFieldsFor("cost", cat))).toEqual(["budget:x", "cost_item:y", "category"]);
    expect(keys(seriesFieldsFor("initiatives", cat))).toEqual([
      "budget:x",
      "cost_item:y",
      "category",
    ]);
  });
});

describe("radar2", () => {
  const ORG = { ...sel("organization", "organization"), options: [] as RadarOption[] };
  const spokes = [STATUS, ORG];
  const initiatives = [
    init("1", { "initiative:status": "a" }, { organization_id: "o1", organization_name: "Org 1" }),
    init("2", { "initiative:status": "b" }, { organization_id: "o1", organization_name: "Org 1" }),
    init("3", { "initiative:status": "b" }, { organization_id: "o2", organization_name: "Org 2" }),
  ];
  const rows = [
    row("cost", "1", 40),
    row("cost", "2", 20),
    row("cost", "3", 5),
    row("budget", "1", 100),
  ];
  const run = (series: string, extra: Partial<{ measure: "cost" | "budget" | "initiatives"; scale: "total" | "subtotal"; visible: Set<string> | null; rs: BuildCostRow[] }> = {}) =>
    radar2(
      extra.rs ?? rows,
      initiatives,
      catalogue(spokes),
      "initiative:status",
      extra.measure ?? "cost",
      series,
      extra.scale ?? "total",
      extra.visible ?? null,
    );

  it("stacks one series per value of a spoke field, over the same spokes as Radar 1", () => {
    const d = run("organization");
    expect(keys(d.spokes)).toEqual(["a", "b"]);
    expect(keys(d.series)).toEqual(["o1", "o2"]);
    expect(d.series.map((s) => s.values)).toEqual([
      [40, 20],
      [0, 5],
    ]);
    expect(d.max).toBe(65);
  });

  it("is Radar 1's maths: the same spokes, series and members as radar1 for a shared field", () => {
    const cat = catalogue(spokes, [ORG]);
    const one = radar1(rows, initiatives, cat, "initiative:status", "cost", "organization", "total", null);
    expect(run("organization")).toEqual(one);
  });

  it("a series is a spoke field, never one of the series fields", () => {
    const d = radar2(rows, initiatives, catalogue(spokes, [CAT]), "initiative:status", "cost", "organization", "total", null);
    expect(keys(d.series)).toEqual(["o1", "o2"]);
  });

  it("folds series beyond six into Other and honours the visible set", () => {
    const many = Array.from({ length: 8 }, (_, i) => init(`m${i}`, { "initiative:status": "a" }, { organization_id: `g${i}`, organization_name: `G${i}` }));
    const rs = many.map((i, k) => row("cost", i.id, 100 - k));
    const d = radar2(rs, many, catalogue(spokes), "initiative:status", "cost", "organization", "total", null);
    expect(d.series).toHaveLength(7);
    expect(d.series[6].key).toBe(OTHER);
    const hidden = radar2(rs, many, catalogue(spokes), "initiative:status", "cost", "organization", "total", new Set([OTHER]));
    expect(hidden.max).toBe(hidden.series[6].values[0]);
  });

  it("an unknown series field falls back to the first spoke field", () => {
    expect(keys(run("ghost").series)).toEqual(keys(run("initiative:status").series));
  });

  it("an initiative-level series names the initiatives behind a spoke and a series", () => {
    const d = run("organization");
    const b = keys(d.spokes).indexOf("b");
    expect([...radarMembers(d, { spoke: b })].sort()).toEqual(["2", "3"]);
    expect([...radarMembers(d, { series: "o2" })]).toEqual(["3"]);
  });
});

describe("minMax", () => {
  const spokes = ["a", "b", "c", "d"].map((key) => ({ key, label: key, inactive: false }));

  it("reads spokes above zero; spread is max over min", () => {
    const m = minMax(spokes, [4, 0, 12, -3]);
    expect(m.min).toEqual({ spoke: spokes[0], value: 4 });
    expect(m.max).toEqual({ spoke: spokes[2], value: 12 });
    expect(m.spread).toBe(3);
  });

  it("spread is null when no spoke is above zero, with no NaN or Infinity", () => {
    const m = minMax(spokes, [0, 0, 0, 0]);
    expect(m).toEqual({ min: null, max: null, spread: null });
    const inits = [
      init("1", { "initiative:status": "a" }),
      init("2", { "initiative:status": "b" }),
    ];
    const d = radar1(
      [row("cost", "1", 0), row("cost", "2", 0)],
      inits,
      catalogue(),
      "initiative:status",
      "cost",
      "category",
      "total",
      null,
    );
    expect(d.series).toEqual([{ key: "capex", label: "CAPEX", values: [0, 0] }]);
    expect(d.max).toBe(0);
    expect(d.minMax).toEqual({ min: null, max: null, spread: null });
  });

  it("radar data lists the zero and negative spokes", () => {
    const three = sel("initiative:three", "initiative", opts("a", "b", "c"));
    const inits = [init("1", { "initiative:three": "a" }), init("2", { "initiative:three": "b" })];
    const d = radar1(
      [row("cost", "1", 5), row("cost", "2", -2)],
      inits,
      catalogue([three]),
      "initiative:three",
      "cost",
      "category",
      "total",
      null,
    );
    expect(keys(d.zeroSpokes)).toEqual(["b", "c"]);
  });
});

describe("radar model review fixes", () => {
  const two = [init("1", { "initiative:status": "a" }), init("2", { "initiative:status": "b" })];
  const cost = (rows: BuildCostRow[], extra: RadarCatalogue = catalogue()) =>
    radar1(rows, two, extra, "initiative:status", "cost", "category", "total", null);

  it("hiding the series that carries Unspecified keeps fallback false", () => {
    const inits = [...two, init("3", { "initiative:status": null })];
    const rows = [
      row("cost", "1", 5),
      row("cost", "2", 5),
      row("cost", "3", 4, { category: "opex" }),
    ];
    const d = radar1(
      rows,
      inits,
      catalogue(),
      "initiative:status",
      "cost",
      "category",
      "total",
      new Set(["capex"]),
    );
    expect(keys(d.spokes)).toEqual(["a", "b", UNSPECIFIED]);
    expect(d.fallback).toBe(false);
    expect(keys(d.zeroSpokes)).toEqual([UNSPECIFIED]);
  });

  it("a row whose spoke is not listed is skipped, not added to the first spoke", () => {
    const rows = [row("cost", "1", 5), row("cost", "ghost", 7)];
    expect(cost(rows).series[0].values).toEqual([5, 0]);
  });

  it("a negative spoke never makes the Total smaller than a spoke", () => {
    const rows = [row("cost", "1", 10), row("cost", "2", -4)];
    expect(cost(rows).max).toBe(10);
  });

  it("top 12 spokes tie on one initiative each: label order keeps o00 to o11", () => {
    const ids = Array.from({ length: 14 }, (_, i) => `o${String(i).padStart(2, "0")}`);
    const field = sel("initiative:big", "initiative", opts(...[...ids].reverse()));
    const spokes = spokesFor(
      field,
      [],
      ids.map((id) => init(id, { "initiative:big": id })),
    );
    expect(keys(spokes)).toEqual([...ids.slice(0, 12).reverse(), OTHER]);
  });

  it("an option-less field lists the spoke with most initiatives first", () => {
    const rows = [
      row("cost", "1", 1, { provider_id: "pa", provider_name: "Acme" }),
      row("cost", "1", 1, { provider_id: "pz", provider_name: "Zed" }),
      row("cost", "2", 1, { provider_id: "pz", provider_name: "Zed" }),
    ];
    const spokes = spokesFor(sel("provider", "provider"), rows, two);
    expect(spokes.map((s) => s.label)).toEqual(["Zed", "Acme"]);
  });

  it("series with equal totals are ordered by label", () => {
    const sf = sel("budget:t", "budget", opts("z", "a"));
    const rows = [
      row("cost", "1", 5, { fields: { "budget:t": "z" } }),
      row("cost", "1", 5, { fields: { "budget:t": "a" } }),
    ];
    const d = radar1(
      rows,
      two,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "cost",
      "budget:t",
      "total",
      null,
    );
    expect(keys(d.series)).toEqual(["a", "z"]);
  });

  it("a series field not offered for the measure reads Category", () => {
    const cf = sel("cost_item:v", "cost_item", opts("v1"));
    const d = radar1(
      [row("budget", "1", 4)],
      two,
      catalogue([STATUS], [cf, CAT]),
      "initiative:status",
      "budget",
      "cost_item:v",
      "total",
      null,
    );
    expect(keys(d.series)).toEqual(["capex"]);
  });

  it("a skipped row does not count in the series ranking or Other", () => {
    const sf = sel("budget:t", "budget", opts("s1", "s2", "s3", "s4", "s5", "s6", "s7"));
    const rows = [
      ...["s1", "s2", "s3", "s4", "s5", "s6", "s7"].map((s, i) =>
        row("budget", "1", 10 - i, { fields: { "budget:t": s } }),
      ),
      row("budget", "ghost", 1000, { fields: { "budget:t": "s7" } }),
    ];
    const d = radar1(
      rows,
      two,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "budget",
      "budget:t",
      "total",
      null,
    );
    expect(d.series.map((s) => s.key)).toEqual(["s1", "s2", "s3", "s4", "s5", "s6", OTHER]);
    expect(d.max).toBe(49);
  });
});

describe("radar model survivor hardening", () => {
  const two = [init("1", { "initiative:status": "a" }), init("2", { "initiative:status": "b" })];
  const EMPTY = {
    spokes: [],
    series: [],
    max: 0,
    minMax: { min: null, max: null, spread: null },
    fallback: true,
    zeroSpokes: [],
    members: new Map(),
  };

  it("minMax keeps the first spoke on a tie, for the smallest and the largest", () => {
    const spokes = ["a", "b", "c", "d"].map((key) => ({ key, label: key, inactive: false }));
    const m = minMax(spokes, [5, 5, 9, 9]);
    expect(m.min?.spoke.key).toBe("a");
    expect(m.max?.spoke.key).toBe("c");
    expect(m.spread).toBe(1.8);
  });

  it("a spoke with no value still counts as a spoke for the fallback", () => {
    const three = sel("initiative:three", "initiative", opts("a", "b", "c"));
    const inits = [init("1", { "initiative:three": "a" }), init("2", { "initiative:three": "b" })];
    const d = radar1(
      [row("cost", "1", 5), row("cost", "2", 2)],
      inits,
      catalogue([three]),
      "initiative:three",
      "cost",
      "category",
      "total",
      null,
    );
    expect(keys(d.zeroSpokes)).toEqual(["c"]);
    expect(d.fallback).toBe(false);
  });

  it("no spoke field, or no series field, gives the empty radar", () => {
    const rows = [row("cost", "1", 5)];
    const args = ["initiative:status", "cost", "category", "total", null] as const;
    expect(radar1(rows, two, catalogue([]), ...args)).toEqual(EMPTY);
    expect(radar1(rows, two, catalogue([STATUS], []), ...args)).toEqual(EMPTY);
    expect(
      radar2(rows, two, catalogue([]), "initiative:status", "cost", "initiative:status", "total", null),
    ).toEqual(EMPTY);
  });

  it("an organization spoke skips a row whose initiative is unknown", () => {
    const inits = [init("1", {}, { organization_id: "o1", organization_name: "Org One" })];
    const d = radar1(
      [row("cost", "1", 7), row("cost", "ghost", 3)],
      inits,
      catalogue([sel("organization", "organization")]),
      "organization",
      "cost",
      "category",
      "total",
      null,
    );
    expect(keys(d.spokes)).toEqual(["o1"]);
    expect(d.series[0].values).toEqual([7]);
  });

  it.each([
    ["category", "category"],
    ["cost_item:v", "cost_item"],
    ["budget:x", "budget"],
  ] as const)("a %s spoke field has nothing to read from an initiative: Unspecified", (key, source) => {
    expect(keys(spokesFor(sel(key, source), [], [init("1")]))).toEqual([UNSPECIFIED]);
  });

  it("an empty string id reads Unspecified, not a series of its own", () => {
    const sf = sel("budget:t", "budget");
    const rows = [row("cost", "1", 2, { fields: { "budget:t": "" } })];
    const d = radar1(
      rows,
      two,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "cost",
      "budget:t",
      "total",
      null,
    );
    expect(d.series).toEqual([{ key: UNSPECIFIED, label: UNSPECIFIED, values: [2, 0] }]);
  });

  it("a budget line never takes a cost item value, even one that is present", () => {
    const sf = sel("cost_item:v", "cost_item", opts("v1"));
    const rows = [row("budget", "1", 4, { fields: { "cost_item:v": "v1" } })];
    const d = radar1(
      rows,
      two,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "initiatives",
      "cost_item:v",
      "total",
      null,
    );
    expect(d.series).toEqual([{ key: UNSPECIFIED, label: UNSPECIFIED, values: [1, 0] }]);
  });

  it.each([
    ["unspecified first", ["__none__", "z"]],
    ["unspecified last", ["z", "__none__"]],
  ])("on equal totals Unspecified comes last whatever the label (%s)", (_name, order) => {
    const sf = sel("budget:t", "budget", opts("z"));
    const rows = order.map((v) =>
      row("cost", "1", 5, { fields: v === "z" ? { "budget:t": "z" } : {} }),
    );
    const d = radar1(
      rows,
      two,
      catalogue([STATUS], [CAT, sf]),
      "initiative:status",
      "cost",
      "budget:t",
      "total",
      null,
    );
    expect(keys(d.series)).toEqual(["z", UNSPECIFIED]);
  });
});

describe("radarMembers", () => {
  const initiatives = [
    init("1", { "initiative:status": "a" }),
    init("2", { "initiative:status": "b" }),
    init("3", { "initiative:status": "a" }),
  ];
  const rows = [
    row("cost", "1", 5, { category: "capex" }),
    row("cost", "2", 5, { category: "opex" }),
    row("cost", "3", 5, { category: "opex" }),
    row("budget", "1", 9),
  ];
  const run = () =>
    radar1(rows, initiatives, catalogue(), "initiative:status", "cost", "category", "total", null);
  const ids = (s: Set<string>) => [...s].sort();

  it("radar 1 names the initiatives behind a spoke, a series and a single bar", () => {
    const d = run();
    const a = keys(d.spokes).indexOf("a");
    expect(ids(radarMembers(d, { spoke: a }))).toEqual(["1", "3"]);
    expect(ids(radarMembers(d, { series: "opex" }))).toEqual(["2", "3"]);
    expect(ids(radarMembers(d, { spoke: a, series: "opex" }))).toEqual(["3"]);
  });

  it("only rows of the measure make up the members", () => {
    const d = radar1(rows, initiatives, catalogue(), "initiative:status", "budget", "category", "total", null);
    expect(ids(radarMembers(d, { series: "capex" }))).toEqual(["1"]);
  });

  it("an unknown spoke or series has no members", () => {
    expect(radarMembers(run(), { series: "nope" }).size).toBe(0);
    expect(radarMembers(run(), { spoke: 99 }).size).toBe(0);
  });
});

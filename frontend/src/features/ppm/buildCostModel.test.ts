import { describe, expect, it } from "vitest";
import type { BuildCostInitiative, BuildCostResponse, BuildCostRow } from "@/types";
import {
  buildCostTotals,
  cumulativeByMonth,
  donutSlices,
  inScope,
  OTHER,
  perInitiative,
  providerColors,
  providerShares,
  toCents,
  UNSPECIFIED,
  undatedTotal,
} from "./buildCostModel";

let seq = 0;
function row(over: Partial<BuildCostRow>): BuildCostRow {
  seq += 1;
  return {
    id: `r${seq}`,
    kind: "cost",
    initiative_id: "i1",
    category: "capex",
    amount: 0,
    fiscal_year: null,
    date: "2026-03-01",
    parent_provider_id: null,
    parent_provider_name: null,
    provider_id: null,
    provider_name: null,
    ...over,
  };
}

function ini(id: string, over: Partial<BuildCostInitiative> = {}): BuildCostInitiative {
  return {
    id,
    name: `Name ${id}`,
    group_id: null,
    group_name: null,
    lifetime_budget: 0,
    lifetime_cost: 0,
    undated_cost: 0,
    completion: null,
    ...over,
  };
}

function prov(id: string, amount: number, parent?: string): Partial<BuildCostRow> {
  return {
    amount,
    provider_id: id,
    provider_name: `P ${id}`,
    parent_provider_id: parent ?? id,
    parent_provider_name: `P ${parent ?? id}`,
  };
}

describe("buildCostTotals", () => {
  it("totals add budget, cost and invoiced of the in-scope rows", () => {
    const rows = [
      row({ kind: "budget", amount: 100, date: null, fiscal_year: 2026 }),
      row({ kind: "cost", amount: 60 }),
      row({ kind: "invoice", amount: 40 }),
      row({ kind: "cost", amount: 10, initiative_id: "i2" }),
    ];
    const t = buildCostTotals(rows, [ini("i1"), ini("i2")]);
    expect(t).toMatchObject({
      initiatives: 2,
      budget: 100,
      cost: 70,
      invoiced: 40,
      budgetUsed: 0.7,
      remainingBudget: 30,
      remainingToInvoice: 30,
      overInvoiced: 0,
      overBudget: 1,
    });
  });

  it("budget used is null with a zero budget and that initiative counts as over budget", () => {
    const t = buildCostTotals([row({ kind: "cost", amount: 5 })], [ini("i1")]);
    expect(t.budgetUsed).toBeNull();
    expect(t.overBudget).toBe(1);
    expect(t.remainingBudget).toBe(-5);
  });

  it("still to invoice is clamped at 0 and over-invoiced carries the excess", () => {
    const t = buildCostTotals(
      [row({ kind: "cost", amount: 10 }), row({ kind: "invoice", amount: 25 })],
      [ini("i1")],
    );
    expect(t.remainingToInvoice).toBe(0);
    expect(t.overInvoiced).toBe(15);
  });

  it("an invoice dated in the year counts though its cost line has no row", () => {
    const t = buildCostTotals([row({ kind: "invoice", amount: 12 })], [ini("i1")]);
    expect(t.invoiced).toBe(12);
    expect(t.cost).toBe(0);
    expect(t.overInvoiced).toBe(12);
  });

  it("a credit note nets the totals", () => {
    const t = buildCostTotals(
      [
        row({ kind: "cost", amount: 100 }),
        row({ kind: "cost", amount: -30 }),
        row({ kind: "invoice", amount: 50 }),
        row({ kind: "invoice", amount: -10 }),
      ],
      [ini("i1")],
    );
    expect(t.cost).toBe(70);
    expect(t.invoiced).toBe(40);
  });
});

describe("providerShares", () => {
  it("provider shares keep 6 Providers then Other then Unspecified and sum to the net cost", () => {
    const rows = [
      ...Array.from({ length: 8 }, (_, i) => row(prov(`p${i}`, 100 - i))),
      row({ amount: 7 }),
      row({ kind: "invoice", amount: 999, ...prov("p0", 999) }),
    ];
    const shares = providerShares(rows, "effective");
    expect(shares.map((s) => s.key)).toEqual([
      "p0",
      "p1",
      "p2",
      "p3",
      "p4",
      "p5",
      OTHER,
      UNSPECIFIED,
    ]);
    expect(shares.find((s) => s.key === OTHER)?.value).toBe(94 + 93);
    const total = rows.filter((r) => r.kind === "cost").reduce((s, r) => s + r.amount, 0);
    expect(shares.reduce((s, x) => s + x.value, 0)).toBe(total);
  });

  it("parent shares put a cost with no budget Provider under Unspecified", () => {
    const rows = [
      row({ amount: 10, provider_id: "c", provider_name: "C" }),
      row({ amount: 5, ...prov("c", 5, "p") }),
    ];
    const parent = providerShares(rows, "parent");
    expect(parent).toEqual([
      { key: "p", name: "P p", value: 5 },
      { key: UNSPECIFIED, name: null, value: 10 },
    ]);
    const eff = providerShares(rows, "effective");
    expect(eff).toEqual([{ key: "c", name: expect.any(String), value: 15 }]);
  });
});

describe("donutSlices", () => {
  it("donut slices leave out a net of zero or below", () => {
    const { shown, leftOut } = donutSlices([{ value: 5 }, { value: 0 }, { value: -3 }]);
    expect(shown).toEqual([{ value: 5 }]);
    expect(leftOut).toEqual([{ value: 0 }, { value: -3 }]);
  });
});

describe("providerColors", () => {
  const palette = {
    categorical: ["c0", "c1", "c2"] as const,
    other: "grey-o",
    unspecified: "grey-u",
  };

  it("a Provider has the same colour by parent and by effective", () => {
    const rows = [row(prov("a", 10, "pa")), row(prov("b", 20, "pb"))];
    const colors = providerColors(rows, palette);
    expect(colors.b).toBe("c0");
    expect(colors.a).toBe("c1");
    expect(colors.pa).toBe("c2");
    expect(colors.pb).toBe("c0");
    expect(Object.keys(colors).sort()).toEqual(["a", "b", "pa", "pb", OTHER, UNSPECIFIED].sort());
  });

  it("colours repeat in rank order past the palette and Other and Unspecified stay grey", () => {
    const rows = Array.from({ length: 5 }, (_, i) => row(prov(`p${i}`, 50 - i)));
    const colors = providerColors(rows, palette);
    expect(colors.p0).toBe("c0");
    expect(colors.p1).toBe("c1");
    expect(colors.p2).toBe("c2");
    expect(colors.p3).toBe("c0");
    expect(colors.p4).toBe("c1");
    expect(colors[OTHER]).toBe("grey-o");
    expect(colors[UNSPECIFIED]).toBe("grey-u");
  });
});

describe("perInitiative", () => {
  const inis = Array.from({ length: 12 }, (_, i) =>
    ini(`i${i}`, { group_id: i < 11 ? `g${i}` : null, group_name: i < 11 ? `G${i}` : null }),
  );
  const rows = inis.flatMap((x, i) => [
    row({ initiative_id: x.id, kind: "cost", amount: 100 - i }),
    row({ initiative_id: x.id, kind: "budget", amount: 10, date: null }),
    row({ initiative_id: x.id, kind: "invoice", amount: 1 }),
  ]);

  it("per initiative keeps the top 10 by cost", () => {
    const out = perInitiative(rows, inis, false);
    expect(out).toHaveLength(10);
    expect(out[0]).toEqual({ key: "i0", name: "Name i0", budget: 10, cost: 100, invoiced: 1 });
    expect(out[9].key).toBe("i9");
  });

  it("grouped, the top 10 groups and an Other entry sum to the total", () => {
    const out = perInitiative(rows, inis, true);
    expect(out).toHaveLength(11);
    expect(out[0].name).toBe("G0");
    expect(out[10].key).toBe(OTHER);
    const total = rows.filter((r) => r.kind === "cost").reduce((s, r) => s + r.amount, 0);
    expect(out.reduce((s, x) => s + x.cost, 0)).toBe(total);
    expect(out.reduce((s, x) => s + x.budget, 0)).toBe(120);
    const ungrouped = perInitiative(rows.slice(-3), [inis[11]], true);
    expect(ungrouped).toEqual([
      { key: UNSPECIFIED, name: null, budget: 10, cost: 89, invoiced: 1 },
    ]);
  });
});

describe("cumulativeByMonth", () => {
  it("cumulative months start at the fiscal start month", () => {
    const out = cumulativeByMonth(
      [
        row({ kind: "cost", amount: 10, date: "2026-10-10" }),
        row({ kind: "cost", amount: 5, date: "2026-09-15" }),
        row({ kind: "invoice", amount: 7, date: "2026-11-02" }),
        row({ kind: "budget", amount: 99, date: null }),
      ],
      10,
    );
    expect(out.cost).toEqual([10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 15]);
    expect(out.invoiced).toEqual([0, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7]);
  });
});

describe("scope", () => {
  const data = {
    initiatives: [ini("i1", { undated_cost: 4 }), ini("i2", { undated_cost: 6 }), ini("i3")],
    rows: [row({ initiative_id: "i1" }), row({ initiative_id: "i2" })],
  } as BuildCostResponse;

  it("the scope drops the rows and initiatives outside the closure", () => {
    const out = inScope(data, new Set(["i1"]));
    expect(out.rows.map((r) => r.initiative_id)).toEqual(["i1"]);
    expect(out.initiatives.map((i) => i.id)).toEqual(["i1"]);
    expect(inScope(data, null).rows).toHaveLength(2);
  });

  it("all initiatives keep in-scope entries without a row in the year", () => {
    const out = inScope(data, new Set(["i1", "i3"]));
    expect(out.allInitiatives.map((i) => i.id)).toEqual(["i1", "i3"]);
    expect(out.initiatives.map((i) => i.id)).toEqual(["i1"]);
  });

  it("undated total sums the in-scope map", () => {
    expect(undatedTotal(inScope(data, new Set(["i1", "i2"])).allInitiatives)).toBe(10);
    expect(undatedTotal(inScope(data, new Set(["i2"])).allInitiatives)).toBe(6);
  });
});

describe("tie-breaks and fiscal start months", () => {
  it("equal Provider values rank by key", () => {
    const rows = [row(prov("b", 5)), row(prov("a", 5))];
    expect(providerShares(rows, "effective").map((s) => s.key)).toEqual(["a", "b"]);
  });

  it("equal effective cost ranks colours by id", () => {
    const rows = [row(prov("b", 5)), row(prov("a", 5))];
    const colors = providerColors(rows, {
      categorical: ["c0", "c1"],
      other: "o",
      unspecified: "u",
    });
    expect(colors.a).toBe("c0");
    expect(colors.b).toBe("c1");
  });

  it("equal initiative cost ranks by key", () => {
    const rows = [row({ initiative_id: "y", amount: 5 }), row({ initiative_id: "x", amount: 5 })];
    expect(perInitiative(rows, [ini("y"), ini("x")], false).map((b) => b.key)).toEqual(["x", "y"]);
  });

  it("start month 1 puts Jan at 0 and Dec at 11", () => {
    const out = cumulativeByMonth(
      [row({ amount: 1, date: "2026-01-05" }), row({ amount: 2, date: "2026-12-05" })],
      1,
    );
    expect(out.cost).toEqual([1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3]);
  });

  it("start month 12 puts Dec at 0 and Nov at 11", () => {
    const out = cumulativeByMonth(
      [row({ amount: 1, date: "2026-12-05" }), row({ amount: 2, date: "2026-11-05" })],
      12,
    );
    expect(out.cost).toEqual([1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3]);
  });
});

describe("ordering and edge cases", () => {
  it("toCents never returns a negative zero", () => {
    expect(Object.is(toCents(-0.001), 0)).toBe(true);
    expect(Object.is(toCents(-0), 0)).toBe(true);
  });

  it("inScope tolerates a response without an initiatives list", () => {
    const out = inScope({ rows: [row({})] } as BuildCostResponse, null);
    expect(out.allInitiatives).toEqual([]);
    expect(out.initiatives).toEqual([]);
  });

  it("several cost lines without a Provider add up under Unspecified", () => {
    const shares = providerShares([row({ amount: 10 }), row({ amount: 5 })], "effective");
    expect(shares).toEqual([{ key: UNSPECIFIED, name: null, value: 15 }]);
  });

  it.each([
    ["a first", ["a", "b", "c"]],
    ["b first", ["b", "c", "a"]],
    ["c first", ["c", "b", "a"]],
  ])("equal values rank by key whatever the input order (%s)", (_, order) => {
    const rows = order.map((id) => row(prov(id, 5)));
    expect(providerShares(rows, "effective").map((s) => s.key)).toEqual(["a", "b", "c"]);
    const bars = order.map((id) => row({ initiative_id: id, amount: 5 }));
    expect(
      perInitiative(bars, order.map((id) => ini(id)), false).map((b) => b.key),
    ).toEqual(["a", "b", "c"]);
  });

  it("Other and Unspecified keep their grey however many Providers there are", () => {
    const rows = [
      ...Array.from({ length: 8 }, (_, i) => row(prov(`p${i}`, 100 - i))),
      row({ amount: 3 }),
    ];
    const colors = providerColors(rows, {
      categorical: ["c0", "c1", "c2"],
      other: "grey-o",
      unspecified: "grey-u",
    });
    expect(colors[OTHER]).toBe("grey-o");
    expect(colors[UNSPECIFIED]).toBe("grey-u");
    expect(colors.p0).toBe("c0");
    expect(colors.p1).toBe("c1");
  });

  it("only cost lines with a Provider rank the colours", () => {
    const rows = [
      row(prov("a", 10)),
      row(prov("b", 20)),
      row({ kind: "invoice", ...prov("a", 1000) }),
      row({ kind: "budget", ...prov("a", 1000), date: null }),
    ];
    const colors = providerColors(rows, { categorical: ["c0", "c1"], other: "o", unspecified: "u" });
    expect(colors.b).toBe("c0");
    expect(colors.a).toBe("c1");
  });

  it("a row of an initiative that is not listed is ignored", () => {
    const rows = [
      row({ initiative_id: "i1", amount: 5 }),
      row({ initiative_id: "ghost", amount: 99 }),
    ];
    expect(perInitiative(rows, [ini("i1")], false)).toEqual([
      { key: "i1", name: "Name i1", budget: 0, cost: 5, invoiced: 0 },
    ]);
  });

  it("the Other group carries the invoiced amount of the groups left out", () => {
    const inis = Array.from({ length: 12 }, (_, i) => ini(`i${i}`, { group_id: `g${i}` }));
    const rows = inis.flatMap((x, i) => [
      row({ initiative_id: x.id, kind: "cost", amount: 100 - i }),
      row({ initiative_id: x.id, kind: "budget", amount: 10, date: null }),
      row({ initiative_id: x.id, kind: "invoice", amount: 1 }),
    ]);
    const other = perInitiative(rows, inis, true)[10];
    expect(other).toEqual({ key: OTHER, name: null, budget: 20, cost: 179, invoiced: 2 });
  });
});

describe("float drift", () => {
  it("cost equal to budget, built from 0.1 + 0.2, is not over budget", () => {
    const t = buildCostTotals(
      [
        row({ kind: "budget", amount: 0.3, date: null }),
        row({ kind: "cost", amount: 0.1 }),
        row({ kind: "cost", amount: 0.2 }),
      ],
      [ini("i1")],
    );
    expect(t.overBudget).toBe(0);
    expect(t.cost).toBe(0.3);
    expect(t.remainingBudget).toBe(0);
  });

  it("still to invoice and over-invoiced carry no float residue", () => {
    const t = buildCostTotals(
      [
        row({ kind: "cost", amount: 0.1 }),
        row({ kind: "cost", amount: 0.2 }),
        row({ kind: "invoice", amount: 0.3 }),
      ],
      [ini("i1")],
    );
    expect(t.remainingToInvoice).toBe(0);
    expect(t.overInvoiced).toBe(0);
  });

  it("a credit note netting to exactly 0 is left out of the donut", () => {
    const rows = [row(prov("a", 0.1)), row(prov("a", 0.2)), row(prov("a", -0.3))];
    const shares = providerShares(rows, "effective");
    expect(shares[0].value).toBe(0);
    expect(donutSlices(shares).shown).toEqual([]);
    expect(donutSlices(shares).leftOut).toHaveLength(1);
  });

  it("per initiative bars and the undated total are rounded to the cent", () => {
    const rows = [
      row({ kind: "cost", amount: 0.1 }),
      row({ kind: "cost", amount: 0.2 }),
      row({ kind: "budget", amount: 0.1, date: null }),
      row({ kind: "budget", amount: 0.2, date: null }),
      row({ kind: "invoice", amount: 0.1 }),
      row({ kind: "invoice", amount: 0.2 }),
    ];
    expect(perInitiative(rows, [ini("i1")], false)[0]).toMatchObject({
      budget: 0.3,
      cost: 0.3,
      invoiced: 0.3,
    });
    const undated = [ini("a", { undated_cost: 0.1 }), ini("b", { undated_cost: 0.2 })];
    expect(undatedTotal(undated)).toBe(0.3);
  });
});

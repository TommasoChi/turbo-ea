import { describe, expect, it } from "vitest";
import type { PmlReferenceDisplay, PpmFinancials, PpmRollupOut } from "@/types";
import {
  BAR_CAP,
  buildProviderCostModel,
  PARENT_SLICE_CAP,
  type ProviderCostRow,
  providerRowsFromFinancials,
  providerRowsFromRollup,
} from "./providerCostModel";

const ref = (id: string, name = id): PmlReferenceDisplay => ({ id, name, status: "ACTIVE" });
const HIDDEN: PmlReferenceDisplay = { status: "UNAVAILABLE" };
const row = (
  parent: PmlReferenceDisplay | null,
  provider: PmlReferenceDisplay | null,
  actual: number,
  invoiced = 0,
): ProviderCostRow => ({ parent, provider, actual, invoiced });

describe("rows", () => {
  const financials = {
    budget_lines: [{ id: "b1", provider: ref("P", "Parent") }],
    cost_items: [
      {
        id: "c1",
        budget_line_id: "b1",
        provider: ref("C", "Child"),
        actual: "10",
        total_invoiced: "4",
      },
      { id: "c2", budget_line_id: null, actual: "5" },
    ],
  } as unknown as PpmFinancials;

  it("rows from financials take the budget line's provider as parent", () => {
    expect(providerRowsFromFinancials(financials)[0]).toEqual({
      parent: ref("P", "Parent"),
      provider: ref("C", "Child"),
      actual: 10,
      invoiced: 4,
    });
  });

  it("a cost item without budget line has no parent", () => {
    expect(providerRowsFromFinancials(financials)[1]).toEqual({
      parent: null,
      provider: null,
      actual: 5,
      invoiced: 0,
    });
  });

  it("rows from the rollup", () => {
    const by = [row(ref("P"), ref("C"), 3, 1)];
    expect(providerRowsFromRollup({ by_provider: by } as unknown as PpmRollupOut)).toEqual(by);
    expect(providerRowsFromRollup({} as PpmRollupOut)).toEqual([]);
  });
});

describe("buildProviderCostModel", () => {
  it("an empty list gives an empty model with total 0", () => {
    expect(buildProviderCostModel([])).toEqual({
      parents: [],
      bars: [],
      segments: [],
      excludedParents: [],
      excludedBars: [],
      total: 0,
    });
  });

  it("seven parents fold the smallest into Other and keep Unspecified and hidden apart", () => {
    const rows = [1, 2, 3, 4, 5, 6, 7].map((n) => row(ref(`p${n}`), ref(`p${n}`), n * 10));
    rows.push(row(null, null, 5), row(HIDDEN, HIDDEN, 4));
    const { parents } = buildProviderCostModel(rows);
    expect(PARENT_SLICE_CAP).toBe(6);
    expect(parents.map((p) => p.key)).toEqual([
      "p7",
      "p6",
      "p5",
      "p4",
      "p3",
      "p2",
      "__other",
      "__unspecified",
      "__hidden",
    ]);
    expect(parents[6]).toMatchObject({ kind: "other", actual: 10 });
    expect(parents[7]).toMatchObject({ kind: "unspecified", actual: 5 });
    expect(parents[8]).toMatchObject({ kind: "hidden", actual: 4 });
    expect(parents[8].name).toBeUndefined();
  });

  it("eleven effective providers give ten bars and Other", () => {
    const rows = Array.from({ length: 11 }, (_, i) => row(ref("P"), ref(`c${i}`), 100 - i));
    const { bars } = buildProviderCostModel(rows);
    expect(BAR_CAP).toBe(10);
    expect(bars).toHaveLength(11);
    expect(bars[10]).toMatchObject({ key: "__other", kind: "other", actual: 90 });
    expect(bars[0]).toMatchObject({ key: "c0", name: "c0" });
  });

  it("a hidden child under a visible parent is a hidden bar whose segment keeps the visible parent", () => {
    const m = buildProviderCostModel([row(ref("P", "Parent"), HIDDEN, 7, 2)]);
    expect(m.bars).toEqual([{ key: "__hidden", kind: "hidden", actual: 7, invoiced: 2 }]);
    expect(m.segments).toEqual([{ barKey: "__hidden", parentKey: "P", actual: 7, invoiced: 2 }]);
  });

  it("providers with the same cost keep a name order, whatever the order of the rows", () => {
    const m = buildProviderCostModel([
      row(ref("z", "Zed"), ref("pz", "Zed"), 50),
      row(ref("a", "Alpha"), ref("pa", "Alpha"), 50),
    ]);
    expect(m.parents.map((p) => p.name)).toEqual(["Alpha", "Zed"]);
    expect(m.bars.map((b) => b.name)).toEqual(["Alpha", "Zed"]);
  });

  it("providers with the same cost are ordered by name, not by id, in either input order", () => {
    const x = row(ref("z", "Alpha"), ref("pz", "Alpha"), 50);
    const y = row(ref("b", "Yak"), ref("pb", "Yak"), 50);
    for (const rows of [[x, y], [y, x]]) {
      const m = buildProviderCostModel(rows);
      expect(m.parents.map((p) => p.name)).toEqual(["Alpha", "Yak"]);
      expect(m.bars.map((b) => b.name)).toEqual(["Alpha", "Yak"]);
    }
  });

  it("a hidden or unspecified group carries no name, even when the reference has one", () => {
    const m = buildProviderCostModel([
      row({ status: "UNAVAILABLE", name: "Secret" }, null, 5),
      row(null, { status: "UNAVAILABLE", name: "Secret" }, 3),
    ]);
    const named = [
      ["__unspecified", undefined],
      ["__hidden", undefined],
    ];
    expect(m.parents.map((p) => [p.key, p.name])).toEqual(named);
    expect(m.bars.map((b) => [b.key, b.name])).toEqual(named);
  });

  it("Other adds up the invoiced amount of every Provider it folds", () => {
    const rows = Array.from({ length: 12 }, (_, i) => row(ref("P"), ref(`c${i}`), 100 - i, i + 1));
    const { bars } = buildProviderCostModel(rows);
    expect(bars[10]).toMatchObject({ key: "__other", actual: 90 + 89, invoiced: 11 + 12 });
  });

  it("a group with net cost <= 0 is excluded and listed", () => {
    const m = buildProviderCostModel([
      row(ref("A", "Alpha"), ref("A", "Alpha"), 10, 1),
      row(ref("B", "Beta"), ref("B", "Beta"), 5, 3),
      row(ref("B", "Beta"), ref("B", "Beta"), -5, 0),
    ]);
    expect(m.parents.map((p) => p.key)).toEqual(["A"]);
    expect(m.bars.map((b) => b.key)).toEqual(["A"]);
    expect(m.excludedParents).toEqual([{ kind: "provider", name: "Beta", actual: 0 }]);
    expect(m.excludedBars).toEqual([{ kind: "provider", name: "Beta", actual: 0, invoiced: 3 }]);
    expect(m.segments).toEqual([{ barKey: "A", parentKey: "A", actual: 10, invoiced: 1 }]);
    expect(m.total).toBe(10);
  });

  it("a segment whose parent is excluded keeps its raw parent key", () => {
    const m = buildProviderCostModel([
      row(ref("P"), ref("C1"), 5),
      row(ref("P"), ref("C2"), -5),
      row(ref("Q"), ref("C1"), 4),
    ]);
    expect(m.excludedParents.map((p) => p.actual)).toEqual([0]);
    expect(m.parents.map((p) => p.key)).toEqual(["Q"]);
    expect(m.segments).toContainEqual({ barKey: "C1", parentKey: "P", actual: 5, invoiced: 0 });
  });

  it("segments sum to the bars and the parents", () => {
    const rows = [
      ...Array.from({ length: 8 }, (_, i) => row(ref(`p${i}`), ref(`c${i % 3}`), 10 + i, i)),
      row(null, null, 3, 1),
      row(HIDDEN, HIDDEN, 2, 1),
    ];
    const m = buildProviderCostModel(rows);
    const sumBy = (key: "barKey" | "parentKey", v: string, f: "actual" | "invoiced") =>
      m.segments.filter((s) => s[key] === v).reduce((a, s) => a + s[f], 0);
    for (const b of m.bars) {
      expect(sumBy("barKey", b.key, "actual")).toBe(b.actual);
      expect(sumBy("barKey", b.key, "invoiced")).toBe(b.invoiced);
    }
    for (const p of m.parents) expect(sumBy("parentKey", p.key, "actual")).toBe(p.actual);
  });

  it("drops the segments of an excluded bar and keeps the raw parent key of an excluded parent", () => {
    const m = buildProviderCostModel([
      row(ref("Z", "Zed"), ref("C5", "Five"), 3, 1),
      row(ref("Z", "Zed"), ref("C6", "Six"), -3, 0),
      row(ref("Q", "Queue"), ref("C5", "Five"), 4, 2),
    ]);
    expect(m.excludedParents.map((p) => p.name)).toEqual(["Zed"]);
    expect(m.excludedBars.map((b) => b.name)).toEqual(["Six"]);
    expect(m.segments).toEqual([
      { barKey: "C5", parentKey: "Z", actual: 3, invoiced: 1 },
      { barKey: "C5", parentKey: "Q", actual: 4, invoiced: 2 },
    ]);
  });

  it("total is the sum of every row", () => {
    const m = buildProviderCostModel([row(ref("A"), ref("A"), 10), row(null, null, -4)]);
    expect(m.total).toBe(6);
  });
});

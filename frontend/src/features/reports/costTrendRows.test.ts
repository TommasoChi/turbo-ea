import { describe, expect, it } from "vitest";
import { costTrendValues, rawGroup, type TrendSankey } from "./costTrendRows";

const COMPONENTS = ["a", "b", "c"];
const ITEMS = [
  { id: "item:a", type: "CostItem" },
  { id: "item:b", type: "CostItem" },
  { id: "item:c", type: "CostItem" },
];
const NO_OPTS = { byProvider: false, selection: undefined, scopeIds: undefined };

// 0-2 items, 3 k1, 4 k2, 5 g1, 6 g2
const grouped: TrendSankey = {
  nodes: [
    ...ITEMS,
    { id: "k1", type: "Application", costs: { a: 100, b: 50 } },
    { id: "k2", type: "Application", costs: { a: 10 } },
    { id: "group:g1", type: "Group" },
    { id: "group:g2", type: "Group" },
  ],
  links: [
    { source: 5, target: 3, costs: { a: 100, b: 50 } },
    { source: 6, target: 4, costs: { a: 10 } },
  ],
};

// 5 p1, 6 p2, 7 __other__
const byProviderSankey: TrendSankey = {
  nodes: [
    ...ITEMS,
    { id: "k1", type: "Application", costs: { a: 100, b: 50 } },
    { id: "k2", type: "Application", costs: { a: 10 } },
    { id: "group:p1", type: "Group" },
    { id: "group:p2", type: "Group" },
    { id: "group:__other__", type: "Group" },
  ],
  links: [
    { source: 5, target: 3, costs: { a: 60 } },
    { source: 6, target: 3, costs: { a: 40, b: 50 } },
    { source: 7, target: 4, costs: { a: 10 } },
  ],
};

describe("rawGroup", () => {
  it("strips the group: prefix of a node id", () => {
    expect(rawGroup({ id: "group:g1" })).toBe("g1");
    expect(rawGroup({ id: "k1" })).toBe("k1");
  });
});

describe("costTrendValues", () => {
  it("sums every card node, with 0 for a component no card carries", () => {
    expect(costTrendValues(grouped, COMPONENTS, NO_OPTS)).toEqual({ a: 110, b: 50, c: 0 });
  });

  it("by provider reads the group links, not the card nodes", () => {
    const nodesWrong: TrendSankey = {
      ...byProviderSankey,
      nodes: byProviderSankey.nodes.map((n) => (n.id === "k1" ? { ...n, costs: { a: 1 } } : n)),
    };
    expect(
      costTrendValues(nodesWrong, COMPONENTS, { ...NO_OPTS, byProvider: true }),
    ).toEqual({ a: 110, b: 50, c: 0 });
  });

  it("by provider ignores a link whose source is not a group", () => {
    const r: TrendSankey = {
      nodes: [...ITEMS, { id: "k1", type: "Application", costs: { a: 5 } }],
      links: [{ source: 0, target: 3, costs: { a: 99 } }],
    };
    expect(costTrendValues(r, COMPONENTS, { ...NO_OPTS, byProvider: true })).toEqual({
      a: 0,
      b: 0,
      c: 0,
    });
  });

  it("keeps only the cards in the scope", () => {
    expect(
      costTrendValues(grouped, COMPONENTS, { ...NO_OPTS, scopeIds: new Set(["k2"]) }),
    ).toEqual({ a: 10, b: 0, c: 0 });
    expect(
      costTrendValues(byProviderSankey, COMPONENTS, {
        byProvider: true,
        selection: undefined,
        scopeIds: new Set(["k2"]),
      }),
    ).toEqual({ a: 10, b: 0, c: 0 });
  });

  it("treats a null scope as no scope", () => {
    expect(costTrendValues(grouped, COMPONENTS, { ...NO_OPTS, scopeIds: null })).toEqual({
      a: 110,
      b: 50,
      c: 0,
    });
  });

  it("a card selection counts that card only, both provider shares included", () => {
    const selection = { kind: "card", id: "k1" } as const;
    expect(costTrendValues(grouped, COMPONENTS, { ...NO_OPTS, selection })).toEqual({
      a: 100,
      b: 50,
      c: 0,
    });
    expect(
      costTrendValues(byProviderSankey, COMPONENTS, { ...NO_OPTS, byProvider: true, selection }),
    ).toEqual({ a: 100, b: 50, c: 0 });
  });

  it("a group selection counts the cards under the listed groups", () => {
    const one = { kind: "group", keys: ["g1"] } as const;
    const two = { kind: "group", keys: ["g1", "g2"] } as const;
    expect(costTrendValues(grouped, COMPONENTS, { ...NO_OPTS, selection: one })).toEqual({
      a: 100,
      b: 50,
      c: 0,
    });
    expect(costTrendValues(grouped, COMPONENTS, { ...NO_OPTS, selection: two })).toEqual({
      a: 110,
      b: 50,
      c: 0,
    });
  });

  it("a provider group selection counts only that provider's share", () => {
    const selection = { kind: "group", keys: ["p1"] } as const;
    expect(
      costTrendValues(byProviderSankey, COMPONENTS, { ...NO_OPTS, byProvider: true, selection }),
    ).toEqual({ a: 60, b: 0, c: 0 });
  });

  it("a group selection outside the scope counts nothing", () => {
    expect(
      costTrendValues(grouped, COMPONENTS, {
        byProvider: false,
        selection: { kind: "group", keys: ["g1"] },
        scopeIds: new Set(["k2"]),
      }),
    ).toEqual({ a: 0, b: 0, c: 0 });
  });
});

import { describe, expect, it } from "vitest";
import { TOP_CARDS_UNGROUPED, type FoldLink, type FoldNode, foldSmallCards } from "./costSankeyFold";

const opts = {
  otherLabel: (count: number) => `Other cards (${count})`,
  ungroupedColor: "ungrouped-grey",
};

const item = (key: string): FoldNode => ({ id: `item:${key}`, name: key, type: "CostItem" });
const group = (key: string, color = `hue-${key}`): FoldNode => ({
  id: `group:${key}`,
  name: key,
  type: "Group",
  color,
});
const card = (id: string, name = id): FoldNode => ({ id, name, type: "Application" });

const outOf = (nodes: FoldNode[], links: FoldLink[], id: string) =>
  links.filter((l) => nodes[l.source].id === id).reduce((n, l) => n + l.value, 0);
const ids = (nodes: FoldNode[]) => nodes.map((n) => n.id);
const linkOf = (nodes: FoldNode[], links: FoldLink[], from: string, to: string) =>
  links.find((l) => nodes[l.source].id === from && nodes[l.target].id === to);

// item -> group g1 -> n cards, card k valued values[k]
function oneGroup(values: number[], names?: string[]) {
  const nodes: FoldNode[] = [
    item("a"),
    group("g1"),
    ...values.map((_, k) => card(`c${k}`, names?.[k])),
  ];
  const links: FoldLink[] = [
    { source: 0, target: 1, value: values.reduce((n, v) => n + v, 0) },
    ...values.map((v, k) => ({ source: 1, target: 2 + k, value: v })),
  ];
  return { nodes, links };
}

describe("foldSmallCards", () => {
  it("keeps a group with 5 cards as is", () => {
    const { nodes, links } = oneGroup([50, 40, 30, 20, 10]);
    const out = foldSmallCards(nodes, links, opts);
    expect(out.nodes).toBe(nodes);
    expect(out.links).toBe(links);
  });

  it("folds the 6th card of a group into Other cards (1)", () => {
    const { nodes, links } = oneGroup([60, 50, 40, 30, 20, 10]);
    const out = foldSmallCards(nodes, links, opts);
    expect(ids(out.nodes)).toEqual([
      "item:a",
      "group:g1",
      "c0",
      "c1",
      "c2",
      "c3",
      "c4",
      "others:g1",
    ]);
    expect(out.nodes.at(-1)).toEqual({
      id: "others:g1",
      name: "Other cards (1)",
      type: "Group",
      color: "hue-g1",
    });
    expect(linkOf(out.nodes, out.links, "group:g1", "others:g1")?.value).toBe(10);
  });

  it("ranks per group, folds links not nodes", () => {
    // X: 100 under A (top of A's 6) and 1 under B (smallest of B's 6)
    const nodes: FoldNode[] = [
      item("a"),
      group("A"),
      group("B"),
      card("X"),
      ...["b1", "b2", "b3", "b4", "b5"].map((id) => card(id)),
      ...["a1", "a2", "a3", "a4", "a5"].map((id) => card(id)),
    ];
    const links: FoldLink[] = [
      { source: 0, target: 1, value: 100 + 50 + 40 + 30 + 20 + 10 },
      { source: 0, target: 2, value: 1 + 50 + 40 + 30 + 20 + 10 },
      { source: 1, target: 3, value: 100 },
      { source: 2, target: 3, value: 1 },
    ];
    [50, 40, 30, 20, 10].forEach((v, k) => {
      links.push({ source: 2, target: 4 + k, value: v }); // b1..b5
      links.push({ source: 1, target: 9 + k, value: v }); // a1..a5
    });
    const out = foldSmallCards(nodes, links, opts);
    expect(ids(out.nodes)).toContain("X");
    expect(linkOf(out.nodes, out.links, "group:A", "X")?.value).toBe(100);
    expect(linkOf(out.nodes, out.links, "group:B", "X")).toBeUndefined();
    expect(linkOf(out.nodes, out.links, "group:B", "others:B")?.value).toBe(1);
    expect(linkOf(out.nodes, out.links, "group:A", "others:A")?.value).toBe(10);
    for (const g of ["group:A", "group:B"])
      expect(outOf(out.nodes, out.links, g)).toBe(outOf(nodes, links, g));
  });

  it("keeps cost-item totals", () => {
    const { nodes, links } = oneGroup([70, 60, 50, 40, 30, 20, 10]);
    const out = foldSmallCards(nodes, links, opts);
    expect(outOf(out.nodes, out.links, "item:a")).toBe(outOf(nodes, links, "item:a"));
  });

  it("breaks ties by name then id", () => {
    const byName = oneGroup([10, 10, 10, 10, 10, 10], ["F", "E", "D", "C", "B", "A"]);
    const out = foldSmallCards(byName.nodes, byName.links, opts);
    expect(ids(out.nodes)).not.toContain("c0"); // F
    expect(ids(out.nodes)).toEqual(
      expect.arrayContaining(["c1", "c2", "c3", "c4", "c5", "others:g1"]),
    );

    // same name and value, inserted in descending id order: only the id compare keeps c0..c4
    const byId = oneGroup([10, 10, 10, 10, 10, 10], ["A", "A", "A", "A", "A", "A"]);
    const nodes = [...byId.nodes.slice(0, 2), ...byId.nodes.slice(2).reverse()];
    const links = [byId.links[0], ...byId.links.slice(1).map((l, k) => ({ ...l, target: 7 - k })).reverse()];
    const outId = foldSmallCards(nodes, links, opts);
    expect(ids(outId.nodes)).not.toContain("c5");
    expect(ids(outId.nodes)).toContain("c0");
  });

  it("counts distinct folded cards", () => {
    const { nodes, links } = oneGroup([80, 70, 60, 50, 40, 30, 20, 10]);
    const out = foldSmallCards(nodes, links, opts);
    expect(out.nodes.find((n) => n.id === "others:g1")?.name).toBe("Other cards (3)");
  });

  it("folds ungrouped above the limit", () => {
    const nodes: FoldNode[] = [item("a"), item("b")];
    const links: FoldLink[] = [];
    for (let k = 0; k < TOP_CARDS_UNGROUPED + 2; k++) {
      nodes.push(card(`c${String(k).padStart(2, "0")}`));
      links.push({ source: 0, target: 2 + k, value: 100 - k });
      links.push({ source: 1, target: 2 + k, value: 1 });
    }
    const out = foldSmallCards(nodes, links, opts);
    expect(out.nodes.filter((n) => n.type === "Application")).toHaveLength(TOP_CARDS_UNGROUPED);
    const others = out.nodes.filter((n) => n.id.startsWith("others:"));
    expect(others).toEqual([
      { id: "others:", name: "Other cards (2)", type: "Group", color: "ungrouped-grey" },
    ]);
    expect(linkOf(out.nodes, out.links, "item:a", "others:")?.value).toBe(100 - TOP_CARDS_UNGROUPED + (100 - TOP_CARDS_UNGROUPED - 1));
    expect(linkOf(out.nodes, out.links, "item:b", "others:")?.value).toBe(2);
    expect(outOf(out.nodes, out.links, "item:a")).toBe(outOf(nodes, links, "item:a"));
  });

  it("uses the merged Others group as one parent", () => {
    const { nodes, links } = oneGroup([60, 50, 40, 30, 20, 10]);
    nodes[1] = group("__others__", "grey");
    const out = foldSmallCards(nodes, links, opts);
    expect(out.nodes.at(-1)).toEqual({
      id: "others:__others__",
      name: "Other cards (1)",
      type: "Group",
      color: "grey",
    });
  });
});

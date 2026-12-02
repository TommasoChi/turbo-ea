import { describe, expect, it } from "vitest";
import type { FoldLink, FoldNode } from "./costSankeyFold";
import { orderSankeyNodes } from "./costSankeyOrder";

const item = (key: string): FoldNode => ({ id: `item:${key}`, name: key, type: "CostItem" });
const group = (key: string): FoldNode => ({ id: `group:${key}`, name: key, type: "Group" });
const other = (key: string): FoldNode => ({ id: `others:${key}`, name: `others ${key}`, type: "Group" });
const card = (id: string): FoldNode => ({ id, name: id, type: "Application" });

const ids = (r: { nodes: FoldNode[] }) => r.nodes.map((n) => n.id);
// A link by id, whatever the node order: the proof that indexes follow the reorder.
const flows = (r: { nodes: FoldNode[]; links: FoldLink[] }) =>
  r.links.map((l) => `${r.nodes[l.source].id}>${r.nodes[l.target].id}=${l.value}`).sort();

describe("orderSankeyNodes", () => {
  // Deliberately shuffled input: the cards of g2 and g1 interleave, g1 has an Other cards node.
  const nodes: FoldNode[] = [
    item("host"),
    item("__other__"),
    item("lic"),
    group("g1"),
    group("g2"),
    card("b2"),
    card("a1"),
    other("g1"),
    card("b1"),
    card("a2"),
  ];
  const links: FoldLink[] = [
    { source: 0, target: 3, value: 60 },
    { source: 2, target: 4, value: 50 },
    { source: 1, target: 3, value: 5 },
    { source: 3, target: 6, value: 40 },
    { source: 3, target: 9, value: 20 },
    { source: 3, target: 7, value: 5 },
    { source: 4, target: 5, value: 10 },
    { source: 4, target: 8, value: 30 },
    { source: 4, target: 6, value: 7 },
  ];
  const order = { itemOrder: ["item:lic", "item:host"], groupOrder: ["group:g2", "group:g1"] };

  it("puts items in catalogue order with the residual last, then groups in plan order", () => {
    const r = orderSankeyNodes(nodes, links, order);
    expect(ids(r).slice(0, 3)).toEqual(["item:lic", "item:host", "item:__other__"]);
    expect(ids(r).slice(3, 5)).toEqual(["group:g2", "group:g1"]);
  });

  it("files cards under their group, by value, the group's Other cards last", () => {
    const r = orderSankeyNodes(nodes, links, order);
    // g2 comes first; a1 also has a g2 link but sits with its first drawn one (g1).
    expect(ids(r).slice(5)).toEqual(["b1", "b2", "a1", "a2", "others:g1"]);
  });

  it("keeps every link on the same two nodes", () => {
    const r = orderSankeyNodes(nodes, links, order);
    expect(flows(r)).toEqual(flows({ nodes, links }));
  });

  it("orders ungrouped cards by value, Other cards last", () => {
    const flat: FoldNode[] = [item("lic"), other(""), card("s"), card("l"), card("m")];
    const flatLinks: FoldLink[] = [
      { source: 0, target: 2, value: 1 },
      { source: 0, target: 3, value: 9 },
      { source: 0, target: 4, value: 5 },
      { source: 0, target: 1, value: 100 },
    ];
    const r = orderSankeyNodes(flat, flatLinks, { itemOrder: ["item:lic"], groupOrder: [] });
    expect(ids(r)).toEqual(["item:lic", "l", "m", "s", "others:"]);
    expect(flows(r)).toEqual(flows({ nodes: flat, links: flatLinks }));
  });

  it("breaks value ties by the input order", () => {
    const tie: FoldNode[] = [item("a"), card("y"), card("x")];
    const tieLinks: FoldLink[] = [
      { source: 0, target: 1, value: 5 },
      { source: 0, target: 2, value: 5 },
    ];
    expect(ids(orderSankeyNodes(tie, tieLinks, { itemOrder: [], groupOrder: [] }))).toEqual(["item:a", "y", "x"]);
  });

  it("files a card under the group of its largest link, not the first drawn", () => {
    const n: FoldNode[] = [group("g1"), group("g2"), card("x"), card("y")];
    const l: FoldLink[] = [
      { source: 0, target: 2, value: 5 },
      { source: 1, target: 2, value: 95 },
      { source: 0, target: 3, value: 50 },
    ];
    const r = orderSankeyNodes(n, l, { itemOrder: [], groupOrder: ["group:g1", "group:g2"] });
    expect(ids(r)).toEqual(["group:g1", "group:g2", "y", "x"]);
  });
});

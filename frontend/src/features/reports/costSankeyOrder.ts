import { OTHER_CARDS_PREFIX, type FoldLink, type FoldNode } from "./costSankeyFold";

const isItem = (n: FoldNode) => n.type === "CostItem";
const isOtherCards = (n: FoldNode) => n.id.startsWith(OTHER_CARDS_PREFIX);
const isGroup = (n: FoldNode) => n.type === "Group" && !isOtherCards(n);

/**
 * Orders the Sankey's nodes for `layoutIterations: 0`: cost items (`itemOrder`, ids not listed
 * keep their place after it), groups (`groupOrder`), then the cards under their group, largest
 * first, each group's Other cards last. A card under several groups sits with its largest
 * group link (the first drawn on a tie). Links are re-indexed to the new order.
 */
export function orderSankeyNodes<N extends FoldNode>(
  nodes: N[],
  links: FoldLink[],
  o: { itemOrder: string[]; groupOrder: string[] },
): { nodes: N[]; links: FoldLink[] } {
  const listed = (order: string[]) => (n: FoldNode) => {
    const i = order.indexOf(n.id);
    return i < 0 ? order.length : i;
  };
  const byRank = (rank: (n: FoldNode) => number) => (a: N, b: N) => rank(a) - rank(b);

  const groupRank = listed(o.groupOrder);
  const items = nodes.filter(isItem).sort(byRank(listed(o.itemOrder)));
  const groups = nodes.filter(isGroup).sort(byRank(groupRank));

  const parent = new Map<string, number>();
  const share = new Map<string, number>();
  const value = new Map<string, number>();
  for (const l of links) {
    const from = nodes[l.source];
    const to = nodes[l.target];
    value.set(to.id, (value.get(to.id) ?? 0) + l.value);
    if (isGroup(from) && l.value > (share.get(to.id) ?? -Infinity)) {
      share.set(to.id, l.value);
      parent.set(to.id, groupRank(from));
    }
  }
  const cards = nodes
    .filter((n) => !isItem(n) && !isGroup(n))
    .sort(
      (a, b) =>
        (parent.get(a.id) ?? -1) - (parent.get(b.id) ?? -1) ||
        Number(isOtherCards(a)) - Number(isOtherCards(b)) ||
        (value.get(b.id) ?? 0) - (value.get(a.id) ?? 0),
    );

  const ordered = [...items, ...groups, ...cards];
  const at = new Map(ordered.map((n, i) => [n.id, i]));
  return {
    nodes: ordered,
    links: links.map((l) => ({
      source: at.get(nodes[l.source].id)!,
      target: at.get(nodes[l.target].id)!,
      value: l.value,
    })),
  };
}

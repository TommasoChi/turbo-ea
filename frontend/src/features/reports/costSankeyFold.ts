export const TOP_CARDS_PER_GROUP = 5;
export const TOP_CARDS_UNGROUPED = 20;
export const OTHER_CARDS_PREFIX = "others:";

export interface FoldNode {
  id: string;
  name: string;
  type: string;
  color?: string;
}
export interface FoldLink {
  source: number;
  target: number;
  value: number;
}

// Keeps the largest cards under each group (the largest overall when nothing is grouped) and
// redirects the links of the others to one "Other cards" node per group, so no value is lost.
export function foldSmallCards<N extends FoldNode>(
  nodes: N[],
  links: FoldLink[],
  o: { otherLabel: (count: number) => string; ungroupedColor?: string },
): { nodes: (N | FoldNode)[]; links: FoldLink[] } {
  const grouped = nodes.some((n) => n.type === "Group");
  const limit = grouped ? TOP_CARDS_PER_GROUP : TOP_CARDS_UNGROUPED;
  const isCard = (i: number) => nodes[i].type !== "CostItem" && nodes[i].type !== "Group";
  // A link's parent: its group (grouped), -1 (ungrouped), undefined when it is not folded.
  const parentOf = (l: FoldLink) =>
    !isCard(l.target)
      ? undefined
      : grouped
        ? nodes[l.source].type === "Group"
          ? l.source
          : undefined
        : -1;

  const valueByParent = new Map<number, Map<number, number>>();
  for (const l of links) {
    const p = parentOf(l);
    if (p === undefined) continue;
    const cards = valueByParent.get(p) ?? new Map<number, number>();
    cards.set(l.target, (cards.get(l.target) ?? 0) + l.value);
    valueByParent.set(p, cards);
  }

  const folded = new Map<number, Set<number>>();
  for (const [p, cards] of valueByParent) {
    if (cards.size <= limit) continue;
    const ranked = [...cards].sort(
      ([ia, va], [ib, vb]) =>
        vb - va ||
        (nodes[ia].name < nodes[ib].name ? -1 : nodes[ia].name > nodes[ib].name ? 1 : 0) ||
        (nodes[ia].id < nodes[ib].id ? -1 : 1),
    );
    folded.set(p, new Set(ranked.slice(limit).map(([card]) => card)));
  }
  if (folded.size === 0) return { nodes, links };

  const otherId = (p: number) =>
    `${OTHER_CARDS_PREFIX}${p < 0 ? "" : nodes[p].id.slice("group:".length)}`;
  const idOf = (i: number) => nodes[i].id;
  const merged = new Map<string, { source: string; target: string; value: number }>();
  for (const l of links) {
    const p = parentOf(l);
    const target = p !== undefined && folded.get(p)?.has(l.target) ? otherId(p) : idOf(l.target);
    const source = idOf(l.source);
    const key = `${source}\u0000${target}`;
    const prev = merged.get(key);
    merged.set(key, { source, target, value: (prev?.value ?? 0) + l.value });
  }

  const linked = new Set<string>();
  for (const l of merged.values()) linked.add(l.target);
  const out: (N | FoldNode)[] = nodes.filter((n, i) => !isCard(i) || linked.has(n.id));
  for (const [p, cards] of folded) {
    out.push({
      id: otherId(p),
      name: o.otherLabel(cards.size),
      type: "Group",
      color: p < 0 ? o.ungroupedColor : nodes[p].color,
    });
  }
  const at = new Map(out.map((n, i) => [n.id, i]));
  return {
    nodes: out,
    links: [...merged.values()].map((l) => ({
      source: at.get(l.source)!,
      target: at.get(l.target)!,
      value: l.value,
    })),
  };
}

export type TrendSelection = { kind: "card"; id: string } | { kind: "group"; keys: string[] };

export interface TrendSankey {
  nodes: { id: string; type: string; costs?: Record<string, number> }[];
  links: { source: number; target: number; costs?: Record<string, number> }[];
}

/** A Sankey group node's id is `group:<raw group value>`. */
export const rawGroup = (n: { id: string }) => n.id.replace(/^group:/, "");

interface Share {
  id: string;
  groups: string[];
  costs: Record<string, number> | undefined;
}

/** By provider a card is one share per provider link; otherwise one share per card node. */
function sharesOf(r: TrendSankey, byProvider: boolean): Share[] {
  const groupLinks = r.links.filter((l) => r.nodes[l.source].type === "Group");
  if (byProvider) {
    return groupLinks.map((l) => ({
      id: r.nodes[l.target].id,
      groups: [rawGroup(r.nodes[l.source])],
      costs: l.costs,
    }));
  }
  const groupsOf = new Map<string, string[]>();
  for (const l of groupLinks) {
    const id = r.nodes[l.target].id;
    groupsOf.set(id, [...(groupsOf.get(id) ?? []), rawGroup(r.nodes[l.source])]);
  }
  return r.nodes
    .filter((n) => n.type !== "CostItem" && n.type !== "Group")
    .map((n) => ({ id: n.id, groups: groupsOf.get(n.id) ?? [], costs: n.costs }));
}

function selected(s: Share, selection: TrendSelection | undefined): boolean {
  if (selection?.kind === "card") return selection.id === s.id;
  if (selection?.kind === "group") return s.groups.some((g) => selection.keys.includes(g));
  return true;
}

/** Each component's value for one year's Sankey answer. Every component has a number (0 when absent). */
export function costTrendValues(
  r: TrendSankey,
  components: string[],
  // required keys (no `?`): an optional input leaves equivalent mutants
  opts: {
    byProvider: boolean;
    selection: TrendSelection | undefined;
    scopeIds: Set<string> | null | undefined;
  },
): Record<string, number> {
  const { byProvider, selection, scopeIds } = opts;
  const out = Object.fromEntries(components.map((c) => [c, 0]));
  for (const s of sharesOf(r, byProvider)) {
    if (scopeIds && !scopeIds.has(s.id)) continue;
    if (!selected(s, selection)) continue;
    for (const c of components) out[c] += s.costs?.[c] ?? 0;
  }
  return out;
}

# Cost report Sankey: top cards per group — design

## Intent

The Cost report Sankey (`/reports/cost`, view "Sankey") draws one row per card on the right. With
~40 applications the card column is unreadable, the grouping analysis (cost item → group → card)
is lost, and the cost-item nodes on the left shrink to slivers because the vertical space is spent
on node gaps. The owner wants the card column readable again without losing money from the picture.

## Goals

- **Grouped Sankey:** each group shows at most its **5 largest cards**; the rest of that group's
  cards fold into one node **"Other cards (n)"** under that group, carrying their summed value.
- **Ungrouped Sankey** (no Group by, cost item → card): the **20 largest cards** stay, the rest fold
  into one "Other cards (n)" node.
- Totals stay exact: every flow that reached a folded card now reaches its "Other cards" node.
- Fewer card nodes, so the cost-item and group nodes get their height back.
- Opening a drill (a group or a card) shows **all** cards, unfolded.

## Non-goals

- No user setting for the limits (5 per group, 20 ungrouped are constants).
- No change to the table, treemap, the backend `/reports/cost-sankey` payload, or the existing
  group fold (groups beyond the 8th already fold into "Others").

## Anti-goals

- Hiding cards without accounting for their money (a top-N that drops the rest).
- A single global "Other" node mixing cards of different groups in a grouped Sankey.

## Approaches

1. **Top 5 per group + "Other cards (n)" per group** — picked by the owner. Keeps the per-group
   analysis, exact totals, drill shows the rest.
2. Global top 20 + one "Other": a group made of many small cards collapses into a node shared with
   other groups; the grouping analysis is lost. Dropped for the grouped case (kept for ungrouped,
   where there is no group to preserve).
3. Hide the card column until a group is drilled: fewest rows, but the largest applications are no
   longer visible at a glance. Dropped.

For the ungrouped Sankey the owner chose to fold too (top 20 + "Other cards (n)") over leaving it
as is, accepting that the folded cards are reachable only from the table view there.

## Decided

- **Where:** the fold runs in the same client-side pass that already folds groups (`CostReport.tsx`,
  the `useMemo` that builds the drawn Sankey), after scope and drill recomputation and after the
  existing group fold has merged links. It runs only when **no drill is active**.
- **Fold links, not nodes.** A card node can hang under several groups (Group by provider). For
  each group, rank its group → card links by value; a link outside that group's top 5 is redirected
  to that group's "Other cards" node. A card whose links are all folded disappears; a card kept in
  one group shows only the shares still drawn to it.
- **Ranking:** by the link value (for the merged "Others" group: the value after merging, so a card
  under two folded providers is ranked once on its summed share). Ties: by card name, then id.
- **Count:** `n` = distinct cards folded into that node.
- **Node id:** `others:<raw group key>` (`others:__others__` for the folded-groups "Others" node,
  the raw key for "Unspecified"); ungrouped: `others:`.
- **Node shape:** `{ id, name, type: "Group", color }` — no `cost`/`costs`/`typeIcon`/`typeLabel`/
  logo, so no card identity leaks into its label or tooltip. Colour: its group's hue; ungrouped:
  the chart's neutral "other" colour.
- **Label:** `cost.otherCards` = "Other cards ({{count}})" (kept distinct from the group column's
  "Others ({{count}} groups)").
- **Clicks** (`.claude/rules/cost-fiscal-year.md`: left click opens the side card, right click
  drills): left click on an "Other cards" node does nothing (like a group node); right click drills
  into its group (`others:<key>` → that group, `others:__others__` → the folded groups as today).
  Ungrouped "Other cards" is inert to both. Both `handleNodeOpen` and `handleNodeDrill` must stop
  treating `others:` ids as card ids.

## Left to the plan

- Vitest coverage of the fold (grouped, by provider, folded-groups Others, ungrouped, ties, drill
  unfolds, click handlers), manual page update, `/translate`, `CHANGELOG.md` + `VERSION` bump.

# Cost report Sankey: top cards per group — design

## Intent

The Cost report Sankey (`/reports/cost`, view "Sankey", grouped) now draws one row per card on the
right: with ~40 applications the card column is unreadable and the grouping analysis (cost item →
group → card) is lost. The owner wants the card column readable again without losing money from the
picture.

## Goals

- In a grouped Sankey, each group shows at most its **5 largest cards**; the rest of that group's
  cards fold into one node **"Other (n)"** under that group, carrying their summed value.
- Totals stay exact: every flow that reached a folded card now reaches that group's "Other" node.
- Drilling into a group (existing drill) shows **all** its cards, unfolded.

## Non-goals

- No user setting for the limit (the number 5 is a constant).
- No change to the table, treemap, the backend `/reports/cost-sankey` payload, or the existing
  group fold (groups beyond the 8th already fold into "Others").

## Anti-goals

- Hiding cards without accounting for their money (a top-N that drops the rest).
- A single global "Other" node mixing cards of different groups.

## Approaches

1. **Top 5 per group + "Other (n)" per group** — picked. Keeps the per-group analysis, exact
   totals, drill shows the rest.
2. Global top 20 + one "Other": a group made of many small cards collapses into a node shared with
   other groups; the grouping analysis is lost. Dropped.
3. Hide the card column until a group is drilled: fewest rows, but the largest applications are no
   longer visible at a glance. Dropped.

## Decided

- Ranking: a card's value is its flow from that group (after scope and drill recomputation), so a
  card under two providers is ranked per provider.
- The fold happens in the same client-side pass that already folds groups (`CostReport.tsx`, the
  `useMemo` building the drawn Sankey); the "Other" node id is `others:<group node index or key>`,
  coloured with its group's hue.
- Clicking a group's "Other (n)" node drills into that group (same as clicking the group).
- A group with 6 cards shows 5 + "Other (1)" — the rule is applied as is, no special case.

## Left to the builder (my calls, flagged)

- Ungrouped Sankey (no Group by): same rule with one parent, top 20 cards + one "Other (n)".
- The cards inside the 8th-group "Others" node fold the same way (top 5 + "Other (n)").
- Label: new English key in `reports` (`cost.otherCards`: "Other ({{count}})"); tooltip shows the
  summed amount like any node.

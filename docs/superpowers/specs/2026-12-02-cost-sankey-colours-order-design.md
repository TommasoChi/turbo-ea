# Cost report Sankey: 10 cards ungrouped, coloured cost items, cards in group order — design

Short design (small change, follow-up of `2026-12-02-cost-sankey-top-cards-design.md`). The owner
saw each point live on the local instance before this was written and approved the result.

## Intent

After the card fold shipped (2.230.0) the owner asked, looking at the Running costs Sankey:

1. without a Group by, show **10** cards instead of 20;
2. the cost-item nodes on the left are grey: colour them;
3. with a Group by, the cards on the right should be **ordered by their group**.

## Decided

- `TOP_CARDS_UNGROUPED = 10` (grouped stays 5 per group).
- **Cost-item colour = the card's Costs section colour**: active catalogue items in catalogue
  order take `CATEGORICAL_COLORS[i % n]`, archived or unknown items `STATUS_COLORS.neutral`, the
  `__other__` residual `CHART_OTHER[mode]`. One helper, `costItemColorOf` (`lib/costItems.ts`), used
  by both the Costs section and the report, so an item looks the same everywhere. Links keep
  `color: "source"`, so cost item → group flows take the item's colour.
- **Node order** (`costSankeyOrder.ts`, `orderSankeyNodes`): cost items in catalogue order
  (residual last), groups in the colour plan's order (largest first), then cards by group in that
  order, by value within a group, the group's `others:` node last; ungrouped: cards by value,
  `others:` last. A card under several groups (Group by provider) sits with the group of its
  **largest** share, the same group that gives its colour and its right-click drill (owner's yes
  after the code review; ties: first in input order).
- **Same item colours in the Forecast trend chart**: it colours its series with `costItemColorOf`
  too, so an item has one colour on the whole page (owner's yes after the code review).
- **Keeping the order needs `layoutIterations: 0`**: with iterations on, ECharts moves nodes towards
  their neighbours' average and re-sorts, so the order is lost.
- **Columns centred vertically**: with `layoutIterations: 0` ECharts stacks every column from the
  top. A layout stage registered after the sankey's own (`registerLayout`, opt-in per series with
  `centerColumns: true`, so the dashboard sankey is untouched) shifts each column to the middle of
  the layout height; the pure part is `centreColumns`.

## Approaches considered

- Keep ECharts' relaxation and accept the order it picks — rejected: the owner wants group order.
- Explicit `localY` per node — rejected: the option builder does not know the pixel height.
- A post-layout centring stage — picked; it reads ECharts' layout internals (`getGraph`,
  `layoutInfo`, node layouts), not public API, so `costSankeyCentre.test.ts` renders a real ECharts
  chart (SSR, SVG) to catch an upgrade that breaks it.

## Accepted trade-off

Cost-item hues and group hues come from the same categorical palette, so an item and a group can
share a colour (e.g. Software licensing and the largest group both blue). The owner looked at it
and accepted it.

## Non-goals

No user setting for the limits; no change to the table, the treemap or the backend.

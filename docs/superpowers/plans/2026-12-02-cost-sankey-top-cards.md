# Cost Sankey top cards per group Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** In the Cost report Sankey, keep the 5 largest cards per group (20 when ungrouped) and fold the rest into an "Other cards (n)" node per group, without losing any money.

**Architecture:** A pure helper `foldSmallCards` takes the nodes and links the page already draws (after scope, drill and the existing 8-group fold) and returns new nodes/links. `CostReport.tsx` calls it at the end of the `sankeyView` memo only when no drill is active, and its two node click handlers learn the `others:` ids.

**Tech Stack:** React 19, TypeScript, ECharts (via `CostSankeyPanel`), Vitest + Testing Library, react-i18next.

**Spec:** `docs/superpowers/specs/2026-12-02-cost-sankey-top-cards-design.md`

## Global Constraints

- Limits are constants: `TOP_CARDS_PER_GROUP = 5`, `TOP_CARDS_UNGROUPED = 20`. No user setting.
- No change to the backend, `/reports/cost-sankey`, the table, the treemap or the existing group fold.
- Fold only when no drill is active (`drillActive === false`); scope is applied before.
- Fold links, not nodes: a group → card link outside that group's top N goes to that group's Other node; a card node with no link left is dropped.
- Rank by link value (for the merged "Others" group: the merged value); ties by card `name`, then `id`.
- `n` = distinct cards folded into that Other node.
- Other node id: `others:<raw group key>` (raw key = group node id without `group:`; `__others__` for the folded-groups node); ungrouped: `others:`.
- Other node shape: `{ id, name, type: "Group", color }` only — no `cost`, `costs`, `typeIcon`, `typeLabel`, `logo_updated_at`.
- Colour: the parent group node's `color`; ungrouped: `CHART_OTHER[chartTheme.mode]`.
- Label: i18n key `cost.otherCards` = `"Other cards ({{count}})"` in `frontend/src/i18n/locales/en/reports.json` (English only; `/translate` fills the rest).
- Clicks: left click on an `others:` node does nothing; right click on `others:<key>` drills into that group (`setDrill({ group: drillGroupKey(key, foldedKeys) })`); `others:` (ungrouped) is inert to both.
- Version 2.230.0 (minor), CHANGELOG under `## [2.230.0] - <date>`.

## Review Focus

1. A card under two providers (Group by provider), top in one and small in the other: it must stay drawn under the first with only that share, and its small share must reach the second provider's Other node — totals per provider unchanged.
2. A group with exactly 5 cards (no Other node) and with 6 (5 + "Other cards (1)"): the limit is "more than 5 folds", never an Other node for zero cards.
3. Cost-item totals on the left unchanged by the fold (sum of links out of each cost item equals the input's).
4. The folded-groups "Others" node: its cards are ranked on the merged link value, and its Other node is `others:__others__`, which drills like the "Others" group.
5. Opening a drill and closing it again: unfolded while drilled, folded again after.

---

### Task 1: Pure fold helper

**Files:**
- Create: `frontend/src/features/reports/costSankeyFold.ts`
- Test: `frontend/src/features/reports/costSankeyFold.test.ts`

**Interfaces:**
- Produces:
  - `export const TOP_CARDS_PER_GROUP = 5;`
  - `export const TOP_CARDS_UNGROUPED = 20;`
  - `export const OTHER_CARDS_PREFIX = "others:";`
  - `export interface FoldNode { id: string; name: string; type: string; color?: string }`
  - `export interface FoldLink { source: number; target: number; value: number }`
  - `export function foldSmallCards<N extends FoldNode>(nodes: N[], links: FoldLink[], o: { otherLabel: (count: number) => string; ungroupedColor?: string }): { nodes: (N | FoldNode)[]; links: FoldLink[] }`
  - Node kinds: `type === "CostItem"` is a cost item, `type === "Group"` a group (id `group:<key>`), anything else a card. "Grouped" means at least one Group node exists; then parents are Group nodes and only Group → card links are folded (cost item → group links pass through unchanged). Ungrouped: the single parent is "all cost items"; a card's value is the sum of its incoming links; folded cards' links from each cost item are redirected to the one `others:` node and merged per cost item.
  - Output links are merged by `(source, target)`, values summed; output indexes refer to the output `nodes`. Returns the input unchanged (same arrays allowed) when nothing folds.

- [ ] **Step 1: Write the failing tests** (`describe("foldSmallCards")`), with small hand-built fixtures:
  - `"keeps a group with 5 cards as is"`: one item → one group → 5 cards; output deep-equals input (no `others:` node).
  - `"folds the 6th card of a group into Other cards (1)"`: values 60,50,40,30,20,10 → nodes contain the 5 largest cards and `{ id: "others:g1", name: "Other cards (1)", type: "Group", color: <group colour> }` (assert with `toEqual`, so no extra keys); the link group → `others:g1` has value 10; the card with 10 is gone.
  - `"ranks per group, folds links not nodes"`: card X has 100 under provider A (top) and 1 under provider B where B has 6 cards → X still present, link A→X = 100, no B→X link, B→`others:B` includes 1; sum of links out of each group node equals the input's.
  - `"keeps cost-item totals"`: for each CostItem node, the sum of its outgoing link values is the same before and after.
  - `"breaks ties by name then id"`: six cards all value 10, names `F,E,D,C,B,A` → kept are `A..E`; two with same name → lower `id` kept.
  - `"counts distinct folded cards"`: grouped, 8 cards in one group → `Other cards (3)`.
  - `"folds ungrouped above 20 cards"`: 2 cost items, 22 cards → 20 cards kept, one `others:` node named `Other cards (2)` with `ungroupedColor`, one link per cost item into it with the summed value.
  - `"uses the merged Others group as one parent"`: a `group:__others__` node with 6 cards → `others:__others__` exists.

- [ ] **Step 2: Run to verify they fail**
  Run (from `frontend/`): `npx vitest run src/features/reports/costSankeyFold.test.ts`
  Expected: FAIL (module not found).

- [ ] **Step 3: Implement `foldSmallCards` in `costSankeyFold.ts`** with the interface above. Ranking key per parent: link value (grouped) or summed incoming value (ungrouped); sort desc by value, then `name`, then `id`; keep the first N.

- [ ] **Step 4: Run to verify they pass** — same command, Expected: PASS.

- [ ] **Step 5: Commit**
  ```bash
  git add frontend/src/features/reports/costSankeyFold.ts frontend/src/features/reports/costSankeyFold.test.ts
  git commit -m "feat(cost-report): pure helper folding small Sankey cards per group"
  ```

### Task 2: Wire the fold into the Cost report

**Files:**
- Modify: `frontend/src/features/reports/CostReport.tsx` (the `sankeyView` memo ~L1029-1108; `handleNodeDrill` ~L1170-1185; `handleNodeOpen` ~L1191-1195)
- Modify: `frontend/src/i18n/locales/en/reports.json` (add `"cost.otherCards": "Other cards ({{count}})"` next to `cost.othersCount`)
- Test: a new `frontend/src/features/reports/CostReport.sankeyFold.test.tsx`, following how the existing `CostReport*.test.tsx` mock the API (`vi.mock("@/api/client")`) and capture the props passed to `CostSankeyPanel` / `EChart`.

**Interfaces:**
- Consumes: `foldSmallCards`, `OTHER_CARDS_PREFIX` from Task 1; existing `drillActive`, `foldedKeys`, `drillGroupKey`, `CHART_OTHER`, `chartTheme`.
- Produces: `sankeyView.nodes/links` folded when `!drillActive`.

- [ ] **Step 1: Write the failing tests**
  - `"shows the 5 largest cards per group and an Other cards node"`: API returns a grouped Sankey with one group of 7 cards → the nodes passed to `CostSankeyPanel` contain 5 card ids and one node with id `others:<key>` and name `"Other cards (2)"`.
  - `"does not fold while a group is drilled"`: after triggering `onNodeDrill` with `{ name: "group:<key>" }`, all 7 cards are passed.
  - `"right click on Other cards drills into its group"`: `onNodeDrill({ name: "others:<key>" })` → the drilled view shows all 7 cards (same assertion as above).
  - `"left click on Other cards opens nothing"`: `onNodeOpen({ name: "others:<key>" })` → the side panel (`CardDetailSidePanel`) is not opened.
  - `"ungrouped Other cards is inert"`: ungrouped payload with 22 cards → `others:` node present; `onNodeDrill({ name: "others:" })` leaves the view folded (no drill).

- [ ] **Step 2: Run to verify they fail**
  Run: `npx vitest run src/features/reports/CostReport.sankeyFold.test.tsx` — Expected: FAIL.

- [ ] **Step 3: Implement**
  - At the end of the `sankeyView` memo: `const view = { ...sankeyData, nodes, links: [...merged.values()] }; return drillActive ? view : { ...view, ...foldSmallCards(view.nodes, view.links, { otherLabel: (count) => t("cost.otherCards", { count }), ungroupedColor: CHART_OTHER[chartTheme.mode] }) };` (add `chartTheme.mode` to the deps).
  - `handleNodeOpen`: also return early when `name.startsWith(OTHER_CARDS_PREFIX)`.
  - `handleNodeDrill`: before the card branch, `if (name.startsWith(OTHER_CARDS_PREFIX)) { const key = name.slice(OTHER_CARDS_PREFIX.length); if (key) setDrill({ group: drillGroupKey(key, foldedKeys) }); return; }`.
  - Update the memo's comment to mention the card fold.

- [ ] **Step 4: Run to verify they pass**
  Run: `npx vitest run src/features/reports/costSankeyFold.test.ts src/features/reports/CostReport.sankeyFold.test.tsx src/features/reports/CostReport.test.tsx src/features/reports/CostReport.branches.test.tsx src/features/reports/CostReport.fixes.test.tsx src/features/reports/CostReport.mutation.test.tsx src/features/reports/costSankeyOption.test.ts` and `npx tsc --noEmit -p .` — Expected: PASS / no errors. Also the i18n guards: `npx vitest run src/i18n`.

- [ ] **Step 5: Commit**
  ```bash
  git add frontend/src/features/reports/CostReport.tsx frontend/src/features/reports/CostReport.sankeyFold.test.tsx frontend/src/i18n/locales/en/reports.json
  git commit -m "feat(cost-report): fold small cards per group in the Sankey"
  ```

### Task 3: Manual, translations, version (session, not frontend-dev)

**Files:**
- Modify: `docs/guide/reports.md` (§ "Sankey view", after the first paragraph)
- Modify: `VERSION` (2.230.0), `CHANGELOG.md`

- [ ] **Step 1:** Add to the Sankey section: with a Group by, each group shows its 5 largest cards and the rest as **Other cards (n)** carrying their summed cost; without a Group by the 20 largest cards are shown and the rest fold the same way; right-click a group's Other cards (or the group) to see all its cards; totals are unchanged.
- [ ] **Step 2:** `/translate` (nine locales of `reports.json` and the manual page).
- [ ] **Step 3:** `scripts/docs/docker-docs.sh all` (docs-keeper) — Expected: exit 0, 0 contract problems.
- [ ] **Step 4:** `VERSION` → `2.230.0`; CHANGELOG `## [2.230.0] - <date>` / `### Changed`: one line from the user's view.
- [ ] **Step 5:** Commit.

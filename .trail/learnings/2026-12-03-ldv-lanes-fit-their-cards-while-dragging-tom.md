---
title: "LDV lanes refit to their cards on every drag move, with no manual resize; the dragged card leaves its box with a z-index, and relation values stay off diagram edges"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-51ea02ba
scope: repo
status: active
src: agent
touches:
  - frontend/src/features/reports/ldvLaneSizing.ts
  - frontend/src/features/reports/ldvLaneSizing.test.ts
  - frontend/src/features/reports/ldvLayoutShared.ts
  - frontend/src/features/reports/LayeredDependencyView.tsx
  - frontend/src/features/reports/LayeredDependencyView.test.tsx
  - frontend/src/features/reports/ldvDiagramExport.ts
  - frontend/src/features/reports/ldvObstacles.ts
  - frontend/src/lib/relationAttributeBadges.ts
  - frontend/e2e/dependency-view.spec.ts
---

## Decided
- A Layered Dependency View lane or aggregate box is refitted on every drag move (`onNodeDrag` runs `fitParentForDrag` / `fitBox` / `applyBoxFit` in `ldvLaneSizing.ts`) to the union of its laid-out rectangle and the bounding box of ALL its cards plus insets (#1295). It grows as a card is dragged against an edge and shrinks back as the card is moved back, never below the laid-out size. The grown size goes on `width`/`height`, `measured` and `style`; read a box's size through `boxSize`. Create diagram exports the grown size; Reset view restores the automatic one.
- The floor is the laid-out size, not a tight fit: each lane carries `DRAG_ROOM` (56 px, `ldvLayoutShared.ts`) of spare width on purpose, and a tight fit would remove it the moment any card was touched.
- The laid-out rectangle lives on the box as `data.fitBase`, relative to the box's own origin and offset by every origin move. It cannot be read from the layout's `builtNodes` because lanes are draggable, which makes their layout coordinates stale. A re-layout or Reset view rebuilds the nodes and drops it.
- The dragged card is taken out of its lane or box for the length of the drag: `detachForDrag` on `onNodeDragStart` (page position, no `parentId`/`extent`, box remembered in `data.dragBoxId`, committed with `flushSync` so React Flow's store has the card without a parent before the next pointer move) and `reattachAfterDrag` on `onNodeDragStop`, which refits once more. `fitParentForDrag` counts the card at page position minus box position and never shifts it.
- While detached the card is lifted to `zIndex` `DRAGGED_CARD_Z` (1000) and the `zIndex` is removed again on reattach; no layout sets a `zIndex`, so removing it restores the card exactly.
- There is deliberately NO manual resize handle on a lane or box. The maintainer reviewed a version with edge and corner `NodeResizeControl`s and dropped it: a hand-set size lasts only until the next re-layout, like a card position, and the handles were chrome on every lane.
- Ticked yes/no attributes join single-select values in the LDV's "Show relationship values" suffix (#1285), e.g. `CRUD [Create · Read]`, via `relationAttributeSuffix` in `lib/relationAttributeBadges.ts`. This stays LDV-only: diagram edges keep the bare forward verb.

## Tried and ruled out
- Fitting to the dragged card only: pulling one card back would cut off another card dragged out earlier.
- Refitting the box while the dragged card stays its child. React Flow (`@xyflow/system` XYDrag) keeps its own copy of a dragged node's position relative to its parent, emits a move only when a newly computed relative position differs from that copy, and writes the copy back on release. Moving the box's origin and shifting the card under it made the copy stale: with `extent: "parent"`, a card pressed against the left edge read relative x 0 on every move, so no move fired and the box stopped growing; on release the card jumped. Small steps (under 7 px at fitted zoom) hid it, a 20 px step showed it every time.
- Detaching without a `zIndex`: React Flow draws a child at parent z + 1 and a top-level node at z 0, so the detached card slid under every card of every lane it crossed.
- A guard in the view's `handleNodeDrag` skipping non-card nodes: dead code, since `fitParentForDrag` returns the same array for a lane or a card with no box and React drops that update.
- Bracketed values on diagram edges, hand-drawn or expanded: the label is stored in the diagram XML, so it cannot follow a later attribute change in the inventory, unlike the LDV, which computes it live behind its toggle. Dropped by the maintainer.

## Watch out
- Never move a dragged node's parent origin mid-drag without detaching the node first, and anything that takes a node out of its parent mid-interaction changes its stacking order as well as its coordinates.
- The view tests call the drag handlers directly, so they can never see the stale-copy or z-order problems: only a real drag in `e2e/dependency-view.spec.ts` does. Open such a drag with two 1 px nudges: React Flow starts the drag on the first move past its 1 px threshold and measures the grab from there, so a 20 px opener leaves the card 20 px behind for the whole drag. jsdom never computes React Flow's z.
- Write the origin shift as `0 - x0`, not `-x0`: negating a zero origin gives `-0`, which leaks into node positions and fails `toEqual`.
- MUI `sx` styles are computed under jsdom, so `toHaveStyle` on a component's colours and sizes really asserts. Render under `createTheme({ palette: { mode: "dark" } })` to pin a dark-mode branch.

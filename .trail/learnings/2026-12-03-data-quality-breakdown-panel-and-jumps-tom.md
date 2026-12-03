---
title: "The data quality score explains itself through a read-only breakdown, a hover tooltip and a docked side panel; its rows jump to where a slot is filled, in edit mode"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-5a4b3ce0
scope: repo
status: active
replaces: l-24eba8cd
src: agent
touches:
  - backend/app/services/data_quality.py
  - backend/app/services/card_completeness.py
  - backend/app/api/v1/cards.py
  - frontend/src/features/cards/sections/DataQualityPill.tsx
  - frontend/src/features/cards/sections/DataQualityBreakdownContent.tsx
  - frontend/src/features/cards/sections/DataQualityBreakdownPanel.tsx
  - frontend/src/features/cards/sections/DataQualityBreakdownHost.tsx
  - frontend/src/features/cards/sections/DescendantRelationsDrawer.tsx
  - frontend/src/features/cards/gamification/StickyScoreBar.tsx
  - frontend/src/features/cards/CardDetailContent.tsx
  - frontend/src/features/cards/dataQualityJump.ts
  - frontend/src/hooks/useSyncedExpanded.ts
  - frontend/src/hooks/useEditRequest.ts
  - frontend/src/lib/dataQualityPanel.ts
  - frontend/src/lib/modifiedClick.ts
  - frontend/src/components/ClickableCardName.tsx
  - frontend/src/components/CardDetailSidePanel.tsx
---

## Decided
Discussion #1334 ("what exactly do I fill to raise the score?") and #1335 (card links as real anchors).

Breakdown
- One read-only breakdown endpoint per card (`GET /cards/{id}/data-quality`, gated like the hierarchy sub-read), computed by the same pure scorer that writes the stored score, so the two can never disagree. Nothing is persisted. `calc_data_quality_breakdown` feeds both the stored score and the endpoint; `score_breakdown` keeps the old `count x weight` sums for relations and tags so `score_card` returns bit-identical floats; met items come from `mandatory_items`, which `evaluate` is built on, so applicability has one definition. `score_if_filled` is a method computed only by the endpoint, so bulk rescoring pays nothing.
- Hover on the score shows a tooltip with the top three unmet factors and the score each would reach. A click on the score (the header ring, or the sticky bar's figure) opens the full breakdown as a narrow docked panel on the right of the card page. It stays open across jumps, saves and the next card until its Close button, and the open state is remembered per browser (`turboea_dq_panel_open`). Below the `md` breakpoint the same content opens in a temporary right drawer that closes before a jump. The panel is for everyone; only the sticky bar is TurboRPG-only. On the bar the figure is a small outlined chip-button with a trailing chevron (tooltip "Raise score"), because nobody guesses a bare figure is clickable.
- While required fields pin the score at 0, the breakdown ranks those fields first and marks them "required" instead of showing a percentage, and says what the score would be without the gate (`rankUnmet`).
- Related-card references on the card page are real anchors through `ClickableCardName`'s `to` prop, so middle-click, Ctrl-click and right-click open a tab natively. Report side panels, the search dialog and dashboard rows keep their click handlers by design. In the sub-items drawer (`DescendantRelationsDrawer`) the row name and each `via` chip are separate real links on a plain list item, never a whole-row button with chips inside. `isModifiedClick` includes Alt, the set react-router's `Link` hands to the browser.

Jumps
- A row jumps by DOM id, not route or hash: `jumpTargetFor` (`dataQualityJump.ts`) maps a factor to a tab plus an anchor; each section's accordion root carries that id; `CardDetailContent` opens the tab, asks the section to expand through `useSyncedExpanded(initial, expandOn)`, then scrolls 250 ms later (`FOCUS_SCROLL_DELAY_MS`) because the Card tab body must mount first. A hash would also have to work in the side panel, whose scroll container is the Drawer paper.
- `expandOn` is a nonce, not a boolean: clicking the same row twice must re-open a section the user collapsed in between.
- A relation slot targets its `RelationGroup` (`card-relation-<rt>-<side>`) with the Relations section as fallback, because relations load asynchronously.
- A jump also asks the target to open for editing: one request object per jump (`editOn(anchor)` for Card-tab sections, `addOn` for the Stakeholders tab), acted on through `useEditRequest(request, canAct, act)`. `canAct` is the edit right plus whatever loads after mount, so an early request is acted on once the section can. A field is focused through its edit wrapper's `data-field-key` (`focusFieldControl`). Without edit rights the jump stays expand-and-scroll.

## Tried and ruled out
- Backend-generated system to-dos (one per missing factor, auto-closed on rescore): rescoring runs in bulk on a hot path; it needs dedupe, a new to-do origin, workspace-transfer handling, and would flood Todos and notifications. Rejected by the maintainer.
- Suggested (unstored) to-dos derived live in the Todos tab: a second surface for the same data; dropped to keep it small.
- Tooltip only, no click: unwieldy for types with many fields and unusable on touch.
- Computing the breakdown client-side: the stakeholder roles' `counts_for_quality` flag is not in the types payload and the mandatory-relation applicability logic would be duplicated.
- A click-popover plus a "pin" that turned it into the panel: the pin read as "pin the bar", a hidden click target was undiscoverable, and three surfaces for one thing were two too many. A separate "Raise score" button beside the figure was too long for the bar.
- Asserting `mockNavigate` after switching a click to a router `Link`: `Link` navigates through react-router's internal hook, so assert the anchor's `href` and a `useLocation` probe instead.

## Watch out
- Keep the hosts (ring tooltip, docked panel, small-screen drawer) over one `DataQualityBreakdownContent`; never fork the body. The ring without `onOpenBreakdown` (the card preview side panel) is tooltip-only on purpose. Use `useMediaQuery(..., { noSsr: true })` for the docked/drawer choice, or a remembered panel flashes up as a drawer on a wide window's first render.
- The client-side required-field banner exempts calculated and auto (PPM) fields; the backend gate exempts only `readonly` fields. Show the backend's list, never recompute it. The admin Data quality panel's composition bar counts relations and tags as one slot each while the backend multiplies per applicable item; do not "align" the bar.
- The page's jump state carries the card id (`focusTarget?.cardId === card.id`): `CardDetail` stays mounted across a route change and `CardDetailContent` is keyed by card id, so an unkeyed jump would replay on the next card.
- The Card tab body and the Stakeholders tab unmount on tab switch and remount with the last request still in their props, so a per-instance "acted on this nonce" ref is not enough: `useEditRequest` also records handled requests in a module-level `WeakSet`, which is why `addOn` is an object `{ nonce }`. Inside an async `act()` a `findBy*` never sees the effects it waits for; find first, then `act(() => el.click())`.
- Two attribute sections whose names slug alike share an id; the first wins the scroll.
- A modified click on a real link in jsdom logs "Not implemented: navigation": add a `document` click listener that calls `preventDefault()`. A chip with `onDelete` rendered as a link must `preventDefault()` in `onDelete` (MUI only stops propagation). A relation type mandatory on both ends of a self-referencing type gives two factors with one key, so React keys must include the side.
- Card-section tests that mock react-router wholesale with only `useNavigate` leave `Link` undefined; use `importActual` partial mocks.

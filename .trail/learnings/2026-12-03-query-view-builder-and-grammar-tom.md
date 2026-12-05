---
title: "Query views: a server-evaluated multi-hop grammar built in the inventory's path strip or through MCP, combined as AND lines and OR groups, with branches dropped"
author: Tom
date: 2026-12-03
branch: sync/upstream-2.229.0
cost: { minutes: 5, tokens: 5000 }
id: l-20e3c46b
scope: repo
status: active
replaces: l-a74f1c35
src: agent
touches:
  - backend/app/services/card_query.py
  - backend/app/services/card_query_matches.py
  - backend/app/services/workspace_io/remap.py
  - backend/app/services/dashboard_query.py
  - backend/app/services/lifecycle.py
  - backend/app/services/portal_card_filters.py
  - backend/app/api/v1/cards.py
  - backend/app/api/v1/bookmarks.py
  - mcp-server/turbo_ea_mcp/server.py
  - frontend/src/features/inventory/QueryPathStrip.tsx
  - frontend/src/features/inventory/QueryConditionPopover.tsx
  - frontend/src/features/inventory/queryDraft.ts
  - frontend/src/features/inventory/querySet.ts
  - frontend/src/features/inventory/viewApply.ts
  - frontend/src/features/inventory/InventoryPage.tsx
  - frontend/src/features/inventory/InventoryFilterSidebar.tsx
---

## Decided
Origin: discussion #1366 (chained relation queries with a filter at each hop, saved as a view).

Grammar and evaluation
- A small condition grammar is stored on a saved view (keys, never ids, except card ids and tag ids, which follow the workspace transfer id maps) and compiled server-side to nested EXISTS clauses. One evaluator feeds the cards list, the counts endpoint and the OData feed (`card_query.py`); dashboards share the relation join (`relation_exists`, `relation_join` in `dashboard_query.py`), each passing its own read-scope mode for the far card (module for dashboards, inventory for query views).
- Semantics are decided once in the service: any-vs-all at a hop, direction on self-referencing types, whether archived cards break a chain. A hidden card in the middle of a chain breaks it for that reader. Limits: 6 lines (`MAX_LINES`), 3 hops deep per line, 12 hops over all lines.
- A view holds a stack of whole query lines. Lines in a group are joined by AND (`all_of`, one shared start type); groups are joined by OR (`any_of`, a group may start from another card type). A plain query is unchanged, so stored views and MCP calls keep working. The view's stored card type is set only when it lists one type; the server derives type and fields from the query (`view_fields_for_query`). While a query is sent, the request's `type` comes from the query alone.
- A query node can name specific cards (start card and every hop, with an "include sub-cards" switch on hierarchical types) and tags (grouped by tag group, any tag within a group, every group must match). There is no "(empty)" for tags: it would need a group id, which has no transfer map.
- Picked cards are checked (existence, type, the writer's read scope) only when a view is saved. Reading a view checks nothing: an unknown, wrong-type or hidden pick matches no row, so a reader cannot tell hidden from missing. A collaborator editing a shared view keeps the owner's picks; only new ids are checked against the editor's scope. On import, `rewrite_card_query_ids` (`workspace_io/remap.py`) maps card and tag ids; unknown ids are dropped and counted as unresolved. A negated hop whose picks all vanish is removed, a positive hop just loses the condition: a dropped pick widens a view, never silently narrows it.
- Lifecycle phase at a hop is compared as text in SQL after a format check, never cast to a date (one malformed value would fail every request); the reference date is bound from Python in UTC (`current_lifecycle_phase_sql`).
- An MCP update to a query with another start type resets the view's filters and grouping; the same start type keeps them. The sidebar's metadata dialog never sends the query; the strip saves it.

Authoring
- The web UI authors queries: "New query view" in the Views tab opens the path strip (`QueryPathStrip.tsx`) above the grid in edit mode, and a pencil on a saved view (owner or edit rights, manage-views permission) reopens it; the grid is the live preview. MCP writes the same grammar (`query_cards`, `save_inventory_view`, `list_tag_groups`), so an MCP-authored view is just a view with an MCP badge (`created_via` is only a badge).
- Each line is a single chain: one hop per card, any conditions per card, a "has no" toggle per hop. A circled plus under a group asks AND or OR; an x removes a line.
- Starting a new query view treats a selected card type as a filter: with anything active (type, facet, column filter) a confirmation appears, Start clears everything and the strip opens on "Choose a type"; with nothing active it opens straight away. Cancel restores the whole prior filter state (`draftRestoreRef`); saving keeps the clean slate; the pencil on an existing view clears nothing.
- A condition with no value yet is left out of the preview request and the rest of the chain is still sent (`sendableQuery`); a draft with no start type is not sent at all, the grid falls back to the ordinary filters.
- The inventory holds back its first card request while a saved view is resolved (`viewPending`), so a `?view=` link or a remembered query does not run with the wrong filters. An unknown or unreadable view falls back to the user's remembered filters. Changing the type facet away from the query's start type leaves the query view.
- Clicking a card-type pill in the query string shows the cards behind a match as a column named "{Type} · matched". The choice is saved with the view (`columns` entries `via:<line>:<hop path>`). Matches are asked for the rows loaded in the grid (`ids` in `POST /api/v1/cards/query/matches`), so search, archived rows and list filters never make the columns disagree with the grid. The switched-on columns belong to the page (`viaSelection`), never the column picker; stale `via:` filter, sort and width entries are stripped (`stripViaLayout`, `pruneViaKeys`). A row lists every matching card at that step; it does not say which card leads to which.

## Tried and ruled out
- A visual report designer: the owner only invests where a well-maintained MIT component exists, and none covers path/chain queries (react-querybuilder is a boolean tree and duplicates the filter facets; react-awesome-query-builder's MUI package has had no stable release since 2024; AG Grid Advanced Filter is Enterprise and filters loaded rows only; Popoto and Vaquita are GPL).
- Apache AGE / Cypher in Postgres: changes the DB image, unsupported on several managed offerings, bypasses the ORM and `CardReadScope`; two to four hops are plain joins.
- Answering with the MCP read tools: they hop card by card, so the answer is not reproducible, not shareable, not a widget. A dashboards KPI that counts a saved view would store a bookmark id in a widget config and break on transfer.
- Branches hanging from a card (first a column grid, then lines joined by drawn connectors): they mixed an extra condition on one card with a second query whose results are added; the maintainer's own example ("Application uses IT Component" OR "Organization uses Application") could not be drawn. An OR inside a chain (`related_any`) equals two lines. Horizontal scrolling and connector routing were unnecessary once nothing connects two lines.
- Keeping queries MCP-only once a builder existed: two authors for one grammar is fine, two rules for who may edit is not.
- Storing tags as group id plus tag ids (group ids are matched by name on import, no id map); leaving an unresolved tag id in an imported query (the view would refuse to open).
- Checking picks with the reader's scope on every read (a shared view would not open for a reader who cannot see a pick), or existence without scope (a 400 for missing next to a 200 for hidden is an oracle).
- Sending no query while a condition is empty: the grid showed everything and the count lied.
- Keeping a single selected type as the new draft's start type: the user expected the confirmation and an empty chooser.
- A `listed` flag on a hop, a matches endpoint taking only `{query}` with a row cap, a "Matched via" section in the Columns tab, a column titled with the relation verb: each added a second control or disagreed with the grid.
- Casting lifecycle dates to a date in SQL; letting dashboards and the card query each build their own relation EXISTS.

## Watch out
- Match node keys are positional (`<line>:<hop path>`); lines are numbered across `any_of` groups and negated hops keep their index slot. Compute them on exactly the query object that is sent (`matchNodes`, `matchKeyAt` in `querySet.ts`).
- `.distinct()` and the relation-type condition in `relation_join` each have a dedicated test (a diamond path, two relation types on one card pair). Keep them.
- Two requirements on the same card in the middle of a line cannot be built in the builder; an assistant writes them through MCP as sibling hops and the strip shows them inline.
- When an import cannot find the cards picked on a line's start card, the line lists every card of its type; inside an OR group that adds the whole type. Kept on purpose, pinned by a test, counted in the import report.
- The inventory rebuilds its Filters object key by key when restoring a saved view, so a new filters key must be carried through restore, save-as, prefs and deep links or the first manual re-save strips it.
- The Bookmarks transfer section lists the query column as id-bearing; the pinned known-sections test and the id-free allowlist changed with it, which the Guard Ratchet flags for a maintainer label.
- Removing an English i18n key means deleting that line from all ten locale files in the same change; the translate pass only adds keys.
- Impossible calendar dates count as a phase in SQL but not in Python; the parity test leaves them out on purpose.
- Lines in the builder need stable keys (`useLineIds`): with index keys, removing a line hands its open condition editor to the next one. The card picker opens from inside the condition popover on purpose; closing the popover first would delete the still-empty condition.
- Card names on the strip come from one fetch per strip mount through the shared by-ids fetcher; withheld ids render as "(hidden card)".
- The grid shows start cards; its relation column still lists every related card, not only those matching the hop condition.

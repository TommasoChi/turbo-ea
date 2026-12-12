# T5 — Sync and formatting in the native ArchiMate editor

**Status** Owner-approved scope, 2026-12-12. This document and the [implementation plan](../plans/2026-12-12-archimate-native-sync.md) describe T5. They do not authorize a release.

**Baseline** [Fork main after #159](https://github.com/TommasoChi/turbo-ea/tree/0bb5446ec08098ca05bcac983b984c4de955b5ec) and [upstream main](https://github.com/vincentmakes/turbo-ea/tree/46e49c8796517314fb3701ed031bfba5de937a02). The last upstream change since `624b9d0a2` affects only the Dockerfile.

## What changes for the architect

Open an existing **native ArchiMate** diagram and press **Sync**. The editor shows what has changed in inventory, which shapes or lines have a different mapping, and which drawn relationships could become inventory relations. Review each proposal, inspect its direction, then confirm only the selected operations. An ordinary save never creates an inventory relation.

The linked card summary stays read-only even for users who can edit the card. **Open card** opens the standard card panel, where card permissions determine which fields can be edited. Saving the diagram or accepting a Sync label change never updates card fields. ArchiMate properties belong to the diagram.

The example uses a linked Application named *Billing* on the canvas and *Billing Cloud* in inventory. The drawn Serving line goes from the application to *Vendite*. The configured inverse `relOrgToApp` records **Vendite uses Billing Cloud**. The user accepts the rename and creation but leaves the Hardware shape change pending. The result is one rename in the drawing and one new inventory relation with its link stored in the same commit.

### Mockup requested by the owner

[Interactive mockup](2026-12-11-archimate-native-sync-design-assets/mockup.html) · [Review panel](2026-12-11-archimate-native-sync-design-assets/review.png) · [Confirmation](2026-12-11-archimate-native-sync-design-assets/confirm.png)

![Native editor with two of three changes selected](2026-12-11-archimate-native-sync-design-assets/review.png)

![Final confirmation of one diagram edit and one new inventory relation](2026-12-11-archimate-native-sync-design-assets/confirm.png)

The Italian prototype is local and uses illustrative data. Open it with no selections, tick the first and third rows and choose **Riepilogo** to reproduce the images. **Indietro** preserves the selection. **Annulla** discards the review. **Conferma** applies only the selection. Reopen Sync to review the remaining Device proposal. The existing editor toolbar is context in this prototype. Only Sync interactions are simulated.

### Appearance and relationship names

[Interactive formatting](2026-12-11-archimate-native-sync-design-assets/format.html) · [Object](2026-12-11-archimate-native-sync-design-assets/object.png) · [Relationship](2026-12-11-archimate-native-sync-design-assets/relationship.png) · [Filtered view](2026-12-11-archimate-native-sync-design-assets/filtered.html)

![Object border and text controls](2026-12-11-archimate-native-sync-design-assets/object.png)

![Right-click menu and a moved vertical relationship name](2026-12-11-archimate-native-sync-design-assets/relationship.png)

![Filtered read-only diagram](2026-12-11-archimate-native-sync-design-assets/filtered.png)

The prototype demonstrates formatting on *Billing Cloud* and the *Serving* connection. It uses example data and resets on reload. The filtered screen illustrates the result of a restricted read. Neither mockup contacts the product.

### Five independent formatting examples

[Open the interactive comparisons](2026-12-11-archimate-native-sync-design-assets/compare.html). Each tab isolates one requirement. The left drawing is the reference and the right drawing responds to the controls. The fourth tab supports dragging and keyboard nudges. Use the [full diagram](2026-12-11-archimate-native-sync-design-assets/format.html) to combine changes and try the context menu. The examples demonstrate proposed interactions, with no storage or inventory calls.

**1. [Object border](2026-12-11-archimate-native-sync-design-assets/compare.html#bordo)** — Change only the border. Compare the fill, glyph and label.

![Object border before and after](2026-12-11-archimate-native-sync-design-assets/compare-bordo.png)

**2. [Relationship line](2026-12-11-archimate-native-sync-design-assets/compare.html#linea)** — Change stroke and arrow colour together. Compare endpoints, route and label.

![Relationship line before and after](2026-12-11-archimate-native-sync-design-assets/compare-linea.png)

**3. [Object text](2026-12-11-archimate-native-sync-design-assets/compare.html#testo)** — Choose Georgia, 28 px, purple, bottom right. Exercise all nine combinations of the two alignment controls.

![Object text before and after](2026-12-11-archimate-native-sync-design-assets/compare-testo.png)

**4. [Relationship name position](2026-12-11-archimate-native-sync-design-assets/compare.html#posizione)** — Drag Serving away from the midpoint without rotating it. Check the same connection, then recenter.

![Relationship name position before and after](2026-12-11-archimate-native-sync-design-assets/compare-posizione.png)

**5. [Relationship name orientation](2026-12-11-archimate-native-sync-design-assets/compare.html#orientamento)** — Select with the left button and choose Vertical in the properties panel. Verify the same value in the right-click menu and switch back without rerouting.

![Relationship name orientation before and after](2026-12-11-archimate-native-sync-design-assets/compare-orientamento.png)

## Native formatting

Use DrawIO as a visual reference for the properties panel and movable labels. Reuse the fork's native properties panel, diagram-js command stack, renderer and routing menu. These edits change just the selected appearance in the current view, including when a second occurrence refers to the same model object. No changes to the card, inventory relation, shared shape mapping, global palette, relationship type or direction.

| Selection | Controls and behaviour |
|---|---|
| Standard or custom Enterprise Object | Keep Fill as it works today. Add an independent RGB border colour for the outline and outline details. Preserve the glyph, grouping dashes, junction symbols and linked-card badge. |
| Object name | Set font family, size in px and text colour. Choose left, centre or right independently of top, middle or bottom. Apply to the name inside the object. Preserve the linked name caption, child objects and notes. A symbol with no name area has no name controls. |
| Relationship | Colour only this line and its own end markers. Preserve open arrowheads, filled or hollow diamonds, dashes, endpoints and bends. Separate differently coloured markers of the same kind. |
| Relationship name | Drag the existing text freely with the left button. A plain left click still selects. Double-click still edits the name. A drag moves only the name, never the line, its bends or endpoints. Escape cancels the gesture. |
| Right-click on the line, its handle or its name | Keep **Straight** and **Orthogonal** together. In a separate **Relationship name** group choose **Horizontal** or **Vertical**. **Recenter** clears only the name offset. Changing the route never rotates the name. With an empty name disable name actions until named. |

A left click selects the relation. In its properties panel offer **Horizontal** and **Vertical** directly, backed by the same state and command as the context menu. Left-clicking the canvas label never rotates it. Disable both controls when the name is empty. Expose the same menu to keyboard users from the relation properties panel. Permit arrow-key nudges on the focused name, in diagram units, without moving the connection. Preserve selection and direct editing on a click without dragging. Use the existing drag threshold. Show the current values, handle mixed selections of the same kind without overwriting untouched fields, and retain existing behaviour for mixed kinds. A style reset clears only that appearance's overrides. Resetting the relationship leaves its routing intact.

Use the current native defaults when no override exists, including current alignment below the header for nested shapes. Use a short local list (Arial, Georgia, Verdana, Courier New), fallback to sans-serif and accept integer sizes 8–48 px. Measure wrapped text using the actual font. Reserve space for the glyph, header, linked caption and children. If space runs out, truncate within the available area and expose the full accessible name, without resizing or changing the stored string. Preserve the user's explicit alignment where space permits. A pending shape or line keeps its chosen colours under the transient opacity. Text stays fully opaque.

The label anchor is the existing renderer's route midpoint plus a signed offset in diagram coordinates. Convert pointer coordinates through the canvas transform. Recompute the midpoint after a move, reroute, bend or Sync reversal. Keep the offset in the canvas axes. Vertical rotates the whole name 90 degrees counterclockwise about the same anchor, independent of edge direction. Default is horizontal, offset zero. Moving a label leaves the model relationship and its ID intact. Commit one undo step per gesture or confirmed style action. Undo/redo, save, reopen, SVG export and native XML export/import preserve the result. Unchanged values cause no dirty state. No formatting command is available during Sync review or in a filtered view.

### Appearance persistence

Reuse Exchange node `style.fillColor` and `style.lineColor` and connection `style.lineColor`. A single optional reserved model string property (`propid-turboea-viewAppearance`, name `turboea:viewAppearance`) follows the existing orthogonal-connections property pattern. Store compact versioned JSON, keyed by view ID and then by node or connection occurrence ID. Example with optional fields shown below.

```json
{"v":1,"views":{"id-v":{"nodes":{"id-n":{"font":"Arial","size":26,"color":[21,68,110],"horizontal":"left","vertical":"middle"}},"connections":{"id-c":{"dx":-80,"dy":62,"orientation":"vertical"}}}}}
```

For a standard element occurrence, the optional `nodes[id].localName` string stores a plain-text display override under the view ID. Set it only from an approved inventory rename or a local editor change. When equal to the shared name omit the override. Direct editing of a locally named occurrence edits that label. A style reset preserves it. Clear it when relinking to another card. Never expose this label in a filtered projection. Use the same fallback in rendering, SVG, status and preview. Preserve it in Exchange, Undo and Redo. Omit unset fields and empty groups. Preserve untouched views. Remove orphan overrides when deleting the occurrence and restore them on undo. Validate known fields, enums, view and occurrence membership, three integer RGB channels 0–255 and finite offsets within ±100000 diagram units on client and server. An absent offset component is zero. Reject unknown or duplicate keys at every level of this reserved v1 property, invalid references, unsupported versions and malformed values on import or write before replacing existing data. Exclude the reserved field from generic property editing. Do not copy raw CSS, markup or remote font URLs. Other Exchange consumers can ignore the optional property. The complete XML participates in stale-save detection. A style edit by itself never creates a Sync proposal.

**Custom objects.** Preserve the existing `viewIO.ts` Exchange representation. A custom Enterprise Object is serialized as a Label, with its text, bounds, parent and occurrence ID. Preserve its manually chosen border, fill and text overrides across reload, export/import and Sync by allowing this Label occurrence in the same view's `nodes` appearance map. For a Label only, also allow RGB `border` and `fill` in that entry, since it lacks a standard node style carrier today. Render these overrides on the resulting note. A plain note without overrides is unchanged. Restoring a custom registry type or icon from a Label is outside T5. Never infer an Enterprise Object or an inventory link from a label or style. Cover a styled custom object and an unrelated plain note in one round trip.

## Restricted diagrams

**Owner decision** — An authorized viewer who loses access to a referenced card can still open a filtered, read-only view. A caller denied the diagram itself still receives the usual denial. Before returning any native document, including a retry, inspect every model element and relationship under the current identity, including definitions with zero drawn occurrences and all inactive views. Resolve all their inventory references before returning a full document. Apply this boundary to detail, ordinary write responses, replay, MCP and extension reads. For list responses use the same classification in batches. Withhold stored thumbnails, original titles, descriptions, card counts and association IDs on restricted native rows. Use a generic title and no preview image. Never return the saved thumbnail in a filtered detail or substitute it for the projection. Use the existing card scope in batches. For an inaccessible card (including an unresolved card reference), or an inaccessible relationship with protected endpoints, never deliver the source XML to the client. A removed relation whose two endpoints remain readable can still be handled as unavailable in normal Sync, without returning details of the removed row.

**Owner decision** — A private database association absent from the entire native XML model, including undrawn definitions, does not by itself restrict the drawing. Filter the returned associations via CardReadScope and retain private links on save. Include every persisted association in the server digest.

Keep the existing publication `access_mode` field separate. Return HTTP 200 on the authorized diagram detail GET with `native_access: "filtered"` and a dedicated `filtered_view` for the first view. Omit source data, write digest, raw names/descriptions, original IDs, associations and counts. Use a generic title. Build a safe server projection with fresh presentation IDs, geometry, validated styles and current scoped labels for visible linked objects. Draw only verified readable relations between retained endpoints, using their approved display names. Drop hidden subtrees, incident edges, unverified objects, free text, arbitrary metadata, other views and orphan styles. Preserve relative positions without showing gaps as placeholders. An empty safe projection shows a generic read-only empty state. A full native detail response includes `native_access: "full"`, the existing data and digest, and `native_can_write` from the current viewpoint’s manage permission. Reading the full diagram alone never enables writing. This flag grants no rights over card fields. After a denied save, keep automatic writes suspended even if the full document is still readable. Require an explicit recovery action. DrawIO responses are unchanged.

**Viewer entry.** Include `native_access` on native diagram list rows. In the existing Business, Application and Technology layer lists in `DiagramsPage.tsx`, clicking a filtered row opens a read-only dialog in place, using the existing GET and checking the actual viewpoint's view permission. No navigation to the admin editor or new route is needed. A stale list result never grants access. Close the dialog and refresh the list on restored full access or denial. Keep Resources, the admin editor route, normal full-document entries and manage-only controls under their existing gates.

`filtered_view` contains only `nodes` and `connections` arrays. A retained node carries a fresh presentation `id`, optional surviving `parent_id`, native `element_type`, safe `label`, integer `x,y,width,height` with positive dimensions, and optional validated fill, border and text style as defined above. A retained connection carries its own presentation `id`, source and target presentation IDs, verified relationship kind, applicable Access or directed flag, safe label, ordered integer bend points and optional line colour, label offset and orientation. Compute markers from the native kind and flags. No arbitrary SVG, font string, URL, source ID, raw properties or hidden geometry. Identities live for one response only. Use this same typed projection for the editor fallback and the layer-list dialog.

Render the projection with a read-only canvas and a short notice. Allow pan and zoom. Omit editing, import, export, Sync, autosave and undo. On reopen validate access before reading a queued submission. Clear pending local data and any previous full canvas on entering filtered mode. Reject writes and Sync (including receipt replay) under restricted access with a generic 404, no XML or protected summary. On a change of identity or effective permissions in `useAuth`, or a native access denial, suspend edits, hide the full canvas and recheck the diagram detail. On return to a visible browser tab, revalidate access once to catch a changed card scope without a role change. Cancel prior requests and ignore stale results. Retain unsaved edits if the recheck still grants full access, without silently overwriting a changed revision. On a network error keep the canvas masked and offer Retry. Only mount the filtered projection after discarding prior protected content. Full-artifact readers that cannot represent a filtered view must withhold the artifact. Restoration of permission and a new authorized load restore editing subject to the normal manage gate. The projection is never saved over the source diagram.

## What the fork already provides

| Delivery | Keep | T5 addition |
|---|---|---|
| [#138](https://github.com/TommasoChi/turbo-ea/pull/138) and [#149](https://github.com/TommasoChi/turbo-ea/pull/149) · [dependency design](2026-12-09-archimate-dependency-view-design.md) | Report and card create native Exchange diagrams with reviewed positions, card IDs and native line semantics. Local XML identifiers such as `id-relation-1` are model identifiers. | Offer explicit matching to inventory relationships on reopen. Never infer an inventory UUID from a model identifier. |
| [#154](https://github.com/TommasoChi/turbo-ea/pull/154) · [shape defaults](2026-12-11-archimate-colors-shape-preview-design.md) | Card Types and Card Mapping share the All/subtype preference. The palette derives from All. | Read the existing preference for proposals. Preserve manual fills, available alternatives and admin defaults. |
| [#158](https://github.com/TommasoChi/turbo-ea/pull/158) | Browser coverage of shape selection, palette, optional lookups and Viewer restrictions. Isolated manual capture. | Reuse fixtures and safety checks. Add distinct editor journeys and captures. |
| Current native editor | `ArchimateModeler.tsx` uses `DiagramSyncButton` to call `refreshInventory` for linked cards. The engine is diagram-js. | Keep load-time metadata refresh. Open the review from that same button. Preserve normal card linking and editing outside review. |

Keep the current ArchiMate 3.2 relationship matrix, native element registry, configured mappings and Exchange 3.1 vocabulary. Existing default names and colours are instance data. T5 adds no version selector, ArchiMate 4 registry, palette reset or metamodel migration. **DrawIO and Standard ↔ ArchiMate conversion arrive through the future upstream merge.** Do not add a DrawIO command, XML conversion or a second rendering engine here.

## Step 0 — Upstream reuse

Compare the pinned Git objects before implementation. Upstream paths below are relative to `frontend/src/features/diagrams/`. The fork has additional behavior. Keep the existing shared files in place and add the native adapter under `frontend/src/features/archimate/`. The reference names and their tests are part of the merge contract.

| Source and tests | Decision for T5 |
|---|---|
| `relationSync.ts` · `relationSync.test.ts` | Reuse the fork's `relationCreatePayload` for a draft's direction and permitted attributes in the client preview. Pass only the attributes the server preview permits. This helper copies values and cannot authorize them. Its input is structural and its DrawIO import is type-only. Retain the fork's `storedRelationReversed`. Only the server derives write targets. No generic relation POST from the editor. |
| `staleCheck.ts` · `staleCheck.test.ts` | Reuse `fetchInventoryState` for batched canvas refresh where needed. Its tests are identical at the two pins. Retain the fork's `fetchRelationsByCardIds` implementation. Adapt stale and withheld cases to native IDs. Preview uses the server plan and never repeats that browser fetch. |
| `DiagramSyncPanel.tsx` · `DiagramSyncPanel.test.tsx` | Retain upstream grouping, accessible actions and interaction cases. Use a native panel for a single transaction with per-row choices. Preserve the fork's Data Object subtype guard and existing DrawIO props. |
| `expandChildren.ts` · `expandChildren.test.ts` · `DiagramEditor.notationLines.test.tsx` | Adopt the reversed-end and flow-change test vectors. Use native model ends and `resolveRelation` for actual semantics. Arrowheads and flow markers alone do not define native direction. |
| `notation.ts` · `notation.test.ts` · `drawio-shapes.ts` · `drawio-shapes.archimateLines.test.ts` | Reuse pending-line and retained-meaning cases. Render through `ArchimateRenderer` and `nativeAppearance`. Leave upstream's mxGraph styling and ArchiMate 4 `archimate_inverse` lookup to the upstream merge. |

## Review and confirmation

| Group | Proposed action |
|---|---|
| Inventory → diagram | Show the saved label and current readable inventory name, plus stale or unavailable references. |
| Mapping → diagram | Show current and proposed native shape, relationship type, Access mode and direction. |
| Diagram → inventory | Show the drawn meaning and inventory verb in stored direction, attributes, and whether the operation creates a row or links an existing one. |

Start with every row unchecked. Blocked rows retain a reason and cannot be submitted. With no selection, disable the summary button. Multiple matching relation types require an explicit choice. Show each localized verb and both ends. Recompute dependencies for every change of selection or choice. Never silently add dependent operations. Confirmation displays separate counts of diagram-only changes, existing links and new inventory relations. A create or link includes its XML linkage and counts once. Cancel never submits Apply.

## Native synchronization states

Status is derived from saved native properties and a successful current scoped inventory check. A failed request produces an unknown state with Retry, rather than a conclusion that a card or relation was deleted.

| Item state | Appearance | Available action |
|---|---|---|
| Linked and current | Full opacity | Open its linked readable inventory resource. |
| Eligible drawn relationship without an inventory relation link | 50% stroke opacity and an accessible pending label | Review and create or link through Sync. |
| Standard element without a card link | 50% body opacity and an accessible unlinked label | Use the existing Link to card or Create a card command. Sync does not create a card implicitly. |
| Linked element or relationship with a detected difference | 50% shape/line opacity and a stated reason | Accept a compatible update, keep the current drawing, or exclude it from this sync. |
| Removed inventory relationship with both endpoints readable | Pending appearance with a generic unavailable status | Preserve the line pending a decision. A hidden or unresolved card instead triggers the filtered read-only view, outside this table. |
| Annotation, junction, grouping decoration or explicit diagram-only relationship | Full opacity with diagram-only status where relevant | Edit as diagram content. |

Text remains readable. Opacity is applied to the shape body or relationship stroke and markers, with a matching status label or tooltip. It is not applied to the whole DOM/SVG group. Status is never conveyed by color or opacity alone.

A user can mark an unlinked relationship as diagram-only. For a linked row, detachment requires the explicit detach action and never deletes the inventory relation. The line then leaves the pending-create queue and returns to full opacity. This is diagram metadata, not an inventory write. Persist this intent so reopening does not offer it again.

## Inventory to diagram

Fetch linked cards and their relations in batches through the existing ID helpers and CardReadScope, including current status information where authorized. The ordinary editor load and existing Sync metadata refresh preserve model names and native types. Opening the new panel performs an explicit refresh and builds a review.

**Owner decision** — Follow DrawIO's per-cell rename. Compare each occurrence's displayed label (local name if present, otherwise the shared element name) with the readable inventory name. Offer one `refresh_name` per differing node in the editable view. On acceptance copy the current inventory name only to that occurrence. Never update the card, shared model name, siblings or another view. Keep the diagram's chosen label until accepted. Diagram manage and card read access suffice for this presentation change. The existing separate permission checks for inventory relations remain in force. An archived card, a missing card or a removed inventory relation does not cause automatic removal from the drawing or restoration in inventory. Show a readable diagnosis only when the scoped API can establish it. If a referenced card is inaccessible or missing, the restricted-diagram rule takes precedence. Do not mount the editable drawing or offer a per-item diagnosis.

For an unavailable relation with readable endpoints, the author can explicitly detach its inventory reference and keep it diagram-only. Recreating it is a separate creation choice in a new review, subject to current authorization. No automatic recreation from a vanished ID. To opt in again, select an eligible diagram-only relationship and use **Include in Sync** in its properties panel. This reversible diagram-only command clears all three reserved values, persists through ordinary save, and restores the unlinked pending state. Only a later explicit review can create or link inventory.

Retain positions, dimensions, nesting, bends, notes, text styles and manual fills during inventory refresh. New inventory neighbors are not automatically expanded onto the canvas.

## Mapping to diagram

Only an explicit selected mapping-update row changes native types or relationship semantics.

- Read the same Enterprise Object scopes as Card Types, Card Mapping and the dependency view. Use the exact subtype scope when it exists. Only an absent subtype scope inherits All. An existing scope with no eligible candidates blocks remapping and leaves the drawing intact.
- Follow #149's `reviewLdvArchimateSnapshot` and `reviewed_shapes` in that order of operations. First resolve the shared mapping before filtering for the viewpoint. A sole eligible mapping or the eligible explicit default wins. Clearing a default in either admin surface retains the associations.
- Then intersect the selected scope's candidates with the viewpoint's allowed objects. Propose the resolved winner automatically only if it survives. If the mapping was ambiguous or the winner is excluded, require an explicit diagram-local choice even when just one allowed alternative remains. With none, block remapping and preserve the drawing. A diagram choice never writes back to the shared default.
- Reuse `nativeAppearance.ts` for preview colours. Applying or restoring a type palette alone creates no semantic proposal and leaves manual diagram fills intact. Revalidate the chosen scope, candidates and resolved shape on Apply. A concurrent change that affects the reviewed meaning requires a fresh preview.
- Offer the current preferred shape as a proposal. A valid diagram-local alternative stays valid and can be kept.
- Check every proposed element against its viewpoint and every affected relationship against the native relationship matrix.
- Preserve the stored relationship type, native ends, Access mode and directed Association flag until the corresponding row is selected.
- Use `resolveRelation` rules for reversal and Access. Access follows its active-to-passive mapping and its configured fixed or CRUD-derived mode.
- Changing direction reverses the ordered bend list and reconnects the view connection to the corresponding existing nodes. Positions and user routing stay geometrically equivalent.
- A mapping proposal which would invalidate a relationship requires resolving or excluding the dependent proposal. Exclusion leaves the existing model unchanged. No relation disappears silently.
- If an object is shared with another view in the Exchange file, reject structural remapping of that object in this first-view editor. A `refresh_name` acts only on the chosen occurrence and remains available across shared views. Preserve every other occurrence. Apply this guard to every action that changes shared semantics, including `link_existing` adopting a different Access mode, direction or directed flag. Check all occurrences before proposing it and again before commit. Pure first-view visual edits and linking already matching semantics are allowed.

Applying mapping changes stays local to the diagram. It does not redefine the metamodel or change an existing inventory relation.

## Diagram to inventory

Only an explicitly reviewed relationship between two standard elements linked to readable inventory cards with status ACTIVE is eligible. Preview and apply check this status explicitly, since CardReadScope and the existing generic relation endpoint do not imply ACTIVE. Apply repeats the status check after endpoint locks. An authorized card archived after preview returns 409 sync_card_archived. A hidden endpoint retains the generic 404, regardless of archive state. A line to a note, unlinked object, junction or another relationship stays diagram-only. Container nesting itself never creates an inventory relation.

The candidate inventory relation types must be visible, allow the ordered card-type pair and resolve through the current mapping to the reviewed native relationship semantics. Include direction, Access mode and directed Association in the comparison. Several inventory relation types may share the same ordered pair.

For a new relation whose type derives Access from CRUD attributes, the review collects the actual CRUD values and displays their resulting native Access mode. A broad ReadWrite meaning does not guess whether create, update or delete applies. Honor required attributes, available options, cardinality, per-card restrictions and the existing protection of cost attributes. Costs are never pulled into a diagram or preview for an unauthorized reader.

The two inventory IDs are stored in the relation type's direction. Reversed Serving and self-type pairs receive explicit regression cases. Different drawn view connections can reference one model relationship. Synchronize once per model relationship, and associate all its view connections with the result.

Validate the whole selection as a set. Group equivalent normalized tuples before checking capacity. Share the effective-date and source/target rules of `api/v1/relations.py::_require_cardinality_room` with the bulk path. For each type, count existing effective rows plus distinct proposed creates. A 1:n or 1:1 type permits one row per source and 1:1 also permits one per target. An exact link consumes no extra slot. Validate the final Organization graph and attribute schema for all selected creations, including restricted cost writes. Preview flags invalid combinations. Apply rechecks the aggregate under locks and returns 422 for a selection invalid in the reviewed state, 409 for changed occupancy, and never commits a subset. Keep other endpoints' behaviour intact.

Before create, resolve the exact tuple `(relation type, source card, target card)` under the normal inventory locks.

- An existing matching row is linked without updating its attributes, description or lifecycle.
- If that row's semantics conflict with the drawing, show the differences. The user can adopt its current compatible semantics into the drawing or leave the relationship pending. This feature never overwrites that row.
- A future or expired row with the same identity is shown as outside its current effective period. Keep it unchanged and require a separate inventory lifecycle edit before synchronization.
- If absent, create a relation through the shared write service with the reviewed permitted attributes. Its lifecycle starts with the existing default, effective now.
- Two distinct model relationships selected for the same tuple in one review share a single planned relation and creation event when attributes agree. Conflicting attributes block confirmation with 422. Count one creation and persist both links. Two requests or two diagrams racing on the same tuple ultimately link the same inventory row. The loser of a stale absent-row preview returns 409 and offers a refreshed link-existing review. The sorted endpoint NO KEY UPDATE locks already used by upsert_relation serialize conflicting generic tuples before find_relation. Retain the specialized BO advisory locks as well. Use create_only=True for Sync so a reused row can never be merged or recalculated by this operation. No new generic advisory-lock layer or inventory unique constraint is required.

Deleting, reconnecting or undoing a drawn relationship only changes the diagram. A user reconnection to a different model endpoint clears the inventory ID, type and linked intent in the same reversible command. Undo restores the original endpoints and link. A routing-only change or a confirmed semantic reversal of the same inventory tuple retains the link. Sync offers creation or linkage for the new drawing, with no deletion or endpoint update of an existing inventory relation. Such inventory edits remain separate explicit operations outside this feature.

## Save, confirmation, conflicts and retries

Use the two POST contracts below under the native ArchiMate API. Preview is read-only despite using POST to carry the snapshot, and writes no diagram, relation, audit success or receipt. Do not retain a database transaction while the user reviews.

Use one save queue for model, display, name and description PATCHes. Before async thumbnail generation capture XML, display data, diagram identity, edit generation and digest together. Check the generation, authorization context and current digest again immediately before sending. Drop superseded work, enqueue the latest dirty snapshot, and ignore late responses from another diagram or identity. Opening the panel cancels the debounce, drains this queue including metadata saves and persists any remaining dirty drawing first. A failed save keeps the panel closed with Retry. Freeze editing, metadata changes, autosave and undo/redo throughout review. Before submission Cancel releases the freeze. Once submitted, closing the panel or reloading never releases a pending or uncertain Apply. Keep a blocking recovery notice with Retry until the server confirms the result or definitively rejects it. A retry reuses the saved body and UUID. Recheck access first. A denial clears protected state as specified above. A stale result requires a fresh authorized load before editing. On success install the canonical state before unfreezing. No background query applies a previous review to a changed model.

The request carries the frozen saved XML, selected operations, expected diagram digest and a submission UUID created on first confirmation. Both endpoints require the snapshot XML to match the persisted XML for that digest. The server builds proposed XML by applying only the confirmed operations to the saved snapshot. A different snapshot requires a new save and review. The server independently derives card and relation references from validated XML and checks that every operation belongs to the reviewed editable view. Reject extra client IDs or writes unrelated to the model.

Preview supplies a fingerprint of the inventory, mappings and viewpoint data used for the selected operations. Apply rechecks that fingerprint, the diagram digest, caller activity, enabled module, diagram view/manage grants, `relations.manage` for relation creation, per-card scope, subtype denials and applicable Organization restrictions. Diagram-only changes do not require `relations.manage`. Sensitive checks run again under the standard write locks before any mutation.

The actor, diagram and selected state must still match. Any change requiring a different decision returns 409 and a message to reopen review. Authorization changes return the established 403 or scope-hidden 404. Errors contain no hidden row names, IDs or counts.

Apply validates and prepares XML off the event loop outside its write transaction. The read phase resolves existing rows and preallocates server-generated UUIDs for genuinely new relations. Insert those planned IDs into the proposed Exchange properties before serializing the final XML. The shared relation service accepts the preallocated ID only for a new row. After acquiring write locks, repeat the state checks. If another writer has created the tuple, reject the stale review with 409 and let the next preview link that existing row. The service must return the planned ID for every creation or the confirmation rolls back. Commit selected new relations, XML, receipt and events together. Any rejected selected operation rolls back the whole confirmation. Only an explicit subset selection makes a smaller operation.

The apply response supplies canonical persisted XML, resolved inventory relation IDs and the new diagram digest. Update the engine from that result before autosave resumes. Every ordinary native diagram writer, including the existing PATCH, MCP and extension gateway paths, must participate in the same row-lock and expected-content-digest protocol when updating a sync-enabled diagram. The compatibility contract is defined below. A stale save returns 409 and preserves the user's edits for explicit reconciliation. Do not reapply a stale local model over a successful sync.

An unchanged retry by the same actor for the same diagram/submission returns the committed result under current access checks, including after a lost response. It produces no second relation or event. A changed payload under that UUID returns 409. If another save has superseded the committed result, return the existing receipt status and a stale-result 409 without replaying old XML onto the canvas. A deleted diagram answers 404 and is never recreated.

Each state-changing Apply is one native undo step for its diagram changes. Reconcile the canonical before/after model in one reversible command. Do not call `ArchimateEngine.load()` on success because that discards earlier commands. Keep the latest server digest outside undo history. Undo then redo must preserve prior local history, and ordinary autosave must use that server digest. Receipt replays and unchanged responses add no command. Committed receipt identity lives outside the undoable command data. Undo cannot undo inventory writes. The panel clearly states this before confirmation. Inventory rollback remains an authorized operation in the existing history/batch UI. Reopening or redoing cannot turn an already committed relation into a duplicate.

## Persistence, Exchange and legacy diagrams

Persist inventory relation identity on the model relationship as an Exchange property, following the existing card-property pattern. Use one definition each for the inventory relation ID, inventory relation type key and diagram-only intent. Implement their read/write and validation once. Keep the actual ArchiMate type and direction on the native relationship, so changing metamodel data never silently reinterprets an existing line.

A sync receipt is instance-local and actor/diagram-scoped with the exact fields and lifecycle defined below. It is separate from the LDV creation receipt. Use the next available migration at implementation time and the workspace-transfer checklist. Do not add a unique database constraint to inventory relations.

Existing diagrams and #149 snapshots have card linkage but lack inventory relation properties. They remain valid. An authorized Sync review offers linking to an existing matching relation or creating a missing one. Repeated node appearances are reconciled by model relationship identity. A mapping ambiguity requires a user choice.

Ordinary export and reimport preserve native semantics and these Exchange properties. Treat imported IDs as untrusted references. Recheck both endpoints, type and scope before associating an imported relationship with inventory. A foreign or mismatched reference is unavailable until explicitly relinked in review.

Workspace transfers keep the existing card and module remapping rules. Include card and synchronization properties in the known ID-bearing XML reference handling. Remap card and relation IDs through the imported Cards/Relations mapping, and remove unmapped inventory IDs and their dependent link properties when the source row is omitted or lacks a destination mapping. Never keep a source UUID as a placeholder. Preserve permitted native names, semantics, styles and occurrences as unlinked content. An omitted reference alone then does not force filtered mode on first open. An actual unresolved card reference still present in XML does. The destination must already have the diagram's viewpoint and required Enterprise Object configuration. Keep those registries instance-local, as the existing rule specifies. Dry-run reports a missing or incompatible viewpoint or Enterprise Object configuration by its permitted label/key and refuses applying that diagram until it is provisioned. Do not silently drop its viewpoint or copy registry configuration. Cross-instance tests explicitly provision the destination viewpoint first, and also cover the rejected missing-viewpoint case. Do not transfer receipts or replay authority. Test a genuine second instance with reassigned card IDs.

## API contracts and stale-save compatibility

Define Pydantic contracts in `backend/app/schemas/archimate_sync.py` before controller code. Business logic belongs in a dedicated ArchiMate sync service.

| Method and path under /api/v1 | Request model | Response model | Effect |
|---|---|---|---|
| POST /archimate/diagrams/{diagram_id}/sync/preview | ArchimateSyncPreviewRequest | ArchimateSyncPreviewResponse | Read-only review of the proposed selection. |
| POST /archimate/diagrams/{diagram_id}/sync/apply | ArchimateSyncApplyRequest | ArchimateSyncApplyResponse | Atomic confirmation of exactly the reviewed selection. |

Use operation IDs `preview_archimate_diagram_sync` and `apply_archimate_diagram_sync`.

The preview request carries `expected_digest`, `snapshot_xml` and `choices`. On open send `choices: []` for discovery. A choice represents a selected operation. Deselecting removes it. A relationship may carry one final action and an element may accept both a rename and a remap. A choice contains `subject_id`, `action` and, where required, `element_type` for a shape or `relation_type_key` and permitted `attributes` for a relationship. Existing link attributes are read-only. Derive remapped line semantics from the stored link and mapping. Resolve an unlinked line through link/create or keep it diagram-only. For `refresh_name`, `subject_id` is the view node ID, validated against the editable view and mapped to its element and readable card by the server. All other actions use the native model object ID. Reject a model ID, an inactive-view occurrence or client-supplied label for a rename. Each choice names an action from `refresh_name`, `remap_element`, `remap_relationship`, `link_existing`, `create_relation`, `detach_reference` or `keep_diagram_only`. Optional shape/type/attribute choices are validated against that action. Reject unknown or duplicate subjects/actions and dependent contradictory choices with 422. Source and target inventory IDs are derived from XML, never accepted as extra write targets.

The preview response returns `diagram_id`, `expected_digest`, `review_fingerprint`, `operations`, `issues` and `summary`. Each operation contains a stable `operation_id`, native `subject_id`, action, before/proposed meaning, permitted labels and selected status. Unavailable references disclose only the native subject and a generic reason. Candidate inventory relation types include their forward verb, card endpoints and supported attribute schema. Only scoped existing row IDs may be returned. Each `remap_element` offers `eligible_element_types` and `requires_choice`. When a preferred shape is excluded or ambiguous, the user must explicitly send `choices[].element_type` from that list even if a single alternative remains. No candidates leaves it blocked. One `link_existing` can explicitly adopt compatible differences in the drawing (including Access) when shown in before/proposed. It counts as one link and zero creations and preserves the inventory row.

An operation ID is the lowercase SHA-256 of canonical JSON containing diagram ID, native subject ID and action. The apply request repeats the preview request plus `review_fingerprint`, `selected_operation_ids` and `submission_uuid`. The selection must correspond exactly to the fingerprinted preview. Changing a choice requires a refreshed preview before confirmation. Ignore stale responses, disable confirmation while refreshing and bind the selected IDs to the latest reviewed choices. Return 422 for an empty Apply or inconsistent IDs. A nonempty selection that already matches the protected state returns a no-op summary and records only its successful receipt. Leave the diagram, sync flag, events and batch untouched.

The apply response returns `diagram_id`, `submission_uuid`, `replayed`, `data` with canonical Exchange XML and preserved diagram display settings, `content_digest`, `operations` with created/reused IDs, and `summary`. Both success routes return 200. Neither endpoint treats an unchecked or absent operation as consent.

| Status | Stable error codes and behavior |
|---|---|
| 401 | Existing unauthenticated/inactive-session behavior. |
| 403 | Existing native domain permission denial, module disabled or relation-create denial. |
| 404 | Existing generic unavailable diagram/card/relation response with no hidden details. |
| 409 | `sync_review_stale`, `sync_card_archived`, `diagram_changed`, `diagram_revision_required`, `sync_submission_changed` or `sync_result_superseded`. Reopen review or reconcile the drawing. |
| 422 | `sync_invalid_operation`, `sync_invalid_reference`, `sync_mapping_invalid`, `sync_limit_exceeded` or existing schema/XML validation errors. |
| 503 | `sync_retry_later` for a database deadlock/serialization abort after complete rollback. Retry the identical submission without another confirmation. |

These code names are proposed additive error details, localized by the client. Existing endpoint error bodies and hidden-resource semantics stay compatible. OpenAPI describes both routes, schemas, operation IDs and relevant statuses.

Add a server-owned `diagrams.archimate_sync_enabled` Boolean with default false, backfilled false for existing rows. The first successful state-changing Sync apply enables it. A no-op preview or apply does not enable it. Clients cannot clear it in ordinary diagram data.

GET /diagrams/{id}, PATCH responses and Sync responses expose an opaque `content_digest` to an authorized caller. Compute it as lowercase hexadecimal HMAC-SHA-256 using `app.core.security.derive_key(b'archimate-diagram-revision-v1')` over UTF-8 canonical JSON containing `kind`, `name`, nullable `description`, nullable `viewpoint_key`, the complete stored `data`, the sync-enabled flag, and the complete sorted persisted diagram-card association IDs. Canonical JSON uses sorted object keys, compact separators and UTF-8 without ASCII escaping. Preserve ordered arrays and XML string bytes. Exclude timestamps and derived digests. The opaque token confers no authority. A server key rotation invalidates old tokens. Require a reload and never repeat an earlier creation on a stale receipt.

Extend DiagramUpdate with optional `expected_digest`. If supplied, check it under the diagram row lock for every native write. After sync is enabled it is required for model, name, description and display-setting updates. A missing digest returns 409 diagram_revision_required. A mismatch returns 409 diagram_changed. Native diagrams not yet sync-enabled keep the legacy optional-token behavior, and DrawIO behavior stays compatible.

The native modeler keeps the last successful server digest and sends it for autosave, explicit Save, name and description PATCHes. A failed/stale save retains edits and requires explicit reload or reconciliation. MCP get/create/update ArchiMate responses expose the digest, and update_archimate_diagram accepts an additive expected_digest parameter. The existing extension gateway has get, create, rename and delete operations. Its create path makes ordinary diagrams. It has no native XML update operation. Add an optional digest to `DiagramRef` and an optional keyword to `rename_diagram` for native rename only. Preserve existing extension grants and also require the native gate on native resources. Serialize deletion with Apply and retain existing missing-resource behavior. Do not introduce a new native extension writer. No adapter fetches a fresh digest and blindly retries an old payload.

All native write paths derive requested readable card links from the validated XML. Reject a supplied visible card_ids list inconsistent with that model. Apply the existing preservation of previously linked hidden cards afterward. Include the resulting stored associations in the server digest. Card IDs supplied separately cannot introduce a new native diagram link absent from its XML.

## Persistent wire properties and receipts

Reserve the following Exchange definitions on ModelRelationship only.

| Constant | Definition ID | Property name | Value |
|---|---|---|---|
| RELATION_ID_DEFINITION | propid-turboea-relationId | turboea:relationId | Lowercase hyphenated inventory UUID. |
| RELATION_TYPE_DEFINITION | propid-turboea-relationType | turboea:relationType | Exact inventory relation type key. |
| SYNC_INTENT_DEFINITION | propid-turboea-syncIntent | turboea:syncIntent | `inventory` or `diagram-only`. |

Each definition has Exchange type string and occurs at most once in propertyDefinitions. Each relationship has at most one value per reserved definition. These properties are managed by the host synchronization/link controls and excluded from generic editable property inputs. Reject malformed UUIDs, conflicting duplicate definitions/values, misplaced properties and unknown intent values with 422 before writes. Valid relationship combinations are all three values (ID, type, `inventory`), only `diagram-only` intent, or no values for pending or legacy lines. Reject partial inventory triples, a diagram-only line carrying a link, and duplicate definitions. Detach removes ID and type and sets `diagram-only`. Include in Sync drops that intent. Definitions may remain when unused. An absent set of definitions is valid legacy content. Export/import preserves well-formed values but never authorizes their inventory references.

Create `archimate_sync_submissions` with UUID primary key, actor_id, effective_actor_id, effective_role_key, diagram_id, submission_uuid, request_fingerprint (SHA-256), result_digest, operation_results (bounded JSONB containing native IDs, relation IDs and created/reused status), nullable mutation_batch_id and created_at with a server timestamp default. The unique key is (actor_id, diagram_id, submission_uuid). actor_id is the authenticated session principal; effective_actor_id is the effective write identity, including supported impersonation. Read the effective role from `effective_role_key(user)` as in `WriteActor.from_user`. A role change can leave both user IDs unchanged. Bind both identities and the effective role in the fingerprint and repeat their existing activity/impersonation checks before serving a result. Events use the existing WriteActor identity and impersonation audit context.

Actor and diagram foreign keys cascade on deletion. Receipts commit only in completed state with the data changes. There is no separate pending receipt, expiry, cleanup job or replay TTL in this feature. Ordinary users cannot edit receipt rows. Deleting the diagram makes retries answer 404 and never creates another diagram.

The request fingerprint is SHA-256 over canonical JSON of the actor identities and effective role, diagram ID, expected digest, SHA-256 of the snapshot XML UTF-8 bytes, review fingerprint, choices ordered by native subject/action and sorted selected operation IDs. Validate the choice schema before canonicalization, sort nested JSON object keys and preserve meaningful array ordering. Server-generated new relation UUIDs are result data, not fingerprint inputs.

The review fingerprint covers the same selection, native snapshot and current authorized card/type/status, relation identity/effective state, relevant mapping and viewpoint values. Recompute it on apply. It detects staleness and is never an authorization token.

Keep the submission UUID and identical frozen apply body in sessionStorage keyed by authenticated principal, effective user, effective role (`impersonated_role` when present, otherwise `role`) and diagram until its result is known. Before the first write, ensure the pending save succeeded. If browser storage is unavailable or full, keep the drawing and selection intact and report a retryable local error without issuing Apply. Remove pending data after success, definitive rejection or logout. A network failure retains the same body for retry. Exclude it from Exchange and workspace exports. On reload, resolve a pending attempt before resuming autosave. A role switch clears the outgoing role's pending body. If permissions still allow the action, reusing the same submission UUID under another effective role returns 409 `sync_submission_changed` with no original result. Access denial takes precedence. Scope changes or logout discard the client attempt and require a new review. A new review/edited body uses a new UUID.

Look up a matching completed receipt before mutation planning and again after obtaining write locks. Before any final digest or tuple conflict, synchronize with the competing writer on the diagram lock and recheck the receipt in a fresh read. A matching committed receipt wins over an apparent stale conflict. Check current actor, module, diagram access and result-reference readability. Return its existing operation summary with current-access shaping and the canonical diagram XML only if the diagram still has result_digest. The digest compares current content, not a save counter. An A → B → A sequence permits replay only if every digest input matches and all current checks pass. That current diagram row supplies the canonical XML, so receipts do not duplicate large artifacts. Otherwise return 409 sync_result_superseded with no stale XML or new write. A changed effective identity or payload under the key returns 409 sync_submission_changed.

## Lock order, events and transfer boundary

Use READ COMMITTED with fresh post-lock reads in a short SQLAlchemy write transaction. Never rely on a pre-lock snapshot to decide absence or capacity. After the last endpoint lock is granted, issue new queries for existing tuples and occupied slots, refreshing ORM instances. Include writes committed during a wait even when no card row changed. Lock matched relation rows and compare again under the diagram lock. A competing ordinary writer that won a tuple or consumed the last slot causes 409 and a fresh review. Duplicate submissions still take the receipt path first.

Re-evaluate effective access, module, relevant mappings, default, relation type and viewpoint within the write transaction. Protect the decision from mixed reads with one final batched SQLAlchemy statement after locks and before mutation. Compare a canonical dependency vector covering all decision inputs, including the complete relevant candidate sets, absent scopes and grants, against the validated selection. The statement snapshot orders configuration changes relative to the decision. Revoke or reject stale decisions on differences, with access denial taking precedence. A configuration change committed later belongs to the next review. Keep heavy XML work outside the transaction. Test configuration inserts, revocations and ordinary relation writes while Sync is waiting for locks.

Use the repository's existing actor/auth lock ordering first. For a state-changing apply acquire specialized BO advisory locks in their shared sorted order, all inventory endpoint card NO KEY UPDATE locks in UUID order, existing relation rows in UUID order, then the native diagram row, then reserve the receipt unique key. Preload the full selected write set before acquiring those locks. Reacquire calls inside shared services must not introduce new out-of-order keys.

This preserves the established inventory order of BO locks before cards before relation rows. Native PATCH/MCP/gateway saves lock the diagram and do not acquire inventory write locks afterward. FK consistency checks may use the existing key-share behavior, which is compatible with endpoint NO KEY UPDATE locks. Diagram deletion participates in the diagram lock. Two applies on the same diagram serialize and then compare the authoritative digest/receipt. A deadlock or serialization abort rolls the entire transaction back and returns the retryable 503.

Enforce readable ACTIVE endpoints and creation permissions again after locks. Use the existing upsert_relation create_only path with the planned UUID and existing type/cardinality/organization validation. The generic race is already serialized by endpoint locks; specialized BO advisory locks alone would not suffice.

New inventory rows use the existing relation.created event path and its endpoint card events, labels, cost redaction, calculations and data-quality maintenance. Link-existing produces none of those inventory effects. A changed artifact uses the existing diagram.updated event with changed/added/removed readable card IDs and XML length/hash metadata. Never place XML, secret attributes or unauthorized IDs in event payloads.

Give one confirmation a mutation batch with the existing supported user origin, effective actor and source diagram reference. Include only newly created inventory relations as reversible relation-created actions. Link-existing is not recorded as creation. If no operation has an inventory effect, use the normal diagram history behavior without an empty inventory batch. Events and batch rows commit with the artifact and receipt. The event bus delivers only committed effects. Receipt replay/no-op creates neither events nor batches.

The existing history UI remains the place for authorized inventory rollback. It follows its normal checks for subsequent modifications and shared references. The canvas undo stack only changes diagram content, even after a later history rollback. A removed inventory row is detected as an unavailable link on the next explicit Sync review.

Viewpoints and Enterprise Object configuration remain instance-local. Require destination pre-provisioning and report missing/incompatible viewpoint dependencies in the workspace dry run. Exclude the instance-local flag from introspected transfer fields in either direction. Newly imported native diagrams start with archimate_sync_enabled false and no receipt authority. Preserve the local flag, private links and local receipts on an existing destination row. For replacements, capture the authorized destination revision or an explicit absence marker in the transfer's private preview state, without writing to diagrams. Never expose that state in the public preview. Recheck it under the diagram lock on import. A changed destination requires another dry run, with no partial write. Preserve the existing module IDs policy, remap XML card/relation references with the destination inventory map, then require a fresh authorized Sync review before enabling writes.

## Permissions, events and performance

Use `archimatediagrams.<domain>.view/manage` for the actual diagram/viewpoint and `relations.manage` for new inventory relations. Never substitute DrawIO's `diagrams.manage`. The Sync panel uses the editor's existing view/manage gate. A filtered layer-list dialog is a read surface only. A caller without native manage access gains no new editor surface. The two endpoints require view and manage for the actual diagram. A diagram manager without relations.manage may inspect scoped statuses and apply diagram-only changes, while creation rows remain blocked.

Use one CardReadScope per request and batch-load the necessary rows. Reuse those decisions within that snapshot and recheck when entering the separate apply transaction or after acquiring write locks. Keep engine code API-free and use EditorBridge to request host operations.

Reuse the native diagram XML size limit and cap each review at 1,000 candidate cards and 3,000 model relationships, matching the dependency creation bounds. Reject an entire oversized preview or apply with 422 and code sync_limit_exceeded. Return no truncated preview and perform no partial apply. Count only objects in the caller's submitted, authorized artifact and disclose no new hidden inventory totals. No GET per node or per relation and no polling timer. Fetch on opening or explicitly refreshing review and revalidate on Apply.

## Acceptance checks

Verify each formatting control on a new and a legacy diagram, including two differently styled appearances of one object, a bent edge at non-default zoom, a second view, endpoint movement and reversal, direction-independent vertical text, undo, reopen, export and Sync. A right-click targets the clicked connection even when a different one is selected. Verify selection, double-click rename and routing still work. Verify read-only filtering on initial load and after loss of access during retry. Assert the response itself contains no hidden identifiers or labels and no edits can persist.

Use the [interactive mockup](2026-12-11-archimate-native-sync-design-assets/mockup.html) as the visual reference for the first two scenarios.

| Scenario | Expected result |
|---|---|
| Mockup selection | Review begins empty. Select rename and create, go back, then confirm. Persist the rename and one inverse relation. The unselected Device change stays pending. |
| New drawn relationship between linked cards | Exact inventory type and ends appear in preview. Confirmation creates one relation and persists its XML link atomically. |
| Reversed Serving, a self-type pair, CRUD Access and directed Association | Matching respects native semantics, type orientation and permitted attributes. |
| Several inventory types or several native view connections | Ask for the type where ambiguous and synchronize each model relationship once. |
| Existing row with values or sensitive cost attributes | Link without overwriting fields. A mismatch needs review and costs remain redacted. |
| Future/expired row and cardinality conflict | No new duplicate and no implicit lifecycle edit. |
| Second writer, double click, timeout after commit and reopen | One inventory relation, canonical linkage, one creation event and safe receipt replay. |
| Mapping/viewpoint or inventory state changes after preview | Apply rejects a stale review and preserves the pending drawing. |
| Missing/hidden/archived card, denied subtype, Organization restriction, revoked grant or module disabled | Same established permission outcomes with no hidden inventory details or partial writes. |
| Diagram-only remapping by a diagram manager lacking relations.manage | Allowed when authorized for the diagram and valid in its viewpoint. Relation creation remains denied. |
| Mapping refresh changes shape, Access or direction | Explicit selected changes preserve layout and bends. Invalid incident proposals block. |
| Set Hardware in Card Types, change it in Card Mapping and clear its default while two eligible mappings remain | Both surfaces feed the same preview. The author must choose. Software and the saved XML stay unchanged. |
| Hide every mapped Hardware object, then remove the final Hardware association | The existing scope with no eligible candidates blocks remapping. Only removal of that scope restores All. |
| Hardware maps to Device and Node, but the viewpoint permits only Node | With no default or a Device default, require explicit selection of Node. With a Node default, propose Node automatically. Apply always requires confirmation. |
| Apply type colours or change the Hardware default during review | Palette changes alone leave the proposal and manual fills intact. A different proposed Hardware shape returns 409 on stale confirmation without changing the model or inventory. |
| Save in progress, failed save and another tab/MCP saving concurrently | Review starts from a saved snapshot, conflicting writes return 409 and stale autosaves cannot overwrite a committed sync. |
| Relation service failure, XML validation failure or diagram write failure | All selected writes roll back, no success event and retry remains possible. |
| Undo and redo after successful sync | Inventory relation persists, drawing semantics follow normal undo and reapplication creates no duplicate. |
| Multiple Exchange views and shared semantic objects | With two nodes in the first view and one in a second view, accept one rename. Only the selected label changes, including after reload. The inventory and shared names stay unchanged. Other views survive. Unsupported shared-object structural remapping is explained and blocked. |
| #149 snapshot, handwritten diagram and imported Exchange | Preserve legacy content and offer safe explicit linkage. Malformed or foreign link properties grant no authority. |
| Workspace round trip with regenerated card IDs and omitted relation rows | Remap known IDs, invalidate unmapped linkage and keep receipts local. |
| Unsynced shape/line, diagram-only content and failed refresh | Half-opacity is accessible, labels remain readable, statuses persist where appropriate and unknown does not mean deleted. |

Backend API tests cover both contracts, valid creation/linkage, invalid operations, permission outcomes, transaction rollback, concurrent apply and legacy references. Unit tests cover native resolution, Exchange properties and fingerprint rules. Frontend tests cover review selection, ambiguity, opacity, frozen edits, save conflicts and undo. On the isolated e2e stack, create from a #149-style dependency snapshot, draw a new relation, preview, confirm, reload and verify its inventory presence and layout. Cover a reused relation, mapping refresh and a failed confirmation. Register applicable guard tests and regenerate OpenAPI.

The implementation plan must include English UI/manual changes, translator, strict manual verification, targeted tests and mypy, browser e2e, simplify and independent code/security reviews. The new route/storage and permission-sensitive apply meet the current AGENTS.md isolated VAPT trigger. The implementation plan follows the current pre-PR rule and reports any stack blocker before that stage. This document-only task runs no dynamic security test. No release tag is part of this feature.

## Agent's calls for approval

- Proposed formatting defaults include the four local fonts, 8–48 px, bottom-to-top vertical text and a route-relative offset. Existing unformatted objects keep their current appearance.
- Apply the selected inventory and diagram changes atomically.
- Link existing inventory relations without overwriting them.
- Make diagram-only relationships an explicit persisted choice.
- Keep inventory deletion, endpoint changes and card creation outside Sync's implicit operations.
- Preserve the existing editor manage gate and require viewpoint pre-provisioning on workspace transfer.
- Protect sync-enabled artifacts with a server digest and additive token fields on native writer adapters.
- Retain the existing custom-object to Label conversion on Exchange round trip, preserving manual appearance. A restored custom registry type or icon needs a separate design.
- Keep the entire review read-only on the canvas until the user applies or closes it.
- Recheck conflicting diagram saves through a shared digest protocol and keep receipts instance-local.

## Feature map coverage

Product features changed are Relations (4), ArchiMate (16) and Diagrams (18), with explicit work in audit/history (35), workspace transfer (36), REST/OpenAPI (39), custom locales/i18n (40), extension gateway (42), MCP (43), deployment/migration (44), manual (45) and isolated demo/e2e fixtures (46). The table includes every directed coupling touching that set. Unchanged couplings say why. Translation and fixture work preserve their public service contracts.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| Cards & inventory | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Cards & inventory | Relations | Reuse the inventory relation write and orientation path, preserving bulk and hierarchy callers. |
| Cards & inventory | Audit & history | Existing card events remain unchanged; Sync uses the same relation-created history and batch conventions. |
| Card page | Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Created relations appear through the existing relation/card events and card tabs. |
| Card page | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Metamodel admin | ArchiMate | Read the shared All/subtype preference and selected viewpoint on preview and apply. Preserve alternative associations. |
| Metamodel admin | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Relations | Calculations | New relations rerun dependent calculations through the existing shared service. |
| Relations | Data quality & flags | New relations rescore their endpoints through the shared service. |
| Relations | Costs | Preserve existing relation values and redact cost attributes to the caller. |
| Relations | Data Modeller | Honor business-object relation attribute rules and Master/cardinality guards. |
| Relations | Cards & inventory | Reuse sorted endpoint locks, Sync ACTIVE checks and the shared relation writer. Keep the daily relation-lifecycle sweep on its existing card write path. |
| Costs | Workspace transfer | Workspace cost sections and import limits retain their behavior. |
| Costs | Relations | Provider relation identities and cost semantics remain intact when linking existing rows. |
| Licensing | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| PPM / Initiatives | Relations | Existing relation writers keep their shared service behavior. |
| BPM | Relations | Existing BPM relation creation retains its entry point and data contracts. |
| ArchiMate | Diagrams | Persist reviewed XML, per-view formatting and inventory links. Provide a filtered read-only projection on scope loss. |
| ArchiMate | Metamodel admin | A diagram-local choice preserves the shared mapping and the All-based palette. |
| Data Modeller | Relations | Reuse business-object guards when a compatible relation is selected. |
| Data Modeller | ArchiMate | Data Modeller reuses dialog and download helpers only. It never reads a native diagram through them. Only the full ArchiMate editor may pass XML or SVG to `downloadText`. |
| Diagrams | ArchiMate | Validate complete Exchange content and preserve other views. |
| Diagrams | Web portals | Public diagrams remain DrawIO-only. Native publishing stays rejected. No portal receives current native XML or the private projection. |
| Reports | Diagrams | Dependency-created diagrams participate in native Sync with stable diagram IDs. |
| Reports | ArchiMate | Reuse existing subtype defaults and native semantics from dependency creation. |
| ADR & SoAW | Diagrams | Diagram references retain their IDs across synchronization. |
| TurboLens & Compliance | Relations | Existing commit-created relation types and shared writers retain their behavior. |
| EOL | Audit & history | No EOL writes or EOL event contracts change. |
| Calculations | Relations | Future or expired existing rows stay unchanged and never create duplicates. |
| Calculations | Audit & history | Existing calculation batches keep their semantics; Sync has its own confirmation batch. |
| Notifications | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Live updates | MCP server | Existing MCP-session revalidation stays compatible with digest-bearing tool responses. |
| Live updates | Deploy | Retain the current single-backend deployment and existing event delivery model. |
| Documents & resources | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Users & auth | Custom locales | New Sync strings use existing locale selection and fallback. |
| Settings | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Custom locales | Metamodel admin | Resolve mapping labels through existing translated entity labels. |
| Custom locales | AI features | New UI keys use the normal translation pipeline without changing AI translation services. |
| AI & ServiceNow | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Extensions | Cards & inventory | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Extensions | Workspace transfer | Content packs reuse the workspace applier but exclude diagrams. Keep their sheet allowlist unchanged and apply native reference checks only to full workspace diagram imports. |
| Extensions | ADR & SoAW | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Extensions | Risk Register | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Extensions | Surveys & Todos | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. |
| Extensions | Diagrams | Pass expected_digest on native rename and preserve DrawIO and unsynced contracts. |
| Extensions | MCP server | Core native tool token changes do not change extension-contributed tool schemas. |
| MCP server | ArchiMate (platform coverage) | Return the revision on authorized native reads and creates. Propagate expected_digest on update and refuse unrepresentable restricted content. |
| MCP server | Diagrams (platform coverage) | Cover list_diagrams and get_diagram, withheld previews and unchanged DrawIO tool behaviour. |
| Demo data | TurboLens & Compliance | No TurboLens demo seeder changes; Sync uses separate isolated fixtures. |
| Demo data | ADR & SoAW | No collaboration demo seeder changes; existing document links retain diagram IDs. |
| Demo data | BPM | No BPM demo seeder changes; native Sync browser tests use their own fixtures. |
| ArchiMate | Relations (new) | Create or link a reviewed native relationship through the canonical inventory service. |
| Users & auth | ArchiMate (platform coverage) | Bind authenticated and effective identities; recheck scoped access under locks. |
| Settings / module flags | ArchiMate (platform coverage) | Both Sync endpoints enforce the enabled module. |
| Workspace transfer | ArchiMate (platform coverage) | Remap reserved IDs, keep receipts local and require pre-provisioned viewpoint/configuration. |
| Workspace transfer | Diagrams (platform coverage) | Import native artifacts without Sync authority and invalidate unmapped linkage. |
| REST / OpenAPI | ArchiMate (platform coverage) | Add the two typed Sync contracts, operation IDs and native full/filtered detail responses. |
| REST / OpenAPI | Diagrams (platform coverage) | Document content_digest and expected_digest compatibility. |
| Audit & history | Relations (platform coverage) | Record only actual relation creations as reversible actions in one confirmation batch. |
| Audit & history | Diagrams (platform coverage) | Record artifact changes without XML in event payloads. |
| Custom locales / i18n | ArchiMate (platform coverage) | Translate statuses, choices, formatting controls, restricted mode, errors and accessible labels. |
| Deploy | ArchiMate (platform coverage) | Add receipt and sync-enabled migrations with populated-data checks. |
| Manual | ArchiMate (platform coverage) | Document preview, confirmation, retry, undo, formatting, restricted access and inventory effects. |
| Manual | Diagrams (platform coverage) | Document stale saves and existing artifact-link behavior. |
| Demo / e2e fixtures | ArchiMate (platform coverage) | Use isolated data for native Sync, styling and restricted view journeys. |
| Demo / e2e fixtures | Relations (platform coverage) | Cover new, existing, archived and unauthorized endpoint cases. |

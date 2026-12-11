# Native ArchiMate diagram synchronization

**Status** Draft completed for independent builder review. Awaiting approval of the design.
**Baseline** Fork main `470fd3f5cc9af7711792735155e71af6075af112`. Upstream main `282eaa57192195e50bb53c94fd711e8f4817dd47`, fetched on 2026-12-11. The relevant DrawIO synchronization helpers are unchanged since the earlier upstream comparison.
**Related delivery** [Dependency-view design and mockups](2026-12-09-archimate-dependency-view-design.md), implemented by [#138](https://github.com/TommasoChi/turbo-ea/pull/138) and [#149](https://github.com/TommasoChi/turbo-ea/pull/149).

## User outcome

An architect draws a Serving relationship from an Application element to an Organization element. Both elements link to inventory cards. Sync shows which inventory relation will be created and its actual direction. The architect confirms. The relation appears in inventory and the drawn line becomes synchronized.

The same Sync panel reviews changes from inventory and changes in the metamodel mapping. Opening a diagram, refreshing its metadata and saving local drawing edits each preserve its stored native semantics until the author confirms a semantic update.

## Accepted scope and approach

The user requested synchronization in the native ArchiMate designer, reduced opacity for unsynchronized items and creation of inventory relations from drawn relationships. The last capability was added on 2026-12-11 after initially being postponed.

Extend the existing native editor and its Sync button. Reuse upstream's pure payload and comparison helpers, panel patterns and regression tests wherever compatible. Adapt canvas extraction and native model commands to diagram-js and Exchange. This keeps the editor, card linkage, layout and upstream behavior aligned.

The alternative of embedding upstream's mxGraph-based Sync implementation would require a second drawing model inside the native editor. Individually posting relations and saving the diagram afterward leaves a failure window with inventory writes and a diagram that still claims they are pending. The chosen design applies the confirmed relation writes and diagram changes in one backend transaction.

Colors on card types, the shape picker and versioned ArchiMate 4 support have separate designs. This feature uses the native taxonomy and Exchange format already supported by the fork.

## Step 0 — Upstream reuse

Use Git objects at the pinned upstream commit as the reference. Before implementation, recheck changes to these exact files and record the selected commit in the plan. Preserve upstream paths and names for shared helpers.

| Source in upstream | Reuse or adaptation | Tests |
|---|---|---|
| `frontend/src/features/diagrams/relationSync.ts` | Reuse the payload rules for inventory direction and attributes. If extracting a neutral input type, keep this existing entry point and its callers working. | Keep `relationSync.test.ts` and port direction/attribute cases into native sync tests. |
| `frontend/src/features/diagrams/staleCheck.ts` | Reuse batched inventory reads, missing-versus-withheld distinctions and comparison behavior where applicable. Native comparisons retain model identifiers. | Port renamed, archived, deleted, hidden and flow-change cases from `staleCheck.test.ts`. |
| `frontend/src/features/diagrams/DiagramSyncPanel.tsx` | Reuse visual grouping, per-row review and explicit confirmation patterns. Supply native rows through an adapter. Keep DrawIO callers compatible. | Adapt relevant `DiagramSyncPanel.test.tsx` interactions and accessible names. |
| `frontend/src/features/diagrams/notation.ts` and `drawio-shapes.ts` | Reuse the intent of explicit remapping and half-opacity pending states. Use native renderer and commands for their implementation. | Port semantic stability and pending/synced transitions from notation and shape tests. |

Reuse these fork components and services directly.

- `ArchimateModeler.tsx`, its save-error behavior, `useArchimateBridge.ts` and `engine/EditorBridge.ts`.
- `exchange/exchangeModel.ts`, Exchange read/write, `engine/reconcile.ts`, `viewIO.ts` and `ModelSync.ts`.
- `mapping/resolveLdvShape.ts`, `mapping/resolveMapping.ts` and backend `ldv_mapping.py`.
- `card_write_service.py` relation orientation, endpoint locks, validation, calculations, data quality and event helpers.
- Existing diagram permissions, XML-derived card links and the actor-scoped native-creation receipt pattern. A sync operation needs its own receipt contract.

## What the user sees

The toolbar's Sync button opens a panel with three groups.

| Group | Proposed action |
|---|---|
| Inventory updates | Refresh card metadata. Offer individual acceptance of inventory names and changed or missing relation references. |
| Mapping updates | Show current and proposed native shape, relationship type, Access mode and direction. |
| Relations to create | Show source card, inventory relation verb, target card, editable permitted attributes and whether it will be created or linked to an existing row. |

The canvas keeps its pending appearance while the panel is open. Each row says why it is pending or blocked. A blocked row can be excluded from this confirmation. Selecting a subset recalculates dependencies between selected shape and relationship changes.

A text mockup of the review is below. Implementation mockups must follow this behavior and use the existing MUI panel and editor toolbar.

```text
Sync

Inventory updates                 1
[ ] Use inventory name
    Diagram "Billing" -> Inventory "Billing platform"

Mapping updates                   1
[ ] ApplicationComponent -> ApplicationService

Relations to create               1
[x] Application "Billing" serves Organization "Sales"
    Inventory relation: Organization uses Application
    Result: Create relation

                         Cancel    Apply selected
```

If several inventory relation types match, the row replaces the result with a required choice. It shows each localized relation verb and both ends. The first entry is never silently selected. A final confirmation shows the exact number of new inventory relations, existing links and diagram changes. Cancel closes without applying those changes.

## Native synchronization states

Status is derived from saved native properties and a successful current scoped inventory check. A failed request produces an unknown state with Retry, rather than a conclusion that a card or relation was deleted.

| Item state | Appearance | Available action |
|---|---|---|
| Linked and current | Full opacity | Open its linked readable inventory resource. |
| Eligible drawn relationship without an inventory relation link | 50% stroke opacity and an accessible pending label | Review and create or link through Sync. |
| Standard element without a card link | 50% body opacity and an accessible unlinked label | Use the existing Link to card or Create a card command. Sync does not create a card implicitly. |
| Linked element or relationship with a detected difference | 50% shape/line opacity and a stated reason | Accept a compatible update, keep the current drawing, or exclude it from this sync. |
| Reference unavailable to the current caller | Pending appearance with a generic unavailable status | Exclude it and keep the drawing. No existence diagnosis or new hidden inventory details. |
| Annotation, junction, grouping decoration or explicit diagram-only relationship | Full opacity with diagram-only status where relevant | Edit as diagram content. |

Text remains readable. Opacity is applied to the shape body or relationship stroke and markers, with a matching status label or tooltip. It is not applied to the whole DOM/SVG group. Status is never conveyed by color or opacity alone.

A user can mark a relationship as diagram-only. It then leaves the pending-create queue and returns to full opacity. This is diagram metadata, not an inventory write. Persist this intent so reopening does not offer it again.

## Inventory to diagram

Fetch linked cards and their relations in batches through the existing ID helpers and CardReadScope, including current status information where authorized. The ordinary editor load and existing Sync metadata refresh preserve model names and native types. Opening the new panel performs an explicit refresh and builds a review.

Offer inventory names individually. Keep the diagram's chosen label until accepted. An archived card, a missing card or a removed inventory relation does not cause automatic removal from the drawing or restoration in inventory. Show a readable diagnosis only when the scoped API can establish it. An inaccessible resource uses the same unavailable result as a missing one.

For an unavailable relation, the author can explicitly detach its inventory reference and keep it diagram-only. Recreating it is a separate creation choice in a new review, subject to current authorization. No automatic recreation from a vanished ID.

Retain positions, dimensions, nesting, bends, notes, text styles and manual fills during inventory refresh. New inventory neighbors are not automatically expanded onto the canvas.

## Mapping to diagram

Only an explicit selected mapping-update row changes native types or relationship semantics.

- Resolve preferred shapes using the same exact-subtype-before-type rule as the dependency view.
- Offer the current preferred shape as a proposal. A valid diagram-local alternative stays valid and can be kept.
- Where the winning scope is ambiguous, ask for a shape from the eligible mapped candidates. Hidden or unsupported choices cannot become a new type.
- Check every proposed element against its viewpoint and every affected relationship against the native relationship matrix.
- Preserve the stored relationship type, native ends, Access mode and directed Association flag until the corresponding row is selected.
- Use `resolveRelation` rules for reversal and Access. Access follows its active-to-passive mapping and its configured fixed or CRUD-derived mode.
- Changing direction reverses the ordered bend list and reconnects the view connection to the corresponding existing nodes. Positions and user routing stay geometrically equivalent.
- A mapping proposal which would invalidate a relationship requires resolving or excluding the dependent proposal. Exclusion leaves the existing model unchanged. No relation disappears silently.
- If an object is shared with another view in the Exchange file, reject structural remapping of that object in this first-view editor. Identify the affected item and preserve all other views. Pure first-view visual edits and linking already matching semantics are allowed.

Applying mapping changes stays local to the diagram. It does not redefine the metamodel or change an existing inventory relation.

## Diagram to inventory

Only an explicitly reviewed relationship between two standard elements linked to readable, active inventory cards is eligible. A line to a note, unlinked object, junction or another relationship stays diagram-only. Container nesting itself never creates an inventory relation.

The candidate inventory relation types must be visible, allow the ordered card-type pair and resolve through the current mapping to the reviewed native relationship semantics. Include direction, Access mode and directed Association in the comparison. Several inventory relation types may share the same ordered pair.

For a new relation whose type derives Access from CRUD attributes, the review collects the actual CRUD values and displays their resulting native Access mode. A broad ReadWrite meaning does not guess whether create, update or delete applies. Honor required attributes, available options, cardinality, per-card restrictions and the existing protection of cost attributes. Costs are never pulled into a diagram or preview for an unauthorized reader.

The two inventory IDs are stored in the relation type's direction. Reversed Serving and self-type pairs receive explicit regression cases. Different drawn view connections can reference one model relationship. Synchronize once per model relationship, and associate all its view connections with the result.

Before create, resolve the exact tuple `(relation type, source card, target card)` under the normal inventory locks.

- An existing matching row is linked without updating its attributes, description or lifecycle.
- If that row's semantics conflict with the drawing, show the differences. The user can adopt its current compatible semantics into the drawing or leave the relationship pending. This feature never overwrites that row.
- A future or expired row with the same identity is shown as outside its current effective period. Keep it unchanged and require a separate inventory lifecycle edit before synchronization.
- If absent, create a relation through the shared write service with the reviewed permitted attributes. Its lifecycle starts with the existing default, effective now.
- Two requests or two diagrams racing on the same tuple resolve to the same inventory row. Creation remains application-idempotent, as required by the relation rule.

Deleting, reconnecting or undoing a drawn relationship only changes the diagram. Sync offers creation or linkage for the new drawing, with no deletion or endpoint update of an existing inventory relation. Such inventory edits remain separate explicit operations outside this feature.

## Save, confirmation, conflicts and retries

Define typed preview and apply contracts under the native ArchiMate API, with an explicit diagram ID. Preview is a read operation and writes no diagram, relation, audit success or receipt. Do not retain a database transaction while the user reviews.

Opening the panel waits for an in-flight save and persists any dirty drawing first. A failed save keeps the panel closed with Retry. Freeze the reviewed model and pause autosave, canvas editing and undo/redo until Apply succeeds or the panel closes. No background query applies a previous review to a changed model.

The apply request contains the frozen proposed XML, selected operations, expected diagram-content digest and a submission UUID created on first confirmation. The server independently derives card and relation references from validated XML and checks that every operation belongs to the reviewed editable view. Reject extra client IDs or writes unrelated to the model.

Preview supplies a fingerprint of the inventory, mappings and viewpoint data used for the selected operations. Apply rechecks that fingerprint, the diagram digest, caller activity, enabled module, diagram view/manage grants, `relations.manage` for relation creation, per-card scope, subtype denials and applicable Organization restrictions. Diagram-only changes do not require `relations.manage`. Sensitive checks run again under the standard write locks before any mutation.

The actor, diagram and selected state must still match. Any change requiring a different decision returns 409 and a message to reopen review. Authorization changes return the established 403 or scope-hidden 404. Errors contain no hidden row names, IDs or counts.

Apply validates and prepares XML off the event loop outside its write transaction. It then locks and revalidates the diagram and relevant inventory state, uses the shared non-committing write services, and commits all selected new relations, XML changes, receipt and events together. Any rejected selected operation rolls back the whole confirmation. Only an explicit subset selection makes a smaller operation.

The apply response supplies canonical persisted XML, resolved inventory relation IDs and the new diagram digest. Update the engine from that result before autosave resumes. Every ordinary native diagram writer, including the existing PATCH and MCP path that uses it, must participate in the same row-lock and expected-content-digest protocol when updating a sync-enabled diagram. A stale save returns 409 and preserves the user's edits for explicit reconciliation. Do not reapply a stale local model over a successful sync.

An unchanged retry by the same actor for the same diagram/submission returns the committed result under current access checks, including after a lost response. It produces no second relation or event. A changed payload under that UUID returns 409. If another save has superseded the committed result, return the existing receipt status and a stale-result 409 without replaying old XML onto the canvas. A deleted diagram answers 404 and is never recreated.

Each apply is one native undo step for its diagram changes. Undo preserves receipt identity and cannot undo inventory writes. The panel clearly states this before confirmation. Inventory rollback remains an authorized operation in the existing history/batch UI. Reopening or redoing cannot turn an already committed relation into a duplicate.

## Persistence, Exchange and legacy diagrams

Persist inventory relation identity on the model relationship as an Exchange property, following the existing card-property pattern. Use one definition each for the inventory relation ID, inventory relation type key and diagram-only intent. Implement their read/write and validation once. Keep the actual ArchiMate type and direction on the native relationship, so changing metamodel data never silently reinterprets an existing line.

A sync receipt is instance-local and actor/diagram-scoped with a unique submission key and request fingerprint. It is separate from the LDV creation receipt. Use the next available migration at implementation time and the workspace-transfer checklist. Do not add a unique database constraint to inventory relations.

Existing diagrams and #149 snapshots have card linkage but lack inventory relation properties. They remain valid. An authorized Sync review offers linking to an existing matching relation or creating a missing one. Repeated node appearances are reconciled by model relationship identity. A mapping ambiguity requires a user choice.

Ordinary export and reimport preserve native semantics and these Exchange properties. Treat imported IDs as untrusted references. Recheck both endpoints, type and scope before associating an imported relationship with inventory. A foreign or mismatched reference is unavailable until explicitly relinked in review.

Workspace transfers keep the existing card and module remapping rules. Include synchronization properties in the known ID-bearing XML reference handling. Remap relation IDs through the imported Relations mapping, and invalidate references to omitted or unmapped rows. Names and native relationship semantics survive that invalidation. Do not transfer receipts or replay authority. Test a genuine second instance with reassigned card IDs.

## Permissions, events and performance

Use `archimatediagrams.<domain>.view/manage` for the actual diagram/viewpoint and `relations.manage` for new inventory relations. Never substitute DrawIO's `diagrams.manage`. A reader can inspect permitted statuses but cannot apply changes.

Use one CardReadScope per request and batch-load the necessary rows. Reuse those decisions within that snapshot and recheck when entering the separate apply transaction or after acquiring write locks. Keep engine code API-free and use EditorBridge to request host operations.

Only newly created relations emit the standard relation/card events and trigger the existing endpoint calculations and data-quality maintenance. Linking an existing row emits only a diagram update if its stored data changed. Publish committed effects through the existing event bus and mutation-batch conventions. Match current inventory history rollback support for newly created relations. A no-op or replay emits no new change.

Reuse the native diagram XML size limit and cap each review at 1,000 candidate cards and 3,000 model relationships, matching the dependency creation bounds. Explain the limit before confirmation. No GET per node or per relation and no polling timer. Fetch on opening or explicitly refreshing review and revalidate on Apply.

## Acceptance checks

| Scenario | Expected result |
|---|---|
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
| Save in progress, failed save and another tab/MCP saving concurrently | Review starts from a saved snapshot, conflicting writes return 409 and stale autosaves cannot overwrite a committed sync. |
| Relation service failure, XML validation failure or diagram write failure | All selected writes roll back, no success event and retry remains possible. |
| Undo and redo after successful sync | Inventory relation persists, drawing semantics follow normal undo and reapplication creates no duplicate. |
| Multiple Exchange views and shared semantic objects | Other views survive. Unsupported shared-object structural remapping is explained and blocked. |
| #149 snapshot, handwritten diagram and imported Exchange | Preserve legacy content and offer safe explicit linkage. Malformed or foreign link properties grant no authority. |
| Workspace round trip with regenerated card IDs and omitted relation rows | Remap known IDs, invalidate unmapped linkage and keep receipts local. |
| Unsynced shape/line, diagram-only content and failed refresh | Half-opacity is accessible, labels remain readable, statuses persist where appropriate and unknown does not mean deleted. |

Backend API tests cover both contracts, valid creation/linkage, invalid operations, permission outcomes, transaction rollback, concurrent apply and legacy references. Unit tests cover native resolution, Exchange properties and fingerprint rules. Frontend tests cover review selection, ambiguity, opacity, frozen edits, save conflicts and undo. On the isolated e2e stack, create from a #149-style dependency snapshot, draw a new relation, preview, confirm, reload and verify its inventory presence and layout. Cover a reused relation, mapping refresh and a failed confirmation. Register applicable guard tests and regenerate OpenAPI.

The implementation plan must include English UI/manual changes, translator, strict manual verification, targeted tests and mypy, browser e2e, simplify and independent code/security reviews. The new route/storage and permission-sensitive apply also meet the project's isolated VAPT trigger. Follow the user's standing instruction excluding VAPT unless explicitly changed. No release tag is part of this feature.

## Agent's calls for approval

- Apply the selected inventory and diagram changes atomically.
- Link existing inventory relations without overwriting them.
- Make diagram-only relationships an explicit persisted choice.
- Keep inventory deletion, endpoint changes and card creation outside Sync's implicit operations.
- Keep the entire review read-only on the canvas until the user applies or closes it.
- Recheck conflicting diagram saves through a shared digest protocol and keep receipts instance-local.

## Feature map coverage

Product features changed are Relations (4), ArchiMate (16) and Diagrams (18). The table includes every directed coupling involving those features from the current feature map. Additional platform checks follow.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| Cards & inventory | Relations | Reuse the inventory relation write and orientation path, preserving bulk and hierarchy callers. |
| Card page | Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Created relations appear through the existing relation/card events and card tabs. |
| Metamodel admin | ArchiMate | Read current mapping and viewpoint configuration during review and apply. |
| Relations | Calculations | New relations rerun dependent calculations through the existing shared service. |
| Relations | Data quality & flags | New relations rescore their endpoints through the shared service. |
| Relations | Costs | Preserve existing relation values and redact cost attributes to the caller. |
| Relations | Data Modeller | Honor business-object relation attribute rules and Master/cardinality guards. |
| Relations | Cards & inventory | Preserve the shared card-write path and relation lifecycle behavior. |
| Costs | Relations | Provider relation identities and cost semantics remain intact when linking existing rows. |
| PPM / Initiatives | Relations | Existing relation writers keep their shared service behavior. |
| BPM | Relations | Existing BPM relation creation retains its entry point and data contracts. |
| ArchiMate | Diagrams | Persist reviewed XML, native properties and inventory relation links in the same transaction. |
| ArchiMate | Metamodel admin | Resolve current mappings without redefining them from the drawing. |
| Data Modeller | Relations | Reuse business-object guards when a compatible relation is selected. |
| Data Modeller | ArchiMate | Shared shortcuts and download remain compatible and gain no Sync actions. |
| Diagrams | ArchiMate | Validate complete Exchange content and preserve other views. |
| Diagrams | Web portals | Native Sync grants no public inventory writes and preserves publication contracts. |
| Reports | Diagrams | Dependency-created diagrams participate in native Sync with stable diagram IDs. |
| Reports | ArchiMate | Reuse existing subtype defaults and native semantics from dependency creation. |
| ADR & SoAW | Diagrams | Diagram references retain their IDs across synchronization. |
| TurboLens & Compliance | Relations | Existing commit-created relation types and shared writers retain their behavior. |
| Calculations | Relations | Future or expired existing rows stay unchanged and never create duplicates. |
| Extensions | Diagrams | Gateway writes to sync-enabled diagrams follow the same stale-save checks. |
| ArchiMate | Relations (new) | The native editor creates reviewed inventory relations through the shared service. |
| Users, auth and card scope | ArchiMate, Relations | Preview and apply enforce current actor, domain, type and card authorization. |
| Settings / module flags | ArchiMate | Both native Sync endpoints enforce the enabled module. |
| Workspace transfer | ArchiMate, Diagrams | Remap model reference properties, invalidate omitted references and keep receipts local. |
| Excel and platform import/export | Relations | Existing imported rows keep their identities and relation write behavior. |
| REST / OpenAPI | ArchiMate, Diagrams | Define typed contracts and regenerate the version-agnostic API snapshot. |
| Audit / history / rollback | Relations, Diagrams | Use existing events and mutation batches, with diagram-only undo kept separate. |
| Live updates | Cards and relations | Reuse committed card events without introducing diagram polling. |
| Custom locales / translations | ArchiMate, Diagrams | Translate review, state, error and accessible labels using metamodel label resolvers. |
| Deploy | ArchiMate | Use an additive migration and validate receipts and legacy diagrams on populated data. |
| Manual and screenshots | ArchiMate, Diagrams | Document review, confirmation, retries, permissions and inventory writes. |
| Demo data / e2e | ArchiMate, Relations | Use isolated fixtures for a fresh relation, an existing row and an invalid mapping. |

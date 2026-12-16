# ArchiMate and Draw.io in the upstream sync

**Status** · Functional scope approved by the owner on 2026-12-15, including the 3.2 Access exception. The owner approved the versioned mapping store, keys and migration strategy. The revised API decision is option A, separate contracts for AREA 3.2 and upstream 4.0, including MCP. The owner approved separate controls for types, subtypes and relationships under one version selector in sections 1.4.1 and 1.4.2. Sections 1.4.3 through 1.4.11 cover the approved Dependencies view, diagram creation, Draw.io notation changes, version history, MCP destination choice, metamodel Save behaviour, card type colours and subtype preservation during transfer. Draw.io 3.2 and native Studio 4.0 are deferred. See the [future epics](#future-epics-and-follow-up-decisions). The complete specification and implementation plan still require separate approval. The integration baseline is [AREA c4c58a39a](https://github.com/TommasoChi/turbo-ea/tree/c4c58a39a) and [upstream 44ad51e20](https://github.com/vincentmakes/turbo-ea/tree/44ad51e20). This document covers the ArchiMate part of the sync. Technical conflict resolution and the implementation plan follow separately.

## Owner decisions and approaches

For the admin layout, the owner selected a single ArchiMate section with a **3.2 / 4.0** selector in each relevant metamodel form, consistent with the earlier [version mockups](2026-12-14-archimate-versions-design-assets/index.html). Two side-by-side panels would duplicate controls. A single shared mapping would silently impose the wrong shape or relationship on one version. For example, the fork maps Application to Interface as Association, while upstream defaults to Flow.

Use AREA for **3.2** and upstream for **4.0**, with independent values and no automatic translation between them. Keep AREA's richer Access modes including CRUD in both profiles. Preserve existing native Sync. Adopt Draw.io history now and record native history for a separate PR.

**Mockups requested** · The owner confirmed the existing selector design. [Interactive relation, type, dependency and history examples](2026-12-15-upstream-sync-design-assets/archimate-mapping.html) illustrate this proposal with fictitious data. [Capability matrix and deferred features](2026-12-15-upstream-sync-design-assets/archimate-to-be.md). The new mockup supersedes the older unavailable 4.0 state only where this spec enables Draw.io mapping. The old native Studio restrictions remain.

## Architecture decision approved on 2026-12-15

**One versioned mapping store, independent contracts.** Keep the approved AREA catalogue and mapping keys for inventory associations. The same card type or relation type can have different mappings in 3.2 and 4.0 without duplicating inventory objects. Each API reads and writes only its own profile. The storage decision covers inventory mappings and leaves the future native 4.0 model and exchange schema open.

- Keep every existing 3.2 association, default, explicitly cleared preference, viewpoint and diagram intact. Scope uniqueness and preferred shapes by version, including the all-subtypes case.
- Load the upstream 4.0 elements and default mappings into this model for Draw.io and Dependencies. The model accommodates multiple associations per version. The 4.0 picker initially exposes one effective choice per scope. The native Studio 4.0 editor remains unavailable.
- Use one versioned relation mapping per inventory relation type and version, holding relationship, Access mode (including CRUD) and reversal. Preserve canonical 3.2 Access endpoints. Keep the API field names and behavior of each profile as defined in section 1.3.
- Adapt upstream migration 186 to the fork's migration chain (head 225 at analysis time). Preserve 3.2 data first, seed 4.0 independently and verify existing installations and clean installs before retiring legacy fields. Do not copy 3.2 preferences into 4.0 or silently convert drawings.

### Keys and migration strategy approved by the owner

Preserve every existing UUID primary key. Version catalogue entries and mappings while keeping a single inventory card, card type or relation type. A catalogue key may recur across releases. A lookup must identify exactly one release.

| Table | Integrity rule |
| --- | --- |
| `enterprise_objects`, `archimate_viewpoints` | Each catalogue has a unique pair `(archimate_version, key)`. |
| `enterprise_object_card_mappings` | Reference the Enterprise Object by the composite foreign key `(archimate_version, enterprise_object_key)`. Keep the existing card type reference. Allow multiple distinct objects per version, type and subtype, with at most one preferred shape in each scope. Treat a null subtype as one all-subtypes scope for both uniqueness checks (`NULLS NOT DISTINCT`). |
| `archimate_viewpoint_objects` | Use the same version column in the two composite foreign keys to viewpoint and Enterprise Object. Include version in the unique association. This prevents a viewpoint from selecting an object of another release. |
| `archimate_viewpoint_examples`, `archimate_viewpoint_tab_cards` | Reference `(archimate_version, viewpoint_key)` and include version in the tab association's uniqueness rule. |
| `diagrams` | Reuse the version column from migration 225 for the composite viewpoint reference. Keep native diagrams on 3.2 and preserve diagrams without a viewpoint. Require a null native viewpoint and version for non-native diagrams. Keep the Draw.io profile separate. |
| New `archimate_relation_mappings` | Use a UUID primary key, a foreign key to `relation_types.id` and a unique pair `(relation_type_id, archimate_version)`. Store relationship, Access mode and inversion together. CRUD flags stay on each inventory relation. |

### Upgrade and recovery

1. **Prepare.** Adapt upstream's ArchiMate migration to follow the verified fork head (225 at analysis time). Revision 186 already belongs to bookmark queries in AREA. Rehearse a clean install, an upgrade with representative synthetic data and recovery in isolation. For deployment, pause writers including background jobs and verify a fresh restorable backup before changing the schema.
2. **Preserve 3.2.** Add version fields where missing and populate existing catalogue and mapping rows as 3.2. Copy the relationship settings from `relation_types` into the versioned table. Preserve cleared choices and dormant Access inversions. Leave existing diagram IDs, links and XML untouched. Stop on duplicate logical keys or broken foreign keys. A stored subtype key can outlive its subtype definition. Preserve that historical mapping without creating a subtype or making it selectable. Section 1.4.11 protects existing local definitions during import.
3. **Switch constraints and readers.** Validate the new unique keys and composite foreign keys before dropping the old references and then global key uniqueness. Require a version on catalogue and mapping rows. Switch all readers and writers to the shared versioned store before loading 4.0. Keep old processes stopped. Bind each API and its consumers to the matching version, including MCP. Keep the existing AREA 3.2 interface available when its storage changes. Retained database columns have no independent read or write path.
4. **Initialize 4.0.** Load the upstream catalogue and apply the eligible defaults in section 1 once. Preserve overrides, explicit blanks and extension ownership on repeat runs. Never infer 4.0 preferences from 3.2.
5. **Verify before reopening writes.** Compare all original UUIDs, associations, defaults, viewpoints, Access modes, inversion flags and diagram contents with the baseline. Test duplicate keys across releases, rejection of duplicate keys within a release, cross-version links and competing defaults. Check that historical subtype keys survive unchanged and that every foreign key resolves. Compare clean and upgraded installations for built-ins eligible for the same defaults.
6. **Recover or retire.** On failure before reopening, roll back the transaction or restore the verified backup and matching application. After writes resume, preserve subsequent changes through a corrective migration or explicit reconciliation before restoring. Remove obsolete columns in a later release after compatibility checks pass.

### 1.3 Separate API contracts (option A, owner decision)

This decision supersedes the earlier proposal to standardize all clients on upstream fields. Keep AREA 3.2 and upstream 4.0 contracts separate throughout this sync. Keep existing clients on their own request and response formats. A shared inventory record or admin form does not imply a common ArchiMate payload.

| Concern | AREA 3.2 | ArchiMate 4.0 notation for Draw.io |
| --- | --- | --- |
| Types and subtypes | Keep Enterprise Object associations, eligible choices, explicit preferences, resolution status and `archimate_shape_choice`. | Use upstream `archimate_element` for the type and optional subtype override. |
| Relationships | Preserve `archimate_type`, `archimate_reversed` and `archimate_access`, including CRUD and the 3.2 Access exception. | Preserve upstream `archimate_relationship` and `archimate_inverse`. Keep the AREA Access and CRUD enhancement scoped to this profile, with its own validation. |
| Validation | Keep the current native 3.2 taxonomy, relationship matrix, viewpoints, Exchange XML handling and Studio Sync. | Validate supported identifiers against the pinned upstream Draw.io catalogue. This checks notation choices only. It establishes no native model or XML conformance. |
| Clients | Existing AREA frontend, MCP and extension consumers retain their 3.2 behavior. | Keep 4.0-specific data and client handling separate. Never translate a 3.2 selection into a 4.0 default. |

**Source and limits.** Derive the 4.0 display vocabulary and behavior for Dependencies and Draw.io from [upstream's catalogue](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/archimate.py) and its pinned Draw.io 32.7.10 library. Keep those validators separate from [AREA's native package](../../../backend/app/services/archimate/). Avoid the Python name collision between that package and upstream's `archimate.py`. Describe this capability as ArchiMate 4.0 notation for Draw.io. Do not infer an XSD, a complete metamodel, allowed relationship pairs or native import and export behavior from shapes.

**Independent writes.** Preserve existing endpoint behavior for each client. An omitted setting leaves stored data unchanged. A clear applies only to its own profile and scope. Reject ambiguous input instead of guessing the version. Editing a shared type, replacing a subtype list or saving a relationship through one contract must preserve the other profile's mapping. The parent form still commits all edited drafts in one transaction. Validate each draft independently and check permissions, extension ownership, stale edits and audit records. Never rely on two successive client saves for atomicity.

**MCP and extensions.** Preserve the existing `get_archimate_mapping()` 3.2 response, including all eligible associations and subtype sets. Document in the tool description that `archimate_reversed` is the stored flag. For 3.2 Access, consumers must ignore it even if true. Keep explicit 4.0 mapping reads separate from the 3.2 payload. Native creation, update, validation and viewpoints remain 3.2 only. Adopt [upstream's Draw.io update tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/mcp-server/tests/test_write_tools_v2.py) and preserve the stored notation, profile and unrelated settings when MCP replaces XML. Keep extension-owned contributions, authorized diagram operations and stored-version checks intact. Check What-if, Organization and SWOT before replacing SDK interfaces.

**Future native 4.0.** The owner will supply the XSDs for the native implementation. Use them with the relevant specification to design and test the native model, exchange format and validation rules. Reassess API unification only after that implementation is available and tested. No automatic conversion or commitment to converge the two contracts.

**Administrative writes.** See [one Save for independent mapping drafts](#149-one-save-for-independent-mapping-drafts-approved). This operation configures the metamodel only.

## 1. Configure the metamodel once per profile

An administrator with `admin.metamodel` opens a new or existing card type, subtype or relation type. In the ArchiMate section, the selector changes only that section. The ordinary form fields remain in place. These choices belong to the type and subtype, never to an individual inventory card.

- Start at 3.2 when available. Keep both drafts while switching. One Save validates and applies all changed mappings with the parent form, or none. Cancel discards both drafts. On errors, focus the first invalid profile and field, keep both drafts and explain the issue. If data changed elsewhere, refuse a silent overwrite and offer reload. Read-only viewers cannot change either profile.
- Never overwrite 3.2 settings during upgrade. Preserve explicit blanks, alternative mappings and user preferences. Initialize missing 4 values for eligible built-ins following [upstream defaults](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/alembic/versions/186_archimate_mapping.py). Preserve custom values. The one additional default applies to an unmapped self-relation whose key ends in `Successor`, even on a custom type. Assign Triggering with inversion on during initial 4.0 backfill or when Supports Lineage first creates the relation type. Do not reapply the default on unhide, repeated migration, explicit clearing or legacy import. Never overwrite an existing mapping. Exclude extension-owned entries, including subtypes carrying an extension stamp, before applying defaults or this exception. For example, Data Object may use Business Object in 3.2 and Data Object in 4.
- **3.2 shapes** use the current Enterprise Object links. Card Types and Card Mapping edit the same preference. Use the exact subtype scope first, then the type only when the scope is absent. Choose a sole eligible shape automatically. Several require an administrator preference. An ambiguous or ineligible scope remains visible with its reason and cannot silently fall back. Clearing the preference preserves associations.
- **4.0 shapes** follow the upstream picker, with a single element per type and optional override per subtype. Clearing the override restores type inheritance. An unmapped card retains its standard appearance. The picker reads the shared catalogue’s 4.0 entries. No native 4.0 viewpoint or drawing is created.
- **Colour** follows the [card type palette rules](#1410-card-type-colours-and-concurrent-edits-approved). Switching the mapping profile never recolours the inventory.

### 1.4.1 One selector and two separate element pickers (approved)

For both creation and editing of card types and subtypes, keep the [version selector in the approved mockup](2026-12-15-upstream-sync-design-assets/archimate-mapping.html). It chooses the configuration being edited. It never converts an existing diagram.

- **3.2** keeps the [AREA shape field](../../../frontend/src/features/admin/metamodel/ArchimateShapeField.tsx), its Enterprise Object choices, eligibility checks, preferred shape and native previews.
- **4.0** replaces the pending-catalogue message in these forms with the [upstream Draw.io picker](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/admin/metamodel/ArchimateElementPicker.tsx) and its generated previews. Keep its own catalogue, unknown-ID display, subtype inheritance and API fields.
- Keep the two implementations and their icons in distinct modules. Both branches use the names `ArchimateElementPicker` and `ArchimateElementIcon`. Preserve both implementations when resolving those file conflicts. Keep both drafts in the containing form so changing profiles neither discards edits nor triggers a save. Preserve existing discard safeguards when leaving the form.

### 1.4.2 Relationship and inversion controls (approved)

Use the same profile selector when creating or editing a relation type. Keep two independent panels, drafts and API contracts. Switching panels preserves both drafts and the inventory endpoints and verbs. Save and Cancel follow the parent form rules in section 1.

| Panel | Controls and behaviour |
| --- | --- |
| AREA 3.2 | Keep the AREA relationship picker, fixed Access modes and CRUD. Add a live direction preview. For Access, show inversion off and disabled, explain the canonical endpoints and keep any dormant stored flag inactive. |
| Draw.io 4.0 | Reuse [upstream ArchimateRelationshipControls](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/admin/metamodel/RelationTypesPanel.tsx#L127) with its own relationship list, inverse switch and text preview. Extend Access with fixed modes and CRUD. Apply the 4.0 rules in section 2, including explicit Flow direction. |

**Preview.** Name the effective source and target after applying the selected profile's inversion rule. Show Access arrowheads and explain the operation in text. For example, when an application reads a data object, the read arrow points towards the application. The application remains the reader. A CRUD preview must identify simulated flags separately from the flags on a saved relation. Follow the [direction rules](#2-configure-a-relationship-and-read-its-direction) for rendering and saving.

**4.0 contextual help.** For Application Component and Data Object, explain that Assignment can identify the authoritative repository while Access describes reading or writing. Keep the existing Access default for `relAppToDataObj`. Never infer ownership from a CRUD flag, change the mapping automatically or treat a mapping as a record-level declaration. See [future native modelling work](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#native-40-relationship-modelling) and the [reference index](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#modelling-references).

### 1.4.3 Personal notation for Dependencies (approved)

Extend the existing [LdvNotationSelect](../../../frontend/src/features/reports/LdvNotationSelect.tsx) in both the Dependencies report and the card's Dependencies section. Use one [AREA preference](../../../frontend/src/features/reports/ldvDisplaySettings.ts) per signed-in user in the current browser. Both surfaces read and update that same preference.

| Choice | Stored preference | Display |
| --- | --- | --- |
| Standard | `standard` | Existing AREA card and line styles. Default for new users. |
| ArchiMate 3.2 | `archimate-3.2` | AREA shapes and relationship rules. |
| ArchiMate 4.0 | `archimate-4.0` | Upstream Draw.io notation using the 4.0 mappings. |

Read the old personal `archimate` value in `tea.ldv.notation.v1:<userId>` as 3.2. Write the explicit values above on selection. Ignore the unscoped upstream `notation` field in `tea.ldv.display.v3` while retaining unrelated display settings. Never take a preference from a different account or a saved report. Missing or unknown preferences fall back to Standard.

These values belong to the view only. Switching does not rewrite a saved diagram, convert XML or change metamodel mappings. In particular, the legacy unversioned `archimate` notation **inside an upstream Draw.io drawing** still means 4.0 as described in section 4. Apply the module and permission rules in section 3. A temporary fallback must preserve the user's preferred notation.

### 1.4.4 One dependency graph with three renderings (approved)

The report and the card use one [layered dependency view](../../../frontend/src/features/reports/LayeredDependencyView.tsx). Apply access, date, lifecycle and user filters to the underlying records before summarizing or drawing them. Keep one graph and layout, with separate rendering rules. Switching modes preserves the visible inventory, filters, viewport, dragged positions and bends. Anchor lines to the visible node outlines.

| View | Nodes | Relationship lines in detail mode |
| --- | --- | --- |
| Standard | AREA's usual inventory cards, with their configured labels, icons and colours. | Use the existing summary of one line per card pair and relation type. Keep the underlying records available. |
| ArchiMate 3.2 | AREA native shapes, glyphs and Enterprise Object preferences. | Keep one line per visible record. Apply AREA's 3.2 relationship matrix, direction rules and Access modes. |
| ArchiMate 4.0 | Use [upstream shapes](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/reports/ArchimateNodeShape.tsx) and colours for this sync. | Keep one line per visible record. Use [upstream markers and direction rules](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/reports/ldvArchimateEdges.ts) with the approved Access and CRUD extensions in section 2. |

In both ArchiMate views preserve record IDs, attributes and direction, including parallel and opposing relationships. Keep lifecycle styling and expose the verb, description and relevant flow or Access information in accessible tooltips. If an eligible card or line cannot be drawn in the selected notation, keep it visible in Standard style and explain why. Never guess a shape from the other profile, validate 4.0 against the 3.2 matrix or expose an excluded record. Aggregated connectors represent groups and counts only.

Standard here means the inventory view. Creating a Draw.io Standard drawing is a separate, explicit export action. The 4.0 rendering and interpretation adopted from upstream are provisional. Review both under [AM-09](#future-epics-and-follow-up-decisions) before relying on them for native 4.0 modelling.

### 1.4.5 Create a diagram from Dependencies (approved)

Keep the two AREA toolbar actions on the report and card. Add the [upstream notation menu](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/reports/LayeredDependencyView.tsx#L2373) to the Draw.io action. Keep the existing Studio 3.2 viewpoint and review dialog. The combined destination list in the mockup illustrates the choices across both actions.

| Current view | Draw.io action | Studio action |
| --- | --- | --- |
| Standard, detailed | Preselect Standard. | Review in Studio 3.2. |
| ArchiMate 3.2, detailed | Require an explicit choice between Standard and ArchiMate 4.0. | Review in Studio 3.2. |
| ArchiMate 4.0, detailed | Preselect ArchiMate 4.0. | Recompute the 3.2 mapping before review. |
| Aggregated, any notation | Keep the same notation choices and require confirmation before exporting the groups and counts. | Disable creation and explain how to return to detail. |

**Draw.io export.** Keep AREA's [export inputs](../../../frontend/src/features/reports/ldvDiagramExport.ts) for cards, relationships, layers, groups, connectors and freeforms. Apply upstream's 4.0 shapes and line markers only to eligible inputs when requested. Preserve proposed cards as freeforms without inventory IDs, even when no inventory card is present. Pass the selected notation, XML, label settings and actual linked card IDs through the existing save path.

**Embedded and managed diagrams.** Preserve [AREA's creation callback](../../../frontend/src/features/reports/LayeredDependencyView.tsx) and [extension integration](../../../frontend/src/lib/extensionHost.tsx). If a managed diagram already exists, open it. Otherwise call the supplied `onCreateDiagram` once when present. Use the ordinary create API only when no callback is supplied. A failed callback must never trigger a second creation through the API. Keep permission checks separate for each destination.

### 1.4.6 Change notation in an existing Draw.io drawing (approved)

Adopt [upstream's notation action](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/diagrams/DiagramEditor.tsx#L3706) for Draw.io Standard and ArchiMate 4.0 only. Confirm a switch in either direction or an explicit reapplication of current mappings. Cancel leaves the drawing untouched. Undo must restore the prior appearance and notation together, including the value used on the next save. Keep Studio 3.2 and its Exchange XML outside this operation.

| Drawing item | Resolution and preservation rules |
| --- | --- |
| Linked inventory card | Use its current authorized inventory type and subtype, preferring the subtype mapping. If required inventory data cannot be loaded, do not apply a partial redraw. |
| Pending card | Read the type and local `cardSubtype` from the [AREA drawing cell](../../../frontend/src/features/diagrams/drawio-shapes.ts). Preserve its temporary ID, name, description, subtype and pending state. Never look up a temporary ID as a real card. Keep the [required Data Object subtype check](../../../frontend/src/features/diagrams/cardSync.ts) for any later, explicit sync. |
| Unmapped or manual shape | Use Standard styling for an unmapped inventory type. Leave hand-drawn shapes and freeforms alone. If a type is unavailable or hidden, preserve its drawing and report skipped items without disclosing restricted inventory data. |
| Relation | Preserve the stored relationship, direction and Access rendering until an explicit update. Resolve pending direction from the drawing and linked direction from the inventory record. Keep pending ArchiMate lines half opaque. If the direction cannot be established, leave the line as drawn and flag it as skipped. |

Preserve geometry, positions, connections, labels and compatible manual formatting. The action changes the drawing only. It never creates or modifies inventory cards or relations, marks pending objects as synchronized or starts Sync.

### 1.4.7 Draw.io version history and restore (approved)

Follow the [restore flow](../../../.claude/rules/diagrams.md#drawio-version-history-and-restore) for Standard and ArchiMate 4.0 drawings. Adopt [upstream's version service](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/diagram_versions.py) and adapt its [migration 188](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/alembic/versions/188_diagram_versions.py) to the verified fork migration chain. Preserve AREA's existing revision 188 for decision references.

1. **Preview.** Require `diagrams.manage` and check the diagram kind and revision ownership on every history operation. Show a read-only preview of all pages. Warn about unsaved changes and pending items. Cancel leaves the editor and draft intact.
2. **Restore.** Recheck access and restore the selected drawing as a new numbered revision with its source revision recorded. Apply the retention rules in section 4 in the same transaction. On failure, leave the current drawing, draft and history intact. After success, stop stale autosaves, discard the superseded draft and reload the drawing.
3. **Preserve inventory.** Recalculate `card_refs` from the restored XML. These IDs describe the cards shown on the canvas. Keep the current explicit diagram-to-card associations in `diagram_cards`, name, description and sharing settings. Never roll back inventory cards or relationships.
4. **Compare and review.** Reuse [AREA's inventory comparison](../../../frontend/src/features/diagrams/staleCheck.ts) after reload. Report visible renames, archived or deleted cards, removed relations and changed flow directions. Never report a hidden item as deleted or expose restricted details. Preserve historical notation until an explicit update. Flag pending items for review before any separate Sync so a restored draft cannot silently duplicate a card or relation. The user can leave the drawing as restored or accept updates individually.

**Future Studio parity (AM-02).** Apply this same preview, confirmation, new revision, comparison and user decision flow to native Studio when its own history is built. Use native permissions, language, viewpoint, Exchange XML and reviewed Studio Sync. Draw.io history endpoints must never accept native diagrams.

### 1.4.8 MCP diagram creation and destination choice (approved)

One creation request targets one diagram in one editor. See the [MCP choice flow and editor support matrix](../../admin/mcp.md#choosing-a-diagram-editor). The assistant asks for the missing choice before generating XML or invoking a creation tool. For a general request, ask “Draw.io or ArchiMate Studio?” For Draw.io, offer Standard or ArchiMate 4.0. Studio supports only ArchiMate 3.2 in this sync. If the user asks for ArchiMate without specifying a version or editor, offer the two valid ArchiMate destinations together. Skip questions whose answer is already determined.

| Resolved choice | Creation path |
| --- | --- |
| Draw.io Standard | Use [create_diagram](../../../mcp-server/turbo_ea_mcp/server.py) with Draw.io XML and Standard notation. |
| ArchiMate 4.0 | Use the same Draw.io tool with an explicit 4.0 notation choice and Draw.io XML. Persist the upstream ArchiMate notation. |
| ArchiMate 3.2 | Use [create_archimate_diagram](../../../mcp-server/turbo_ea_mcp/server.py) with native Exchange XML and an authorized viewpoint. |

The server validates the selected combination. The current Draw.io tool needs explicit notation support. Reject Draw.io 3.2, Studio 4.0 and conflicting choices without writing. Ask for clarification instead of silently substituting another editor. A cancelled request, missing permission or failed validation creates nothing. Preserve the existing dry-run and confirmation safeguards for the selected path. A preview creates no diagram. After confirmation, submit one creation and return its diagram ID. Do not retry in the other editor. Neither the Dependencies preference nor the presence of two configured mappings selects a destination on the user's behalf.

### 1.4.9 One Save for independent mapping drafts (approved)

Keep the existing Save button on each administrator form. Submit one request to the [existing metamodel endpoint](../../../backend/app/api/v1/metamodel.py) for the edited resource. Use the card type endpoint for types and their subtypes, and the relation type endpoint for relationships. Keep each profile's fields and validation rules separate as specified in section 1.3. No new endpoint is required.

- Include the parent form edits and only the changed mapping settings. When both profiles changed, send both sets of edits in the same request. Preserve any omitted profile, even when replacing a subtype list. A deliberate clear applies only to its own profile and scope.
- Validate the parent, permissions, ownership, stale edits and each submitted profile before committing. Save the changes and their audit records in one database transaction. Any failure rolls back the whole submission, including otherwise valid edits. Keep the drafts visible and identify the affected profile and field.
- Cancel discards both drafts without a write. Switching profiles never submits the form. Saving configuration never calls either MCP diagram creation tool, creates a diagram or redraws an existing one.

### 1.4.10 Card type colours and concurrent edits (approved)

Keep [AREA's palette dialog](../../../frontend/src/features/admin/metamodel/PalettePresetDialog.tsx) and [existing palette behaviour](2026-12-11-archimate-colors-shape-preview-design.md). Add a 3.2 / 4.0 source selector to the preview. Use the same accent colours and optional shades for both sources.

| Preview source | Type-wide mapping used |
| --- | --- |
| 3.2 | Resolve the AREA Enterprise Object preference for the card type and use its native layer. |
| 4.0 | Resolve the type's upstream `archimate_element` and use the colour family from the Draw.io catalogue. |

Ignore subtype overrides for this operation. Show current and proposed colours and the count of unresolved types excluded from the preview. Never substitute the other profile when a mapping is missing or ambiguous. Each inventory type retains one shared accent. Diagram fills follow the selected notation. Changing the source only refreshes the preview. Apply and Restore defaults require explicit actions.

The palette operates on multiple independent card types. For each changed type, send the proposed `color` and the preview's original `expected_color` through the existing guarded PATCH. On `409 type_color_changed`, preserve the concurrent edit, list the affected type and continue with the other types. Refresh the preview before retrying. Keep successful changes. Section 1.4.9 still applies to all edits within one administrator form.

### 1.4.11 Preserve mapped local subtypes during workspace transfer (approved)

Match subtypes by their stable key within the card type. Before replacing a subtype list, compare it with the destination after applying the existing extension contribution protections. If the incoming list omits a local subtype with an ArchiMate mapping in either profile, retain its local definition, associations, preferences and overrides. Identify the retained type and subtype in the import preview. Apply the same result after rechecking permissions and destination changes. Repeating the import must not duplicate the subtype or its mappings.

An absent subtype is different from an explicit clear of the 4.0 override on a subtype present in the file. The latter restores type inheritance for 4.0 only. Removing a retained local subtype requires a separate, explicit administrator action. Preserve the existing rules for unmapped subtypes and extension-owned contributions.

## 2. Configure a relationship and read its direction

Each version keeps its own relationship, access mode when applicable and **ArchiMate direction is reversed (target → source)** setting. The preview names both endpoints in the effective order. Never swap the inventory record or its verbs. Reopening the dialog must show the saved values for each version.

| User action or state | Expected result |
| --- | --- |
| Select a relationship | Show the matching version's choices and a live direction preview. Reverse changes only that profile. A second toggle restores the original order. |
| Remove the mapping | Disable reversal, clear its effective value and omit Access mode on save for this profile. Preserve the underlying inventory attributes. |
| Select Access | Offer generic Access, Read, Write, ReadWrite and CRUD. A fixed mode overrides CRUD for rendering. Existing generic upstream Access stays generic until explicitly changed. |
| Select CRUD | Read the four flags on **each recorded relation**. Do not edit them in this mapping dialog. The mockup flags only simulate an example. |
| Select another relationship | Hide Access controls and discard the inapplicable mode on save for this profile only. Never copy a suppressed inverse flag into a new relationship. |
| Select Flow in 4 | An explicit forward, reverse or bidirectional flow on a record wins over the type's inverse setting. Explain that the switch supplies the fallback for records without a flow direction. |

| R flag | Any C, U or D flag | Access mode |
| --- | --- | --- |
| No | No | Generic Access |
| Yes | No | Read |
| No | Yes | Write |
| Yes | Yes | ReadWrite |

C means create, R read, U update and D delete. Missing flags count as false. These describe what the modeled application does with data. They grant no user permissions.

**Approved direction policy.** Start from the inventory type's source and target even when traversing an incoming edge. Apply reversal once, independently for each profile, with the following exceptions and examples.

- **3.2 Access** runs from the active structure or behavior element to the passive structure element. In AREA, keep the canonical endpoints in Studio 3.2 and Dependencies, even for an incoming traversal. The [native resolver](../../../frontend/src/features/archimate/mapping/resolveMapping.ts) ignores the inventory inversion flag for Access. Show the switch disabled and off with an explanation. Preserve a dormant legacy flag during migration and unrelated edits. Use the same effective direction for the verb in filtered views and for MCP instructions.
- **4.0 Access** preserves upstream inversion. Reverse changes the modeled source and target before drawing the chosen access mode. CRUD still yields the same mode. Read points from the passive end to the active end, Write the opposite and ReadWrite both ways. Generic Access keeps the version's default drawing. Show the effective endpoints and mode in words even where marker styles look similar.
- For other directed relationships the two switches work independently. An inverse Serving mapping on Organization uses Application draws Application serving Organization. Sync still records the original inventory orientation. For undirected Association swap the endpoint labels in the preview when reversed and keep the line arrowless. The distinct upstream 4 Association (Directed) displays the arrow toward the effective target.

### Access markers in ArchiMate 3.2

Correct the existing Read and Write markers in Studio 3.2 and both Dependencies hosts (report and card) during this sync. Keep the application as source and the data object as target in this example. The arrow shows the movement of data. It does not change the direction of the relationship.

| Resolved mode | Diagram | Arrowhead |
| --- | --- | --- |
| Read | Application ← Data Object | Source only |
| Write | Application → Data Object | Target only |
| ReadWrite | Application ↔ Data Object | Both ends |
| Generic Access | Application — Data Object | Neither end |

Apply the table after resolving a fixed mode or CRUD. Keep the dotted line. Existing diagrams must render correctly when reopened without a save or migration. Do not swap endpoints, rewrite native XML, change stored CRUD flags or alter the Draw.io 4.0 renderer.

**3.2 references.** The normative reference is [The Open Group, ArchiMate 3.2, C226](https://publications.opengroup.org/c226), §5.2.2, Access Relationship. The [online chapter](https://pubs.opengroup.org/architecture/archimate32-doc/ch-Relationships-and-Relationship-Connectors.html#sec-Access-Relationship) requires sign-in. The [Linked.Archi 3.2 guide](https://meta.linked.archi/docs/guide/archimate/archimate-3.2-modeling-guide/) distinguishes the modes of the same relationship. [Gerben Wierda’s 3.2 notation sheet, page 3, Relations](https://ea.rna.nl/wp-content/uploads/2023/08/archimate-sheets-en-20230805-s.pdf#page=3) explains the arrow direction. [Archi 5.3.0’s renderer](https://github.com/archimatetool/archi/blob/053584561356f7ec82477264178750af49ef78b0/com.archimatetool.editor/src/com/archimatetool/editor/diagram/figures/connections/AccessConnectionFigure.java#L62-L85) provides an independent implementation check for all four modes.

## 3. View dependencies and create a drawing

Apply the [personal notation preference](#143-personal-notation-for-dependencies-approved) on both surfaces. If mapping discovery fails, preserve the preference and filters, show a Retry action and disable creation for that profile until the mapping is available. Preserve date, filters, viewport, layout, dragged positions and bends when switching.

- Use the [shared graph and rendering rules](#144-one-dependency-graph-with-three-renderings-approved) for the visible nodes and lines. Changing the view alone never creates or updates a diagram.
- Keep group boxes, counts and hierarchy decorations as visual constructs. Draw.io can export an aggregate after its existing warning. Never invent individual relationships from a group connector. Native creation requires detail and explains the restriction.
- Follow the [creation actions and defaults](#145-create-a-diagram-from-dependencies-approved). Creating a drawing never changes the personal view preference. The combined mockup preselects Studio 3.2 for a detailed 3.2 view. In an aggregated 3.2 view, ask the user to select a Draw.io destination or return to detail. Standalone Draw.io creation starts in Standard. Changing notation in a pending form preserves the proposed name. When exporting detailed ArchiMate from Standard, use the filtered relation records, including rows collapsed on screen. For Standard export, use the representative edges.
- **Draw.io** supports only Standard and ArchiMate 4.0 in this sync. Keep 3.2 out of the editor, exporter and creation menus. Reuse upstream 4 shapes and generated markers. If no compatible stencil exists, retain a visible standard shape and explain it. Never silently substitute the other version.
- **Studio** creates native 3.2 only, even when viewing 4. Re-resolve the graph under 3.2 before review. Include off-screen cards, preserve per-record identity, require an authorized viewpoint and review shapes, ambiguous choices and exclusions. Recheck access and graph freshness before saving. A stale preview must be refreshed. Repeating an unchanged submission must not duplicate a diagram. Keep the 4.0 disabled explanation and the [existing Studio creation journey](2026-12-09-archimate-dependency-view-design-assets/mockups.html).
- Preserve independent permissions. Draw.io creation, editing and history require the existing diagram management rights. Native operations require the enabled module and the applicable layer and viewpoint permissions. Hiding Studio must not grant access to native data. Without the module, keep Standard and upstream 4 available under ordinary diagram and inventory rights. Suppress 3.2 choices that require native mapping data. Preserve existing saved Draw.io rendering. Apply authorization on the server as well as in the UI.

## 4. Reopen, synchronize and restore

A diagram's editor kind, drawing notation and saved revision number are distinct. Opening a diagram, including through Recent activity, resources, links or an embedded viewer, routes to the correct editor or authorized viewer. Conceal inaccessible activity. Deleted items have no open link.

**Draw.io.** Treat absent notation as Standard. Existing upstream ArchiMate drawings with no explicit profile mean 4. Keep the 4.0 notation on ArchiMate drawings across pages, duplication, recovery and MCP canvas changes. Follow the [notation change rules](#146-change-notation-in-an-existing-drawio-drawing-approved). Newly drawn lines use the current mapping. Preserve labels, thumbnails, user styles outside the notation and unrelated settings. Keep the editor open on save failure.

**Studio Sync already exists.** Preserve [PR #162](https://github.com/TommasoChi/turbo-ea/pull/162) and its [review and confirmation mockups](2026-12-11-archimate-native-sync-design-assets/mockup.html). An architect can review inventory name or mapping changes and link or create eligible inventory relations. Apply only selected, confirmed and authorized operations. An ordinary save creates no inventory relation. Accepting a label refresh never renames a card. Resolve stale or repeated submissions using the existing checks. Never invoke Studio Sync as a side effect of Draw.io save, redraw, restore or migration.

**Draw.io history in this sync.** Retain the latest 20 saved revisions per drawing across Standard and ArchiMate 4.0. A successful XML change or restore records all pages, profile, labels and view settings together. Before replacing non-empty XML whose outgoing drawing is absent from the latest revision, first retain the actual outgoing state with its previous timestamp and unknown author. Both the baseline and restore count toward 20. A view-only update by itself adds no revision. Show revision, author, date and page count. A manager can preview and confirm restoration. Warn if restoration would discard unsaved changes. Cancel keeps the unsaved drawing intact. A restore follows the [inventory and link rules](#147-drawio-version-history-and-restore-approved) and creates a new revision. A failed operation adds no revision. Preserve multipage recovery. Exclude native Studio models, public viewers and unauthorized users from these endpoints. Keep revision history local during transfer. Preserve current drawing metadata on round trip, local native defaults and the destination's access settings. Never fabricate prior versions from event history.

**Workspace transfer.** Apply the [mapped subtype preservation rule](#1411-preserve-mapped-local-subtypes-during-workspace-transfer-approved). Keep AREA 3.2 Enterprise Object links, preferred shapes and viewpoint configuration local to the destination. Preserve the existing handling of native relations. When transferring metamodel types, include the 4.0 type element, subtype override, relationship, inverse setting and Access mode, including CRUD. Preview and apply must agree.

- A missing 4.0 column in an older bundle preserves the destination field. In a legacy type sheet without the element column, match existing subtype elements by subtype key even if the subtype list is replaced. In a current sheet an explicitly cleared subtype override restores type inheritance.
- A present, explicitly empty type or relationship clears that mapping. Clearing the relationship also clears inversion and Access mode. A blank inverse cell preserves its value, while explicit false turns it off. A blank Access mode on Access selects generic Access. Removing Access as a relationship clears the mode even if an old sheet omits that column. New records imported without 4.0 mapping columns have no implicit mapping, inverse or CRUD setting, even for a custom Successor.
- Report unknown values in the import preview. Skip the invalid mapping as a unit and keep the destination value during apply. Recheck destination permissions and stale previews. The merge must not reset existing local 3.2 selections.

**Deferred work.** See the [epic register](#future-epics-and-follow-up-decisions) for editor and history work outside this sync. Preserve the versioned catalogue and mapping structures without automatic migration between profiles.

## Acceptance and evidence

**MCP creation.** Exercise generic, editor-only, ArchiMate-only and fully specified requests. Verify the three valid destinations, explicit notation on reopen, one final creation in the selected editor and zero creations on preview, cancellation, incompatible editor/version pairs or permission denial. Saving metamodel settings must never invoke diagram creation.

**Separate contracts.** Replay existing AREA 3.2 and upstream 4.0 requests against the same type and subtype. Verify each response against its own contract. Check that changing or clearing either mapping leaves the other intact, including subtype list replacement. Cover multiple 3.2 shapes, no preferred shape, inherited 4.0 values, inversion and CRUD. Verify one request for a 3.2-only edit, a 4.0-only edit and a combined edit, and none on Cancel. An invalid or stale change in either draft must leave both profiles and the parent unchanged, with no partial audit of a successful save. Correct the invalid field and verify that both drafts are still available for one retry. Verify the unchanged MCP 3.2 output, independent 4.0 mapping reads and a Draw.io XML edit with its profile and settings intact. No 4.0 notation request may enter native 3.2 XML validation.

1. Save different type, subtype, relationship and reversal choices under both versions. During creation and editing, change a 3.2 shape, switch to 4.0, change its shape, then return to 3.2. Verify the correct picker, preview and retained draft at each step, with no intermediate writes. Test one Save, Cancel, reopen, stale submissions, cleared values and permission denial. Verify that migration preserves existing 3.2 preferences and badges. Preview both palette sources with different mappings and a missing mapping. Verify no writes on source switch. Change one colour from another session after preview, then apply. Confirm that the conflicting type keeps the concurrent colour, other changes succeed and the conflict is reported. Check optional shades and Restore defaults.
2. Exercise both panels on create and edit. Verify independent drafts, inversion previews, the disabled 3.2 Access switch, 4.0 Assignment guidance and unchanged inventory verbs after Save. Check all 16 CRUD flag combinations per profile, fixed modes, missing attributes, stale 3.2 inverse flags, ordinary reversed and incoming lines, both flow directions and bidirectional Flow. Compare card, report, export and reopen. With a dormant true flag on Access 3.2, verify the unchanged raw MCP response, the canonical verb in filtered views and the effective endpoints in Studio and Dependencies. Test the arrowheads independently of endpoint order. Validate native 3.2 only against its own matrix.
3. Check all three choices across the report, card and reload. Switch accounts in the same browser. Test a legacy AREA preference, an unscoped upstream setting and a legacy Draw.io drawing together. Verify that only the personal preference changes and that a temporary mapping failure preserves it. Exercise both hosts in detailed and aggregated mode with duplicate, opposite, invalid and unmapped relations. With two records of the same type and direction between the same cards, verify one Standard summary and two individually identifiable lines in each detailed ArchiMate view. Check retained positions, bends, filters and viewport after switching back. Compare visible data and actual saved links. Check the three creation destinations in both hosts. Cancel a different destination and verify that the selected view and aggregation survive. Verify that neither Draw.io 3.2 nor Studio 4.0 can be created. From an aggregated 3.2 view, require an explicit Draw.io selection before continuing. Cover denied access, module disabled, Studio review conflicts and retries. Check embedded consumers without widening permissions. Exercise both Draw.io notations with only proposed cards and with mixed cards. Verify one callback, no duplicate on failure, no invented inventory IDs and opening an existing managed diagram without a create request.
4. Save, undo, redraw, recover unsaved pages, restore and reopen Draw.io drawings in Standard and ArchiMate 4.0. Verify that a pending Data Object keeps its local subtype after a switch, undo and reopen. Check that a missing required subtype still blocks Sync. Cover manual shapes, unresolved lines, skipped items and unchanged inventory records. Verify the 21st revision evicts the oldest. Restore an older multi-page revision with different card references. Confirm that the extracted references change, explicit links and inventory records stay intact, and no pending item is recreated. Check cancellation, failed restores, changed visibility, per-item review and recovery of the previous revision. Test saved profile preservation through MCP and transfer. Test legacy workspaces with absent columns, explicit clears, invalid values, an extension subtype and a custom Successor. Import an Application list containing SaaS and Microservice into a destination that also maps Legacy. Verify that preview and apply retain Legacy and its preferences for 3.2-only, 4.0-only and dual mappings. Repeat the import, then explicitly clear a present 4.0 override and verify the 3.2 preference survives. Verify native activity routing, label refresh, explicit relationship creation and cancellation with no side effects.
5. Follow [UI guidelines §§1.1–1.4](../../../frontend/UI_GUIDELINES.md) and [design catalog](../../../frontend/system-design.md). Reuse MUI 6, the existing version switch and dialogs. Provide keyboard access, visible focus, translated controls, readable direction text in RTL and both themes. Distinguish loading, unavailable, empty and failed states. No cross-screen token redesign.
6. In the plan, link these same mockups. Capture previous, proposed and successful implemented states plus validation errors on isolated fixtures at 1600 × 1000 and 390 × 844. Verify labels, line ends, clipping, focus and primary actions. Show actual screenshots to the owner together for acceptance or explicit waiver before simplification. Recheck changed states after corrections.

## Agent's calls

The approved design keeps native 3.2 Access canonical and shows the disabled explanation. It extends CRUD to 4, keeps Flow precedence, leaves 4 independent of Studio, uses one inventory accent with an explicit source and treats existing upstream drawings as 4. The owner confirmed these functional choices on 2026-12-15.

Review clarifications for the implementation team:

- Keep historical subtype keys during migration and retain live mapped subtypes during transfer. Neither operation creates a missing subtype from a mapping alone.
- Apply the Successor default at initial backfill or first automatic creation only. Keep the 3.2 MCP wire format and document the effective direction separately.
- Show logical endpoint labels separately from the Access arrows in the mockup. Cancel discards the export choice and preserves the view.

**Confirmed 3.2 correction.** Update the [native marker logic](../../../frontend/src/features/archimate/engine/connectionStyle.ts), its [unit tests](../../../frontend/src/features/archimate/engine/connectionStyle.test.ts) and the [Dependencies tests](../../../frontend/src/features/reports/ldvArchimateEdges.test.ts) in this sync. The current tests encode the opposite Read and Write markers. Verify [all four cases](#access-markers-in-archimate-32) against the rendered lines as well as the marker values, including an existing saved drawing and an incoming traversal. Verify that source and target IDs and the original XML remain unchanged.

## Feature map coverage

[Capability relationships](../../../.claude/rules/feature-map.md#2a-feature-to-feature) for the affected surfaces 2, 3, 4, 16, 18, 21, 22, 36 and 43. The grouped card-page entry follows the map. The platform inventory also requires preserving existing REST permissions, OpenAPI parity, localization, user guides and isolated demo data.

| Feature | Related feature | What changes, or why nothing |
| --- | --- | --- |
| 1 Cards & inventory | 4 Relations | Mapping choices do not create inventory edges during bulk writes. |
| 2 Card page | 13 BPM | Process Flow keeps its own BPMN notation. |
| 2 Card page | 12 PPM / Initiatives | Initiative financial and timeline panels stay independent. |
| 2 Card page | 23 ADR & SoAW | Existing decision links must open the correct editor. |
| 2 Card page | 24 Risk Register | The risk tab does not render this graph. |
| 2 Card page | 25 TurboLens & Compliance | No changes to finding or approval actions. |
| 2 Card page | 21 Reports | Embed the same display profiles and creation journeys as Dependencies, retaining the card context. |
| 2 Card page | 10 Costs | No changes to cost history or access. |
| 2 Card page | 11 Licensing | The licensing section keeps its independent visibility check. |
| 2 Card page | 26 EOL | Product tracking remains independent of notation. |
| 2 Card page | 8 Data quality & flags | A display preference cannot rescore a card. |
| 2 Card page | 27 Calculations | Calculated values stay read-only. |
| 2 Card page | 30 Live updates | A refresh must not silently change a selected profile or reuse a stale creation preview. |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Resources and history preserve diagram kind. Other tabs and stored relation attributes keep their existing behavior. |
| 2 Card page | 42 Extensions | Keep extension slots and embedded contexts intact. |
| 3 Metamodel admin | 16 ArchiMate | Separate 3.2 Enterprise Object preferences from the 4 element selector. Preserve existing alternatives. |
| 3 Metamodel admin | 8 Data quality & flags | Keep the existing rescore policy for real metamodel edits. Merely switching profile has no write effect. |
| 3 Metamodel admin | 21 Reports | Keep fields marked `hideInFilters` out of the default filters in Portfolio, Flexible Portfolio, Capability Map and Lifecycle. Keep them available through Add filter. |
| 3 Metamodel admin | 12 PPM / Initiatives | Mapping edits do not modify linked timeline fields. |
| 3 Metamodel admin | 32 Web portals | No change to the portal filter allowlist. |
| 3 Metamodel admin | 10 Costs | Changing a visual preference leaves all cost fields untouched. |
| 3 Metamodel admin | 15 Catalogues & principles | Principles and regulations have separate editors. |
| 3 Metamodel admin | 5 Stakeholders | No change to stakeholder role definitions. |
| 3 Metamodel admin | 6 Org chart & cones | Preserve cone restrictions in both visualizations. |
| 3 Metamodel admin | 42 Extensions | Preserve extension-owned types, stamps and fields on edits and initialization. |
| 4 Relations | 27 Calculations | Existing calculation triggers remain tied to inventory writes. |
| 4 Relations | 8 Data quality & flags | Sync-created relations use the existing rescore path. |
| 4 Relations | 10 Costs | Enforce cost permissions on writes and redact restricted attributes in previews, saved snapshots and activity. |
| 4 Relations | 17 Data Modeller | Keep Data Modeller ownership and attribute rules when linking. |
| 4 Relations | 1 Cards & inventory | Changing notation never changes lifecycle dates or scheduled writes. |
| 8 Data quality & flags | 3 Metamodel admin | Keep type weights unchanged. |
| 10 Costs | 2 Card page | Running Costs reloads its figures when the card side panel closes. |
| 10 Costs | 36 Workspace transfer | The cost importer continues to use bundle size limits. |
| 10 Costs | 4 Relations | Provider links and candidates remain keyed to inventory relations. |
| 12 PPM / Initiatives | 4 Relations | A reversed marker never swaps the endpoints of a PPM reference. |
| 12 PPM / Initiatives | 2 Card page | Reuse the card dependency view where present in initiatives. |
| 12 PPM / Initiatives | 21 Reports | No new PPM filters or changes to report layouts. |
| 13 BPM | 4 Relations | Process links keep inventory direction. |
| 13 BPM | 3 Metamodel admin | Mappings do not rename BPM relation keys. |
| 13 BPM | 21 Reports | The process map keeps its own renderer. |
| 14 Value chain | 21 Reports | No changes to the shared report shell or value-chain export. |
| 16 ArchiMate | 18 Diagrams | Keep native kind, viewpoint and 3.2 language fixed. Draw.io profile and revision number are separate. |
| 16 ArchiMate | 3 Metamodel admin | Use the chosen profile for colour preview, with one shared type accent. |
| 17 Data Modeller | 4 Relations | CRUD mode reads existing relation attributes without changing their schema. |
| 17 Data Modeller | 16 ArchiMate | Preserve shared shortcuts and downloads. |
| 18 Diagrams | 16 ArchiMate | Dispatch by diagram kind first. Never send a native model through Draw.io restore. |
| 18 Diagrams | 32 Web portals | Public viewers see only the permitted current drawing. Never expose the revision browser. |
| 21 Reports | 11 Licensing | No changes to the licensing router. |
| 21 Reports | 26 EOL | No changes to EOL reporting. |
| 21 Reports | 14 Value chain | No changes to value-chain endpoints. |
| 21 Reports | 22 Dashboards | KPI snapshots are independent of diagram history. |
| 21 Reports | 32 Web portals | Reuse existing report and portal filters. Never add write controls to public views. |
| 21 Reports | 23 ADR & SoAW | Keep EA Delivery links and dialog permissions. |
| 21 Reports | 18 Diagrams | Export detailed or aggregated Draw.io drawings with the chosen profile and existing layout. |
| 21 Reports | 16 ArchiMate | Create Studio 3.2 from the detailed inventory records after review and authorization. |
| 21 Reports | 8 Data quality & flags | Changing notation does not affect quality bands. |
| 22 Dashboards | 8 Data quality & flags | Activity routing does not change quality widgets. |
| 22 Dashboards | 10 Costs | Do not alter fiscal measures or visibility. |
| 22 Dashboards | 1 Cards & inventory | Keep saved queries and dashboard layout intact. |
| 23 ADR & SoAW | 18 Diagrams | Open linked diagrams by kind and with current permissions. |
| 25 TurboLens & Compliance | 4 Relations | Architect commits keep the existing relation keys. |
| 25 TurboLens & Compliance | 3 Metamodel admin | Compliance settings are outside this mapping. |
| 25 TurboLens & Compliance | 21 Reports | Keep existing graph host behavior and permissions. Do not enable Studio creation there. |
| 27 Calculations | 4 Relations | Mapping changes never change effective dates. |
| 30 Live updates | 43 MCP server | Session revalidation remains mandatory on MCP updates. |
| 36 Workspace transfer | 16 ArchiMate | Preserve local 3.2 mappings and defaults, retain mapped subtypes under 1.4.11, validate the native version and preserve destination revision checks. |
| 36 Workspace transfer | 18 Diagrams | Round-trip the current Draw.io drawing with its notation and version. Keep revision history local. |
| 40 Custom locales | 3 Metamodel admin | Translate the controls. Preserve customized type and relation labels. |
| 42 Extensions | 36 Workspace transfer | Use the same import boundaries for content packs. |
| 42 Extensions | 18 Diagrams | Preserve embedded Draw.io metadata and the diagram gateway permissions. |
| 42 Extensions | 16 ArchiMate | Keep stored-version validation for native artifacts. |
| 42 Extensions | 43 MCP server | An extension operation cannot bypass diagram authorization. |

## Future epics and follow-up decisions

This register tracks work deferred during the upstream sync. Update it whenever a topic leaves scope. Keep the [capability matrix and modelling references](2026-12-15-upstream-sync-design-assets/archimate-to-be.md) aligned. The order below does not set delivery dates or priority.

| Epic | Outcome and completion criteria |
| --- | --- |
| AM-01 · Draw.io ArchiMate 3.2 | Add the 3.2 palette, shapes, relationship markers and export from Dependencies. Verify Access, CRUD, explicit notation changes, reopening, recovery, history and transfer. Keep the existing 3.2 Dependencies view and Studio available in this sync. |
| AM-02 · Studio history | Keep 20 native revisions with author and date. Reuse the [approved restore flow](#147-drawio-version-history-and-restore-approved), including read-only preview, confirmation, restore as a new revision, current inventory comparison and per-item decisions. Preserve native permissions, language, viewpoint and Exchange XML. Keep explicit links and inventory unchanged. Use Studio Sync only on request. |
| AM-03 · Native 4.0 catalogue and viewpoints | Verify the metamodel against the specification and owner-supplied schemas. Build native Enterprise Objects, constraints, viewpoint content, built-in mappings and explicit remapping. Preserve existing 3.2 choices. |
| AM-04 · Native 4.0 editor and exchange | Implement native rendering, validation, creation from Dependencies, editing, import, export, examples, inventory Sync and native MCP operations. Round-trip a 4.0 model without rewriting any 3.2 model. Follow the [version roadmap](2026-12-14-archimate-versions-design.md). |
| AM-05 · System of Record | Record which application is authoritative for each data object independently of usage, CRUD and generic type mappings. |
| AM-06 · Relationship multiplicity | Capture and validate cardinality at both ends and preserve it during editing and exchange. |
| AM-07 · Native 4.0 relationship matrix | Validate allowed endpoint pairs and direction. Explain direct versus derived relationships when proposing choices. |
| AM-08 · Derivation engine | Explain the paths behind inferred relationships and keep them separate from recorded inventory links. |
| AM-09 · Review upstream 4.0 shapes and semantics | Compare all adopted shapes, mappings, relationship meanings and directions against the applicable specification and reference examples. Document discrepancies and test cases before native Studio 4.0 uses these decisions. See the [review checklist](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#review-of-upstream-40-shapes-and-semantics-am-09). |
| AM-10 · Relationship mapping by card subtype | Allow the same inventory relation type to map differently by source subtype, target subtype or both. Verify that unrelated subtypes retain their type default. See the [mapping checklist](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#future-relationship-mapping). |
| AM-11 · Mapping for a single inventory relation | Allow a mapping on one inventory relation ID. Verify that other records of the same type, including parallel links between the same cards, keep their mappings. See the [mapping checklist](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#future-relationship-mapping). |

### Checks and decisions after the sync

- **3.2 review and 4.0 comparison.** Use the [reference index](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#modelling-references) to check existing 3.2 behaviour, document differences and convert confirmed gaps into test cases for the relevant epic.
- **Migration cleanup.** Retire obsolete mapping columns in a later release only after compatibility and recovery checks pass.
- **API convergence.** After native 4.0 is implemented and tested, decide whether to unify the API and MCP contracts. The current decision keeps them separate.
- **Extension follow-up outside ArchiMate.** Test What-if against the integrated SDK before deciding whether to move it into the fork as a native feature. This remains a separate decision.

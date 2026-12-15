# ArchiMate and Draw.io in the upstream sync

**Status** · Functional scope approved by the owner on 2026-12-15, including the 3.2 Access exception. The owner also approved the shared versioned model below. Key design, migration steps and implementation approval remain open. The integration baseline is [AREA c4c58a39a](https://github.com/TommasoChi/turbo-ea/tree/c4c58a39a) and [upstream 44ad51e20](https://github.com/vincentmakes/turbo-ea/tree/44ad51e20). This document covers the ArchiMate part of the sync. Technical conflict resolution and the implementation plan follow separately.

## Owner decisions and approaches

The owner selected **B**, a single ArchiMate section with a **3.2 / 4.0** selector in each relevant metamodel form, consistent with the earlier [version mockups](2026-12-14-archimate-versions-design-assets/index.html). Two side-by-side panels would duplicate controls. A single shared mapping would silently impose the wrong shape or relationship on one version. For example, the fork maps Application to Interface as Association, while upstream defaults to Flow.

Use AREA for **3.2** and upstream for **4.0**, with independent values and no automatic translation between them. Keep AREA's richer Access modes including CRUD in both profiles. Preserve existing native Sync. Adopt Draw.io history now and record native history for a separate PR.

**Mockups requested** · The owner confirmed the existing selector design. [Interactive relation, type, dependency and history examples](2026-12-15-upstream-sync-design-assets/archimate-mapping.html) illustrate this proposal with fictitious data. [Capability matrix and deferred features](2026-12-15-upstream-sync-design-assets/archimate-to-be.md). The new mockup supersedes the older unavailable 4.0 state only where this spec enables Draw.io mapping. The old native Studio restrictions remain.

## Architecture decision approved on 2026-12-15

**One versioned AREA model, independent mappings per version.** Reuse the existing Enterprise Object catalogue, card and subtype associations and mapping services. The same card type or relation type can have different mappings in 3.2 and 4.0 without duplicating inventory objects. A future release adds versioned records without a new set of columns or a parallel mapping service.

- Keep every existing 3.2 association, default, explicitly cleared preference, viewpoint and diagram intact. Scope uniqueness and preferred shapes by version, including the all-subtypes case.
- Load the upstream 4.0 elements and default mappings into this model for Draw.io and Dependencies. The model accommodates multiple associations per version. The 4.0 picker initially exposes one effective choice per scope. The native Studio 4.0 editor remains unavailable.
- Use one versioned relation mapping per inventory relation type and version, holding relationship, Access mode (including CRUD) and reversal. Preserve canonical 3.2 Access endpoints. Expose upstream field names through compatibility interfaces where needed, with one authoritative store.
- Adapt upstream migration 186 to the fork's migration chain (head 225 at analysis time). Preserve 3.2 data first, seed 4.0 independently and verify existing installations and clean installs before retiring legacy fields. Do not copy 3.2 preferences into 4.0 or silently convert drawings.

**Still open for technical review.** Decide the primary and foreign keys, migration sequence, compatibility period and rollback checks before implementation. This decision advances the shared catalogue structure from the earlier version roadmap. Native 4.0 viewpoints, validation and editing remain separate work.

## 1. Configure the metamodel once per profile

An administrator with `admin.metamodel` opens a new or existing card type, subtype or relation type. In the ArchiMate section, the selector changes only that section. The ordinary form fields remain in place. These choices belong to the type and subtype, never to an individual inventory card.

- Start at 3.2 when available. Keep both drafts while switching. One Save validates and applies all changed mappings with the parent form, or none. Cancel discards both drafts. On errors, focus the first invalid profile and field, keep both drafts and explain the issue. If data changed elsewhere, refuse a silent overwrite and offer reload. Read-only viewers cannot change either profile.
- Never overwrite 3.2 settings during upgrade. Preserve explicit blanks, alternative mappings and user preferences. Initialize missing 4 values for eligible built-ins following [upstream defaults](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/alembic/versions/186_archimate_mapping.py). Preserve custom values. The one additional default applies to an unmapped self-relation whose key ends in `Successor`, even on a custom type. Assign Triggering with inversion on. Never overwrite an existing mapping. Exclude extension-owned entries, including subtypes carrying an extension stamp, before applying defaults or this exception. For example, Data Object may use Business Object in 3.2 and Data Object in 4.
- **3.2 shapes** use the current Enterprise Object links. Card Types and Card Mapping edit the same preference. Use the exact subtype scope first, then the type only when the scope is absent. Choose a sole eligible shape automatically. Several require an administrator preference. An ambiguous or ineligible scope remains visible with its reason and cannot silently fall back. Clearing the preference preserves associations.
- **4.0 shapes** follow the upstream picker, with a single element per type and optional override per subtype. Clearing the override restores type inheritance. An unmapped card retains its standard appearance. The picker reads the shared catalogue’s 4.0 entries. No native 4.0 viewpoint or drawing is created.
- **Colour** reuses [the existing palette](2026-12-11-archimate-colors-shape-preview-design.md) with preview, optional shades, explicit Apply and Restore defaults. Choose 3.2 or 4 as the source for that preview. Use the type-wide mapping, skip unresolved types and preserve concurrent colour edits. A card type still has one shared accent. Switching the selector never recolours the inventory. Diagram fills follow the selected library.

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

- **3.2 Access** preserves the fork's canonical active-to-passive endpoints in Studio, Dependencies and Draw.io 3.2. The current editor shows a switch whose value the [native resolver](../../../frontend/src/features/archimate/mapping/resolveMapping.ts) ignores. Show it disabled and off with an explanation for Access only. Retain any dormant legacy flag during migration without activating it. Editing unrelated fields must not change its behavior. Application reading a Data Object remains the reader. A read indicator pointing back to the reader does not swap the relationship.
- **4.0 Access** preserves upstream inversion. Reverse changes the modeled source and target before drawing the chosen access mode. CRUD still yields the same mode. Read points from the passive end to the active end, Write the opposite and ReadWrite both ways. Generic Access keeps the version's default drawing. Show the effective endpoints and mode in words even where marker styles look similar.
- For other directed relationships the two switches work independently. An inverse Serving mapping on Organization uses Application draws Application serving Organization. Sync still records the original inventory orientation. For undirected Association swap the endpoint labels in the preview when reversed and keep the line arrowless. The distinct upstream 4 Association (Directed) displays the arrow toward the effective target.

## 3. View dependencies and create a drawing

Use the same controls on the Dependencies report and the card's Dependencies section. Keep one personal display preference across both hosts. Choices are Standard, ArchiMate 3.2 and ArchiMate 4.0. Preserve existing AREA ArchiMate selections as 3.2. Default to Standard for a new user. A stored report does not override the reader's preference. Ignore any unscoped browser notation left by upstream so it cannot change another account's preference. If mapping discovery fails, preserve the preference and filters, show a Retry action and disable creation for that profile until the mapping is available. Preserve date, filters, viewport, layout, dragged positions and bends when switching.

- Standard keeps one edge per pair and relation type. Detailed ArchiMate views retain each stored relation ID, including parallel and opposing edges. Apply visibility, lifecycle and date filters to each record. Do not silently drop unsupported mappings, hide permitted cards or expose excluded records. Use a standard fallback with an accessible reason. Keep 3.2 relationship validation and the upstream 4 markers, flow direction, tooltips, lifecycle styling and outline alignment.
- Keep group boxes, counts and hierarchy decorations as visual constructs. Draw.io can export an aggregate after its existing warning. Never invent individual relationships from a group connector. Native creation requires detail and explains the restriction.
- Display and destination are independent. Retain the separate Draw.io and Studio creation actions in the toolbar. The mockup groups destinations for comparison. In Draw.io choose the notation. In Studio choose the supported native version before the viewpoint. Preserve the existing open action for a managed diagram. Draw.io initially matches the visible eligible notation when launched from Dependencies. Standalone Draw.io creation starts in Standard. Changing notation in a pending form preserves the proposed name. Offer the same choices on the card and in the report. If exporting detailed ArchiMate from Standard, use the filtered relation records, including rows collapsed on screen. If exporting Standard, use its representative edges.
- **Draw.io** offers Standard, ArchiMate 3.2 and ArchiMate 4.0. Add 3.2 using the existing AREA decisions and the pinned Draw.io 3.2 library. Reuse upstream 4 shapes and generated markers. If no compatible stencil exists, retain a visible standard shape and explain it. Never silently substitute the other version.
- **Studio** creates native 3.2 only, even when viewing 4. Re-resolve the graph under 3.2 before review. Include off-screen cards, preserve per-record identity, require an authorized viewpoint and review shapes, ambiguous choices and exclusions. Recheck access and graph freshness before saving. A stale preview must be refreshed. Repeating an unchanged submission must not duplicate a diagram. Keep the 4.0 disabled explanation and the [existing Studio creation journey](2026-12-09-archimate-dependency-view-design-assets/mockups.html).
- Preserve independent permissions. Draw.io creation, editing and history require the existing diagram management rights. Native operations require the enabled module and the applicable layer and viewpoint permissions. Hiding Studio must not grant access to native data. Without the module, keep Standard and upstream 4 available under ordinary diagram and inventory rights. Suppress 3.2 choices that require native mapping data. Preserve existing saved Draw.io rendering. Apply authorization on the server as well as in the UI.

## 4. Reopen, synchronize and restore

A diagram's editor kind, drawing notation and saved revision number are distinct. Opening a diagram, including through Recent activity, resources, links or an embedded viewer, routes to the correct editor or authorized viewer. Conceal inaccessible activity. Deleted items have no open link.

**Draw.io.** Treat absent notation as Standard. Existing upstream ArchiMate drawings with no explicit profile mean 4. Store the profile on new 3.2 and 4 drawings and preserve it across pages, duplication, recovery and MCP canvas changes. Standard to ArchiMate and back is an explicit, confirmed, undoable operation. Change between versions through Standard. Never convert native XML in this action. Retain each line's drawn relationship, direction and Access rendering until an explicit update. Newly drawn lines use the current mapping. Keep pending ArchiMate items half opaque. Preserve labels, thumbnails, user styles outside the notation and unrelated settings. Keep the editor open on save failure.

**Studio Sync already exists.** Preserve [PR #162](https://github.com/TommasoChi/turbo-ea/pull/162) and its [review and confirmation mockups](2026-12-11-archimate-native-sync-design-assets/mockup.html). An architect can review inventory name or mapping changes and link or create eligible inventory relations. Apply only selected, confirmed and authorized operations. An ordinary save creates no inventory relation. Accepting a label refresh never renames a card. Resolve stale or repeated submissions using the existing checks. Never invoke Studio Sync as a side effect of Draw.io save, redraw, restore or migration.

**Draw.io history in this sync.** Retain the latest 20 saved revisions per drawing for all three notations. A successful XML change or restore records all pages, profile, labels and view settings together. Before replacing non-empty XML whose outgoing drawing is absent from the latest revision, first retain the actual outgoing state with its previous timestamp and unknown author. Both the baseline and restore count toward 20. A view-only update by itself adds no revision. Show revision, author, date and page count. A manager can preview and confirm restoration. Warn if restoration would discard unsaved changes. Cancel keeps the unsaved drawing intact. A restore creates a new revision and keeps current inventory links unchanged. A failed operation adds no revision. Preserve multipage recovery. Exclude native Studio models, public viewers and unauthorized users from these endpoints. Keep revision history local during transfer. Preserve current drawing metadata on round trip, local native defaults and the destination's access settings. Never fabricate prior versions from event history.

**Workspace transfer.** Keep AREA 3.2 Enterprise Object links, preferred shapes and viewpoint configuration local to the destination. Preserve the existing handling of native relations. When transferring metamodel types, include the 4.0 type element, subtype override, relationship, inverse setting and Access mode, including CRUD. Preview and apply must agree.

- A missing 4.0 column in an older bundle preserves the destination field. In a legacy type sheet without the element column, match existing subtype elements by subtype key even if the subtype list is replaced. In a current sheet an explicitly cleared subtype override restores type inheritance.
- A present, explicitly empty type or relationship clears that mapping. Clearing the relationship also clears inversion and Access mode. A blank inverse cell preserves its value, while explicit false turns it off. A blank Access mode on Access selects generic Access. Removing Access as a relationship clears the mode even if an old sheet omits that column. New records have no implicit inverse or CRUD setting.
- Report unknown values in the import preview. Skip the invalid mapping as a unit and keep the destination value during apply. Recheck destination permissions and stale previews. The merge must not reset existing local 3.2 selections.

**Deferred.** A separate Studio history PR covers 20 native versions, preview and restore as a new revision, preserving language, viewpoint and Exchange XML, rechecking current access and reconciling inventory links through Sync. The [native version roadmap](2026-12-14-archimate-versions-design.md) still owns native 4.0 viewpoint content, validation, rendering, creation, imports, exports and Sync. The versioned catalogue and mapping structures are in scope for this sync. No automatic 3.2-to-4 migration.

## Acceptance and evidence

1. Save different type, subtype, relationship and reversal choices under both versions. Switch repeatedly before Save, cancel, reopen and test stale submissions, cleared values and permission denial. Verify that migration preserves existing 3.2 preferences and badges. Show the colour preview, skipped entries and a concurrent edit.
2. Check all 16 CRUD flag combinations per profile, fixed modes, missing attributes, stale 3.2 inverse flags, ordinary reversed and incoming lines, both flow directions and bidirectional Flow. Compare card, report, export and reopen. Validate native 3.2 only against its own matrix.
3. Exercise both hosts in detailed and aggregated mode with duplicate, opposite, invalid and unmapped relations. Compare visible data and actual saved links. Cover all four creation destinations, denied access, module disabled, Studio review conflicts and retries. Check embedded consumers without widening permissions.
4. Save, undo, redraw, recover unsaved pages, restore and reopen across profiles. Verify the 21st revision evicts the oldest. Test saved profile preservation through MCP and transfer. Test legacy workspaces with absent columns, explicit clears, invalid values, an extension subtype and a custom Successor. Verify native activity routing, label refresh, explicit relationship creation and cancellation with no side effects.
5. Follow [UI guidelines §§1.1–1.4](../../../frontend/UI_GUIDELINES.md) and [design catalog](../../../frontend/system-design.md). Reuse MUI 6, the existing version switch and dialogs. Provide keyboard access, visible focus, translated controls, readable direction text in RTL and both themes. Distinguish loading, unavailable, empty and failed states. No cross-screen token redesign.
6. In the plan, link these same mockups. Capture previous, proposed and successful implemented states plus validation errors on isolated fixtures at 1600 × 1000 and 390 × 844. Verify labels, line ends, clipping, focus and primary actions. Show actual screenshots to the owner together for acceptance or explicit waiver before simplification. Recheck changed states after corrections.

## Agent's calls

The approved design keeps native 3.2 Access canonical and shows the disabled explanation. It extends CRUD to 4, keeps Flow precedence, leaves 4 independent of Studio, uses one inventory accent with an explicit source and treats existing upstream drawings as 4. The owner confirmed these functional choices on 2026-12-15. The technical analysis will identify conflicts and test boundaries before the plan. No production code, protected rule, or data change belongs to this document.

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
| 3 Metamodel admin | 21 Reports | Report filters stay intact when changing notation. |
| 3 Metamodel admin | 12 PPM / Initiatives | Mapping edits do not modify linked timeline fields. |
| 3 Metamodel admin | 32 Web portals | No change to the portal filter allowlist. |
| 3 Metamodel admin | 10 Costs | Changing a visual preference leaves all cost fields untouched. |
| 3 Metamodel admin | 15 Catalogues & principles | Principles and regulations have separate editors. |
| 3 Metamodel admin | 5 Stakeholders | No change to stakeholder role definitions. |
| 3 Metamodel admin | 6 Org chart & cones | Preserve cone restrictions in both visualizations. |
| 3 Metamodel admin | 42 Extensions | Preserve extension-owned types, stamps and fields on edits and initialization. |
| 4 Relations | 27 Calculations | Existing calculation triggers remain tied to inventory writes. |
| 4 Relations | 8 Data quality & flags | Sync-created relations use the existing rescore path. |
| 4 Relations | 10 Costs | Redact restricted attributes in previews, saved snapshots and activity. |
| 4 Relations | 17 Data Modeller | Keep Data Modeller ownership and attribute rules when linking. |
| 4 Relations | 1 Cards & inventory | Changing notation never changes lifecycle dates or scheduled writes. |
| 8 Data quality & flags | 3 Metamodel admin | Keep type weights unchanged. |
| 10 Costs | 2 Card page | Opening the card from a report preserves its Dependencies context. |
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
| 36 Workspace transfer | 16 ArchiMate | Keep local native mapping defaults, validate the native version and preserve destination revision checks. |
| 36 Workspace transfer | 18 Diagrams | Round-trip the current Draw.io drawing and its profile. Keep revision history local. |
| 40 Custom locales | 3 Metamodel admin | Translate the controls. Preserve customized type and relation labels. |
| 42 Extensions | 36 Workspace transfer | Use the same import boundaries for content packs. |
| 42 Extensions | 18 Diagrams | Preserve embedded Draw.io metadata and the diagram gateway permissions. |
| 42 Extensions | 16 ArchiMate | Keep stored-version validation for native artifacts. |
| 42 Extensions | 43 MCP server | An extension operation cannot bypass diagram authorization. |

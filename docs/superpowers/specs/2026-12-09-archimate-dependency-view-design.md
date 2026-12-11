# ArchiMate notation in the dependency view and native diagram creation

**Shipped:** [#138](https://github.com/TommasoChi/turbo-ea/pull/138) (mapping defaults and notation) and [#149](https://github.com/TommasoChi/turbo-ea/pull/149) (reviewed native creation).

**Status:** The user accepted the design and mockups on 2026-12-09. The implementation clarifications below follow the fork's existing dependency report, native editor and permission rules.
**Baseline:** The design was drafted on fork main `bf3488028`. Step 0 uses the updated fork main `a1807772a` for the upstream comparison. Intended readers are report users, architects and metamodel administrators.

## User outcome

An architect filters the Dependencies report to an application and its dependencies, moves two cards apart and switches **View options → Notation → ArchiMate**. The cards stay where they were. A hardware IT Component uses the Device shape its subtype maps to; a software IT Component can use SystemSoftware. The architect chooses **Create native ArchiMate diagram**, reviews the viewpoint and any exceptions, and opens an editable diagram with those cards and relationships in the same relative positions.

Deliver in two usable increments: (1) mapping defaults and read-only visualization; (2) creation from that view. Both use the fork's ArchiMate 3 vocabulary and native Open Group Exchange XML 3.1 editor. DrawIO remains available through its existing command. Native creation has no DrawIO stage, stencil dependency or conversion step.

## Step 0 — Reuse upstream before implementing

The implementation plan starts by comparing the fork with the upstream code already in this checkout's Git object database. The reference for this design is [upstream 2.239.1 at `cb17624b7`](https://github.com/vincentmakes/turbo-ea/tree/cb17624b766c4057a41e1d6e62842f3a5c8d2678), compared with fork main at `a1807772a`. The relevant changes are [the notation and diagram mapping](https://github.com/vincentmakes/turbo-ea/pull/1499), [its regression tests](https://github.com/vincentmakes/turbo-ea/pull/1501) and [the notation selector in the dependency view](https://github.com/vincentmakes/turbo-ea/pull/1503).

| Area | How to implement it in the fork |
|---|---|
| Notation selector | Start with upstream's `frontend/src/features/reports/LdvNotationSelect.tsx` and its colocated test at the same paths. Preserve the component, its `value` and `onChange` props, the `DiagramNotation` values `standard` and `archimate`, and the translation keys. The parent owns module availability. |
| Report and card integration | Port the relevant changes to the existing `LayeredDependencyView.tsx`, `ldvViewModel.ts` and `ldvDisplaySettings.ts`. Preserve the upstream `notation` setting and selector wiring, the fork's existing layout and display features, and the per-user storage defined below. Bring across the applicable upstream regression cases alongside the existing fork tests. |
| Shapes and relationships | Compare upstream's `ArchimateNodeShape`, `LdvArchimateMarkers` and `decorateArchimateEdges` with the native renderer. Reuse component names, paths and applicable display logic wherever they perform the same job. Supply the fork's native shapes, markers, mapping resolution and relationship validation. The DrawIO stencil catalogue and its generated geometry belong to the DrawIO implementation. |
| Metamodel and migrations | Card and subtype shapes come from the fork's Enterprise Object mappings and the scoped default described below. Relations use the fork's `archimate_type`, `archimate_reversed` and `archimate_access`. Upstream migration 186 introduces a single element choice and separate relationship fields for its DrawIO notation. Leave reconciliation of those fields to the upstream sync. For this feature, extend the fork's own schema for the default and native submission records. |
| Diagram creation | In the fork, `collectDiagramInputs` in `ldvDiagramExport.ts` already reads live positions after dragging. Share its coordinate and routing helpers (`absolutePosition`, `exportRoute`) where appropriate. Its DrawIO relation output carries endpoints and type and omits the inventory relation ID. Take that ID from the scoped source record through the native review and save. Preserve existing DrawIO export and its tests. |

Work in the primary checkout. The upstream commit in Git is the reference copy. For the baseline above, use `git show cb17624b7:<path>` to read a file and `git diff aa91cb150 cb17624b7 -- <path>` and `git diff aa91cb150 a1807772a -- <path>` to compare each side with their common ancestor. When preparing the implementation plan, fetch upstream and check for relevant changes since the pinned commit. If either baseline advances, record the two selected SHAs and obtain their common ancestor with `git merge-base <fork-sha> <upstream-sha>` before repeating the comparison.

Step 0 is complete when the plan records, for each affected file, its upstream path and commit, the fork destination, which tests travel with it, and any adaptation required by the native behavior. Take compatible new files and their tests at the original paths. For files already changed on the fork, port the relevant changes into the existing files. For example, retain upstream's selector interaction tests and verify that changing notation after dragging a card keeps its position and attaches the lines to its new outline. Use the same translation keys, with wording that also describes ambiguous mappings correctly. Begin product edits in the following implementation step.

## Visual walkthrough

The [implementation plan](../plans/2026-12-09-archimate-dependency-view.md#mockups-shared-with-the-spec) uses the four mockups below as visual references for Tasks 1, 3, 4 and 5.

[Open the interactive mockups](2026-12-09-archimate-dependency-view-design-assets/mockups.html). They use the same three example cards throughout. The prototype starts with ArchiMate already selected so the proposed notation is immediately visible. Select **Standard** to compare the same graph. The screens illustrate layout and actions. Use the existing native renderer for element outlines and relationship markers. The card-exclusion behavior is specified in step 4 below.

**1. View dependencies.** Order host uses the Hardware subtype’s Device default. Order runtime has two eligible shapes and stays visible as an ordinary card. Its unmapped *monitors* relation also remains visible.

![Dependency report showing an Application Component, a Device and a software card awaiting a shape](2026-12-09-archimate-dependency-view-design-assets/dependency-view.png)

**2. Set the default in Architecture Studio.** In Card Mapping, the administrator can switch the Hardware default from Device to Node. Both mappings remain available. Try saving Node, then return to Dependency view to see Order host change shape.

![Card Mapping with Device selected as the default for IT Component and exact subtype Hardware](2026-12-09-archimate-dependency-view-design-assets/card-mapping.png)

**3. Review the diagram before creating it.** Two cards and one relation are already included. Choose System Software for Order runtime and acknowledge the exclusion of *monitors* to enable creation. This choice applies to the diagram only.

![Create dialog with the diagram name, viewpoint, included counts, shape choice and excluded relation](2026-12-09-archimate-dependency-view-design-assets/create-diagram.png)

**4. Open the native diagram.** The example now contains three linked cards at the same positions and one Serving relationship. Order runtime remains in the diagram even though its relation was excluded.

![Native diagram showing the linked cards and the reviewed Serving relationship](2026-12-09-archimate-dependency-view-design-assets/native-diagram.png)

## Approaches

The chosen approach resolves a card through its exact subtype, then its type, with an explicit administrator default to break ties. This gives readers a consistent view across reports. Asking the author to choose every ambiguous shape on every export still leaves ambiguity when simply viewing the report. Choosing by list order would let a rename, translation or reorder change a card's meaning. Neither is used. A choice made while creating one diagram applies only to that diagram.

## Which shape a card gets

Architecture Studio → Card Mapping owns the default. The scope of a default is **(card type, exact subtype)** or **(card type, all subtypes)**. A type-wide default and a Hardware-specific default can coexist. Each points to an existing Enterprise Object mapping in that scope. Only an administrator with `admin.metamodel` can set, replace or clear it. From a mapping row, the administrator can see the other candidates for the same scope and which one is preferred. Changing the default never removes an alternative mapping.

| Condition | Shape in the dependency view |
|---|---|
| At least one exact-subtype mapping exists | Consider only the mappings for this subtype. |
| No exact-subtype mapping, or the card has no subtype | Consider only this card type's all-subtypes mappings. A sibling subtype is never a candidate. |
| One eligible Enterprise Object at the chosen level | Use its native ArchiMate shape immediately. |
| Several eligible at that level | Use that level's eligible default. Without one, keep the ordinary card appearance and show **Choose ArchiMate shape** as an accessible status. |
| No mapping, or none eligible at the chosen level | Keep the ordinary card visible and identify the reason in its accessible details. |

An eligible shape is a visible object that the native Exchange editor can represent as a typed, card-linked element. A custom object that currently round-trips as a plain Note cannot preserve this contract. Hidden or unsupported choices are never silently substituted with a broader mapping. An exact-scope conflict stays a conflict even when the type has a default. Evaluate by stable keys; labels, row order and layer colours have no effect.

These precedence rules select a single shape for the LDV and its native creation flow. Manual card linking, viewpoint starters, and the MCP mapping catalogue continue to offer their existing set of legal choices (including both exact-subtype and type-wide mappings). Do not reinterpret old diagrams or migrate their element types. Use one resolution contract for preview and server-side creation, with shared parity cases for both implementations.

Persist the preference as metamodel data. Enforce at most one preference per scope in the database, including the all-subtypes scope, and change it atomically. Concurrent edits must leave one valid result; on a stale edit show the latest choice before retry. Clearing or deleting the preferred mapping leaves no preference; hiding its object makes it ineligible. Re-evaluate the ordinary zero/one/many rule. Existing installations start with no inferred tie-breaker. Workspace bundles currently omit the Enterprise Object registry, mappings and viewpoint catalogue. For this release the preference follows its owning mapping and stays on its instance. Importing any existing bundle leaves the destination's preferences intact. Full catalogue transfer would require a separately designed import order and reference remapping; record this exclusion in the workspace-transfer checklist and its coverage guard when implementing the migration.

The public mapping data used by the viewer must distinguish an absent exact scope from an exact scope containing only hidden objects. The normal visible-object catalogue omits hidden rows. A scope-exists indicator can preserve precedence without disclosing hidden object names or keys.

## Viewing dependencies

Expose the selector on the full Dependencies report and the card detail's dependency section when the ArchiMate module is enabled. The ordinary notation is the initial value. Existing profiles start in ordinary notation until the viewer selects otherwise. Other hosts of the shared renderer, including TurboLens scenarios, retain their current behavior unless explicitly enabled in future. Display access follows the host's existing permission to read these dependencies. Merely switching notation never creates a diagram. Store this notation preference under the signed-in user's key; the existing shared LDV settings key also serves other users of the same browser.

Use the visible graph already loaded by the host. Include the card subtype and relation data needed for mapping in the existing scoped batch payload where missing. Reuse shared metamodel data, load it in bulk, and recompute locally on notation changes. No per-card requests or full-inventory scan. On a mapping load failure, keep the graph usable in ordinary notation and offer retry. Preserve filters, layout, zoom, selected card, card labels, drag positions and grouping. Use the native element and relationship rendering vocabulary for shapes, markers and direction. Keep the lifecycle indicators and existing labels accessible.

Each real inventory relation resolves independently using its own relation type, including inverse direction and the existing Access/CRUD semantics. Validate the oriented pair against the native relationship matrix. Preserve distinct relationships between the same two cards. Unmapped or disallowed relations stay visible as ordinary labelled lines with a reason; never manufacture an Association. In grouped views the group box, count connector, and hierarchy decoration keep their report meaning. A visual container does not imply Composition.

The two hosts share `GET /reports/dependencies`. It already supplies the exact card subtype and public relation attributes, but its ordinary edge represents one chosen row per unordered pair and relation type. In the same bulk response, make the individual scoped source records available to the ArchiMate view and creation review, including each relation ID, stored endpoints, type, lifecycle and the four public CRUD flags where applicable. Keep the existing representative edge for ordinary report consumers. Use individual records to apply the host's date and visibility filters before counting or drawing ArchiMate relationships. If two opposite relations of the same type survive the filters, both appear in the detailed review, even when the ordinary view showed one line. This feature adds no inventory-wide fetch when the notation changes.

Orient each source record to its inventory relation type first, then apply the ArchiMate mapping's reversal once. For Access, keep the canonical active-to-passive endpoints. Map the row's `crudCreate`, `crudRead`, `crudUpdate` and `crudDelete` flags to the existing resolver when the access mode is CRUD. Read and write together yield ReadWrite. With no flags the mode is Access. Rendering the read arrow does not reverse the stored relationship.

## Creating the native diagram

1. Offer **Create native ArchiMate diagram** from either supported surface, in either notation, when the module is enabled and the caller can both create and open a native diagram for at least one visible viewpoint. Use the existing native permission and viewpoint rules independently of `diagrams.manage`. A reader can inspect the graph without being offered a write they cannot perform.
2. Snapshot the current visible graph at the time the action opens. Include off-screen cards inside the filtered graph, exclude filtered/collapsed-away content, and preserve the live positions after dragging. Native creation works on individual inventory cards and real relations. If grouping or edge aggregation conceals individual items, explain how to switch to the detailed view before creating. In the detailed view, omit lanes as decorative backgrounds and pure hierarchy connectors as decorations; preserve absolute node coordinates and usable edge bends. Pan/zoom does not alter model coordinates. Preserve separate semantic relations for distinct source records.
3. Ask for the diagram name and an available viewpoint. Start from the blank native model. Show the resolved shapes and a summary of **included cards, included relations and exceptions** before confirmation. Use exactly the viewer's mapping result for eligible defaults. If a chosen shape falls outside the viewpoint, show that conflict and the allowed alternatives at the same winning mapping level. An author explicitly selects an alternative, changes viewpoint or excludes the card. With an unmapped/unsupported card, offer exclusion or return to mapping configuration if authorized. Never require an administrator to configure a mapping just to open the report. Apply the native palette rule to eligible mapped objects: visible cross-cutting types such as Location can be used across viewpoints. Use the selected viewpoint’s allowed objects for the other layers.
4. An ambiguous card lets its author choose a viewpoint-compatible candidate or explicitly exclude it. Changing a shape or viewpoint rechecks every affected relation, direction and Access mode. Where no valid mapped relation exists, show the reason and require acknowledgement of its exclusion. Excluding a card lists and counts its incident relations once. Require at least one includable card and resolution or explicit acknowledgement of every exception. Cancelling leaves the graph and inventory untouched. Before confirming a card exclusion, show the incident relations it will remove. Confirming that list acknowledges each affected relation once. If both endpoints remain included, an invalid relation needs its own acknowledgement.
5. On confirmation, create exactly one native diagram with the chosen viewpoint, real element and relationship types, card links as `propid-turboea-cardId`, native view nodes/connections and the reviewed layout. Open it in the existing native editor. Saving/exporting/reopening preserves these links, bounds and relationship types. Subsequent mapping changes affect future previews and creations; an existing diagram keeps its saved semantics. The creation makes no changes to inventory cards or relations.

The report and card hosts currently gate standard creation on `diagrams.manage`. For native creation, offer only visible viewpoints the caller can both manage and view under the existing backend rule in `require_archimate_permission`. It derives the eligible permission tabs from the layers of the viewpoint's allowed objects. Creation calls for manage access and opening the saved diagram calls for view access. Check each action independently on the selected viewpoint. A grant on any eligible tab satisfies that action. An empty tab set uses the existing any-native-tab fallback. A manage-only user who cannot open the result can still inspect the dependency graph under the host's read permission. The catalogue's editable `domains` field organises navigation. Use the same authorization result for the picker and the write, including when catalogue domains and permission tabs differ. Recheck the module switch and selected viewpoint on the native creation API.

The native LDV create request carries the reviewed inventory card IDs, relation IDs, explicit diagram-local choices and layout as structured inputs. The server resolves canonical names and types, validates every included relation against its stored endpoints and constructs or verifies the Exchange model. Each included inventory card is represented once, with its Exchange card property. Each distinct included inventory relation produces a distinct model relationship identifier, even when two relations map to the same ArchiMate type and endpoints. Inventory relation IDs are input provenance for this one creation, not durable synchronization links: ordinary Exchange read/write and later edits preserve the model relationships. Derive diagram-card rows from the exact set of accepted XML links; reject inconsistent caller-supplied link sets. The general-purpose diagram endpoint and its existing callers retain their contract.

The backend is authoritative for the write. Reuse the native diagram persistence, validation, card-link synchronization, layer authorization and audit path. For this origin, check the selected viewpoint, mapping choices, source card/relation identities, endpoints and permissions against current server state before committing. Apply `CardReadScope(mode="module")` to every referenced card including references embedded in XML; derive links from the accepted model. A stale, purged or newly inaccessible item invalidates the snapshot with a reload action. Hidden identities, counts and labels must not leak in diagnostics. Store only approved model content, not report-only fields such as financial overlays. Validate and save the diagram, links and audit record together. Generate a UUID on first confirmation and keep it for retries of that unchanged reviewed snapshot. Persist the request fingerprint and resulting diagram ID atomically with creation, uniquely keyed by actor and submission UUID. A concurrent or repeated identical request returns the same diagram if still accessible. A changed payload reusing the key returns a conflict. An explicit new creation or a newly reviewed changed snapshot gets a fresh UUID. If the original has become inaccessible or was deleted, return the usual unavailable response without revealing its contents or recreating it.

The request must let the server compare the reviewed result with the result it would actually save, including automatically chosen shapes, oriented relationships, Access modes and agreed exclusions. For a first submission, a change that alters the reviewed result requires a refreshed review before any write. For example, an administrator switching the default from Device to Node while the dialog is open cannot silently change the created element. After a successful commit, an identical retry retrieves the original accessible diagram even if a mapping has since changed.

After creation, the native diagram follows the existing stored-diagram access policy. A reader authorized for the diagram can see its saved labels, shapes and Exchange card properties, including when their current inventory access differs from the creator's. The list of accessible linked cards and opening one of those cards still use the reader's current card permissions. The snapshot contains only the reviewed diagram content. Cover the distinction with two readers who have different inventory access.

## Acceptance checks

- Preview tier selection is identical on the report and card. Cover a subtype overriding a type default, no subtype, a sibling-only mapping, an exact-tier tie, hidden/custom objects, single candidates, and legacy configurations with no default. Reordering candidates does not change results.
- Two administrators replacing the same preference cannot create two defaults. Test both null and non-null subtype scopes, deletion, a denied update, and a workspace import into an instance with an existing preference. Include a hidden-only exact subtype with a valid type-wide default: both preview and server must recognise that the exact scope exists and keep the card unresolved. Confirm that existing manual/MCP mappings still present all legal options.
- At a selected report date, two rows of the same type with opposite endpoints remain individually identifiable. Verify the review when one is filtered out and when both are shown. Test a default change before first confirmation and another after a successful creation whose response was lost. Test a visible viewpoint whose editable domains differ from its permission tabs.
- Switching notation twice retains the same graph and drag positions. A grouped connector stays a count. Two relation types between the same cards remain distinct; test reversed Serving, CRUD-based Access and an invalid oriented pair.
- End to end: move a node, create from the filtered graph, choose the viewpoint, resolve an ambiguity, acknowledge an excluded edge, reopen in the native editor and export/reimport the Exchange file. Assert the element types, linked card IDs, endpoints and relative positions. Exercise cancellation, no eligible cards, and a conflicting viewpoint.
- Test disabled module, read-only viewer, cross-domain management, tampered references, changed visibility between preview and save, and network retry. A failed creation has no partial diagram or audit success. No GET per node; toggling notation on a loaded graph does not repeat the dependency query. Include a manage-only role that cannot read the result, two users sharing one browser, and a visible mapped Location on a viewpoint that omits it from its object list.

## Agreed scope

This design covers the Dependencies report and the dependency section of a card. Both support ordinary cards for unresolved shapes, diagram-local exception choices and creation from individual records in the detailed view. The result is an editable native snapshot. General DrawIO conversion, ArchiMate 4, restyling existing diagrams, global palette changes and writing drawn relations back to inventory are separate features.

## Feature map coverage

The five product entry points changed in the [feature map](https://github.com/TommasoChi/turbo-ea/blob/a1807772a/.claude/rules/feature-map.md) are Card page (2, dependency section), Metamodel admin (3), ArchiMate (16), Diagrams (18, native creation) and Reports (21). The first 46 rows match the existing directed relationships in §2a. The explicitly marked new Reports → ArchiMate link is a proposed addition for implementation. The remaining rows check the platform coverage in §2b, including existing consumers, API contracts, audit, translations and documentation. No change to the protected feature-map file is part of this design document.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| Card page | BPM | The dependency section does not edit process flows. |
| Card page | PPM / Initiatives | Initiative-specific fields stay in their own sections. |
| Card page | ADR & SoAW | Document links remain in their tab. |
| Card page | Risk Register | Risk sections are independent of notation. |
| Card page | TurboLens & Compliance | Report rendering does not alter findings. |
| Card page | Reports | The embedded and full LDV share resolution and creation behavior. |
| Card page | Costs | Cost displays and permissions stay local to their sections. |
| Card page | Licensing | Licence values are outside native diagram content. |
| Card page | EOL | Preserve lifecycle indicators already visible on nodes. |
| Card page | Data quality & flags | Existing card health indicators keep their own rules. |
| Card page | Calculations | Creating a diagram never writes a card field. |
| Card page | Live updates | Continue using the host's card updates; snapshot starts on opening the dialog. |
| Card page | Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Existing Resources linkage discovers the saved diagram; the other tabs keep their contracts. |
| Card page | Extensions | Card slots remain independent of the dependency section. |
| PPM / Initiatives | Card page | The embedded card detail uses the same component where already exposed. |
| Metamodel admin | ArchiMate | Manage optional defaults on the existing mapping bridge. |
| Metamodel admin | Data quality & flags | Default selection does not change field definitions or scores. |
| Metamodel admin | PPM / Initiatives | PPM field mapping is independent. |
| Metamodel admin | Costs | Cost field keys and visibility are independent. |
| Metamodel admin | Catalogues & principles | The mapping editor has no catalogue writes. |
| Metamodel admin | Stakeholders | Stakeholder role definitions are independent. |
| Metamodel admin | Org chart & cones | Current read scope is authoritative at create time. |
| Metamodel admin | Extensions | Extension-contributed subtypes use the same exact-key rule where mapped. |
| Data quality & flags | Metamodel admin | Existing field weights do not consume Enterprise Object defaults. |
| PPM / Initiatives | Reports | Reusing the report shell does not change portfolio reports. |
| BPM | Metamodel admin | BPM relation creation continues to use metamodel keys. |
| BPM | Reports | Process-map notation stays independent. |
| Value chain | Reports | Value-chain views keep their existing renderer. |
| ArchiMate | Diagrams | Create a native row with a viewpoint and Exchange XML. |
| ArchiMate | Metamodel admin | Resolve eligible mappings and administrator defaults; persist the resulting type. |
| Data Modeller | ArchiMate | Shared shortcuts and downloads retain their contracts. |
| Diagrams | ArchiMate | Validate the Exchange model and reopen it in the native editor. |
| Diagrams | Web portals | Creation opens a private editable diagram; existing publication rules apply separately. |
| Reports | Licensing | No licensing query or rendering changes. |
| Reports | EOL | Reuse the host's existing lifecycle data. |
| Reports | Value chain | Value-chain export is separate from the LDV. |
| Reports | Dashboards | Saved report/dashboard references continue to open the report. |
| Reports | Web portals | No change to public filters or portal access. |
| Reports | ADR & SoAW | Existing report references stay valid. |
| Reports | Diagrams | Add the native action alongside standard creation. |
| Reports | Data quality & flags | Notation does not recalculate quality flags. |
| ADR & SoAW | Diagrams | The new diagram uses the existing artifact identity. |
| TurboLens & Compliance | Metamodel admin | Compliance settings do not consume these defaults. |
| TurboLens & Compliance | Reports | Its scenario host does not opt into native creation. |
| Custom locales | Metamodel admin | Use localized labels and stable keys for mappings. |
| Extensions | Diagrams | Existing diagram gateway continues to serve its documented kinds and permissions. |
| Reports | ArchiMate (new) | Render scoped inventory as native symbols and create an editable snapshot. |
| Settings / module flags | ArchiMate, Reports | Honor the ArchiMate module switch and independent native create permissions. |
| Workspace transfer | Metamodel admin, ArchiMate, Diagrams | Existing bundles omit the registry, mappings and viewpoints. Keep preferences instance-local with these records; importing a bundle preserves destination preferences. |
| MCP server | ArchiMate, Diagrams | Existing native tools keep working; diagram-local choices live in Exchange XML. |
| Excel import/export | Reports, Metamodel admin | A report worksheet does not serialize a native diagram or set mapping defaults. |
| REST / OpenAPI / OData | Metamodel admin, Diagrams | Update schemas and regenerate OpenAPI for affected contracts. Existing saved-view OData is independent. |
| Audit / rollback | Metamodel admin, Diagrams | Record default changes using existing metamodel audit conventions and create the native diagram using the existing creation audit/rollback path. |
| Live updates | Reports, Diagrams | Use normal query refresh; future inventory edits do not rewrite an existing diagram. |
| Custom locales & i18n | Reports, ArchiMate, Diagrams | Translate control names, states, errors and accessible descriptions; resolve metamodel labels by key. |
| Deploy | ArchiMate | New metamodel storage needs an Alembic migration and workspace compatibility checks. Use existing runtime components. |
| User manual | Reports, Metamodel admin, ArchiMate | Document the two actions, fallback, exception choices and required permissions. |
| Demo data | Cards, ArchiMate | Exercise mappings with fixtures; existing installs gain no arbitrary default. |
| Platform migration | Cards, Diagrams | Third-party inventory import keeps its existing scope. |

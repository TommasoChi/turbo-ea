# ArchiMate versions · PR 1 — Select a profile and keep it with the diagram

**Design approved · 14 December 2026.** The owner requested mockups before planning. [Open the interactive study](./2026-12-14-archimate-versions-design-assets/index.html) locally and switch screens or versions. The static captures below also work in Git. These are design proposals using synthetic data. They do not establish visual acceptance.

## What an architect can do

An administrator opens Business Context. The 3.2 preference is Business Service for All and Value Stream for its Value Stream subtype. Changing to 4.0 shows the separate, unavailable catalogue. Returning to 3.2 leaves both preferences intact. A diagram created from that card's dependencies retains the profile it was created with, regardless of which catalogue an administrator last viewed.

The decision for this increment is **version selection and isolation**. PR 1 supports native creation and editing only in 3.2. The approved 4.0 admin preview contains no borrowed data and cannot save any 4.0 setting. It makes the boundary visible while the catalogue is pending. The owner confirmed that the 4.0 catalogue belongs to PR 2.

| Surface | 3.2 | 4.0 in this PR |
|---|---|---|
| Card Types, new or existing type and subtype | Edit the shared preferred shape | Inspect the availability message in place of the shape field |
| Card Mapping and Viewpoint Catalog | Use the current registry, defaults, viewpoints and examples | Separate empty state with a return action |
| New native diagram, Studio, Dependencies | Default selection, enabled for authorized users | Visible, disabled, reason next to the control |
| Reopen a saved native diagram | Read-only version label | No 4.0 diagram can be written or implicitly converted |

**Boundary with later work.** PR 2 supplies the version 4 catalogue, its constraints and viewpoints. PR 3 supplies built-in mapping and explicit remapping. PR 4 enables creation only when the renderer, validation, Sync, imports, exports and examples support the chosen version. PR 5 covers wider design improvements. A future upstream sync owns DrawIO Standard ↔ ArchiMate conversion. No global setting, card data migration, relation direction changes, new permissions or redesign of the editor here.

## Step 0. What transfers from upstream

Compared the fork [7b149fb9f](https://github.com/TommasoChi/turbo-ea/tree/7b149fb9fcc344e4cd3e2678419e0bdeb18afa8f) (2.245.0, through #167) with [upstream 46e49c879](https://github.com/vincentmakes/turbo-ea/tree/46e49c8796517314fb3701ed031bfba5de937a02) (2.243.0). Their common ancestor is `aa91cb150`. The same upstream head was used for native Sync. Upstream [#1499](https://github.com/vincentmakes/turbo-ea/pull/1499), [#1501](https://github.com/vincentmakes/turbo-ea/pull/1501) and [#1503](https://github.com/vincentmakes/turbo-ea/pull/1503) are relevant. No upstream commit was merged here.

Upstream selects Standard or ArchiMate **notation** for DrawIO. Its ArchiMate library targets 4 alone. Our native editor needs a **language version** within the ArchiMate diagram kind. Exchange 3.1 is the file encoding. The three choices are independent. Upstream has no native version switch to import unchanged.

Paths below are relative to `frontend/src/features/` unless they start with `frontend/` or `backend/`. A paired test next to a component means its `.test.tsx` file unless noted.

| Upstream source and test evidence | Decision for this increment |
|---|---|
| `diagrams/CreateDiagramDialog.tsx` and paired test, including preserving typed input and resetting the choice on reopen | Adapt those two tests and the local state pattern. Retain the fork's name fallback, permission checks, existing kind toggle and `diagrams/ArchimateViewpointPicker.tsx` callbacks. Never store a language version in `data.notation`. |
| `admin/MetamodelAdmin.tsx`, `admin/metamodel/TypeDetailDrawer.tsx`, `ArchimateElementPicker.tsx` and their paired tests | Reuse the same form locations and the upstream cases for clearing an override, selecting an existing subtype and naming the add-row picker. Keep the fork's `ArchimateShapeField.tsx`, `frontend/src/hooks/useArchimateShapeForm.ts`, `ArchimateSharedMapping.test.tsx` and Enterprise Object associations. Upstream's scalar element would lose alternatives. |
| `reports/LdvNotationSelect.tsx`, paired test and `reports/ldvDiagramExport.test.ts` | Keep the current notation switch and its regression cases. Put version in the native `reports/LdvArchimateCreateDialog.tsx` shared by card and report. Never reinterpret a standard export or change the graph when selecting a version. |
| `frontend/e2e/diagram-archimate.spec.ts`, `diagrams/notation.test.ts` and `diagrams/DiagramEditor.notation.test.tsx` | Adapt the choose, create, reopen journey to the fork's `frontend/e2e/archimate-editor.spec.ts`, `archimate-metamodel-shapes.spec.ts` and `dependency-view.spec.ts`. Preserve the DrawIO tests for its future sync. Native tests inspect the server response and reopened UI, never mxGraph styles. |
| `backend/app/services/archimate.py`, `backend/tests/services/test_archimate.py`, `frontend/src/lib/archimate.ts`, `archimate.structure.test.ts`, `frontend/scripts/gen-archimate-icons.mjs` | Reference for vocabulary provenance and parity in PR 2. Compare upstream's pinned DrawIO 32.7.10 identifiers against the official version 4 standard before using them. Keep the fork's existing Python package `backend/app/services/archimate/` and native renderer. No icon generation here. |
| `backend/alembic/versions/186_archimate_mapping.py`, `backend/tests/services/test_alembic_186_archimate_mapping.py`, `backend/tests/api/test_metamodel.py` | Reuse preservation and invalid-input cases. The fork already has `186_bookmark_query.py`. Do not replay upstream migration 186 or introduce competing `archimate_element`, `archimate_relationship` and `archimate_inverse` fields. Existing relation direction and Access settings survive. |
| No upstream equivalent for the native Viewpoint Catalog, native Sync receipts or filtered native reads | Keep the fork's `ArchitectureStudioTab`, `CardMappingTabContent`, `ViewpointCatalogTabContent`, their paired tests and the native create, retry and transfer contracts below. |

### Compatibility decisions

- `backend/app/services/archimate/relation_table.json` declares 3.2. The 27 built-in viewpoints are verified by `backend/tests/services/test_archimate_viewpoint_seed.py`, despite the older count of 23 in `dev/ARCHITECTURE.md` and the seeding function's docstring. This is a compatibility profile for the current editor, not a claim that the 3.1-derived seed was replaced. The original viewpoint seed and `archimate-exchange-3.1` file format remain valid. Label the current **language profile** 3.2. Do not claim a new XSD or rewrite an XML namespace, example, thumbnail or layout.
- `backend/app/models/enterprise_object.py` and `archimate_viewpoint.py` currently use globally unique keys and key-based foreign keys. A second catalogue cannot safely duplicate those keys. Keep the 3.2 store intact. A future writable 4.0 catalogue needs version-qualified identities, references, defaults and uniqueness, including the All/NULL scope. Do not create a shadow copy of the current data.
- `backend/app/services/archimate/ldv_creation.py` hashes the full request model. Omitting a newly introduced default from the canonical 3.2 input is essential for retries after upgrade. `sync_revision.py` also hashes the entire diagram data object. Keep language metadata out of that object.


## Mockups and interactions

The prototype navigation and headings outside white panels are for review. The version buttons and Studio tabs switch examples. Other fields illustrate the existing product controls. Reuse these exact files in the implementation plan and link each affected task to its screen.

| ID | Surface | Evidence |
|---|---|---|
| M1 | Type properties and the same shape block on new types | [3.2](./2026-12-14-archimate-versions-design-assets/type.png) · [4.0](./2026-12-14-archimate-versions-design-assets/type-4.png) |
| M2 | Subtype template and Add subtype | [Desktop](./2026-12-14-archimate-versions-design-assets/subtype.png) · [Mobile](./2026-12-14-archimate-versions-design-assets/subtype-mobile.png) · [4.0 inherited on open](./2026-12-14-archimate-versions-design-assets/subtype-4.png) |
| M3 | Card Mapping | [Business Service expanded](./2026-12-14-archimate-versions-design-assets/mapping.png) · [4.0 state](./2026-12-14-archimate-versions-design-assets/mapping-4.png) |
| M4 | Viewpoint Catalog | [3.2](./2026-12-14-archimate-versions-design-assets/viewpoints.png) · [4.0](./2026-12-14-archimate-versions-design-assets/catalog-4.png) · [Mobile](./2026-12-14-archimate-versions-design-assets/catalog-4-mobile.png) |
| M5 | New Diagram and the equivalent native-only Studio picker | [Choose version before viewpoint](./2026-12-14-archimate-versions-design-assets/create.png) |
| M6 | Create native ArchiMate diagram from report or card | [Desktop](./2026-12-14-archimate-versions-design-assets/dependencies.png) · [Mobile](./2026-12-14-archimate-versions-design-assets/dependencies-mobile.png) |
| M7 | Open an existing or newly created native diagram | [Read-only profile in the editor](./2026-12-14-archimate-versions-design-assets/reopen.png) |

### Administrator journey · M1–M4

1. Reuse the compact exclusive MUI toggle pattern with a persistent **ArchiMate version** label. Exactly one selection. Start at 3.2 on every fresh opening. Keep this selector local to its form or Studio tab group. It never writes to the user profile, browser storage, the inventory or another open tab.
2. In Card Types, place it immediately above **ArchiMate shape** in the new-type dialog and the type drawer. Include it in Add subtype and in the template opened by clicking the subtype chip. The pencil continues to rename. A nested subtype form starts with the parent's displayed profile and owns its selection until close. It never changes the parent. Existing extension restrictions apply.
3. On 3.2, preserve the current shape preview, eligibility and clear semantics. A subtype uses its exact scope first. Only absence of the entire scope permits inheritance. One eligible mapping resolves automatically, several require an explicit preference. An explicit shape equal to its parent remains explicit. Clearing a preference preserves its associations. The type and Studio editors still update the same record and use the existing stale-write check.
4. In Architecture Studio, share the selector between **Card Mapping** and **Viewpoint Catalog**, aligned with the New action. Switching between these tabs keeps the chosen version. Leaving Studio resets it. A Manage mappings link opens the existing 3.2 mapping view. Do not mount the dormant Relations Mapping tab. The colour actions still concern 3.2 All and the card colour is shared.
5. The 4.0 panel says **The 4.0 catalog is coming soon. Your 3.2 settings are unchanged.** Show **Back to 3.2**. Hide catalogue rows, counts, actions, examples, shape controls and the mapping link in this state. Type metadata and subtype visibility settings remain editable and save normally with no shape choice in the payload. No background creation, resetting or automatic copying of defaults.
6. If a pending 3.2 mapping, shape, viewpoint or example edit would be hidden by a version change or by switching between the two Studio tabs, ask **Discard unsaved ArchiMate changes?** Default to **Keep editing**. **Discard and switch** drops only the affected ArchiMate draft. Keep unrelated form values. During an active mutation or example load freeze navigation between versions. Only an additional dialog above the active form blocks switching until dismissed. A selector inside the active new-type or subtype dialog remains usable. A failed save keeps the draft and profile. On a conflict, keep the current reload and explicit retry behaviour.
7. Selecting 4.0 clears the presented 3.2 selection immediately. Ignore stale responses after a switch, close, account change or loss of eligibility. Partition in-flight reads and cache entries by existing identity and filters plus profile. A failed 3.2 request shows a localized error and Retry, never a 4.0 placeholder. Return to 3.2 revalidates the visible registry, mappings and preferences.

### Diagram journey · M5–M7

- Keep the existing DrawIO / ArchiMate choice and initial kind in `CreateDiagramDialog`. Only its ArchiMate branch shows the new selector between kind and viewpoint. Preserve the name when changing kind. Returning to DrawIO clears native-only pending selections and omits the native version. Preserve the originating layer filter, the EA Delivery callback and the existing post-create navigation.
- In `ArchimateSandboxPage`, use the same control above the native-only `ArchimateViewpointPicker`. Preserve its required-name check. In the shared gallery dialog, retain the viewpoint name fallback. Selecting Blank or an example remains the create action after the existing validations. The native picker alone shows Linked cards after a viewpoint returns eligible suggested card types. M5 illustrates Organization with an eligible Operations card. If there are no eligible types, omit the field. Do not mount the generic DrawIO card picker. A selected card becomes a node in the starter as it does today. No extra create click. Keep the current example error and retry, and protect against duplicate submissions.
- In the detailed dependency view on a card or report, keep the existing notation and graph. Put version before the viewpoint in `LdvArchimateCreateDialog`. Keep the frozen snapshot, positions, individual relation records, mapping choices, acknowledgements and retry identifier. No new creation path in aggregated mode. Choosing a blocked version cannot discard the pending review.
- In all creators, show **Creating 4.0 diagrams requires the 4.0 editor.** beside the disabled 4.0 choice. Do not send a 4.0 request or fetch 4.0 examples. On reopening reset the creator to 3.2. On editor load use the diagram response, never the last selection. Display **ArchiMate 3.2** beside the name in `ArchimateModeler`, including a permitted filtered view. No edit control, implicit conversion, new gallery column or badge in DrawIO.

## Data, APIs and permissions

**Language contract.** The field is `archimate_version`, a string. `"3.2"` is the current profile. `"4.0"` is a recognized but unavailable selection. No bare number, empty string, explicit null, unknown value or fallback from a future profile. Older requests that omit the version use the compatibility behaviour below. A profile identifies the native language only. Do not read it from a viewpoint label, XML namespace, DrawIO notation or user preferences.

| Boundary below /api/v1 | Contract |
|---|---|
| Metamodel catalogue calls | Use the optional query parameter `archimate_version` on all existing `/metamodel/enterprise-objects`, `/metamodel/viewpoints` and `/metamodel/archimate-ldv` reads and writes, including child paths. Omitted means 3.2. The 4.0 admin preview is local and sends no catalogue calls. A direct 4.0 call is rejected even on DELETE. |
| Type and subtype save | Add the optional field **inside** `archimate_shape_choice` on `/metamodel/types` create and update. Send 3.2 explicitly with a choice. Reject an unavailable profile before writing any part of the type. Omitted choice means no preference change. Keep the existing explicit clear and expected-mapping-ID rules. |
| Viewpoint discovery | Same query convention on `/diagrams/viewpoints-for-tab`, its suggested-card and example children, and `/archimate/dependency-view/viewpoints`. Preserve the different filters. The scoped gallery uses configured viewpoint `domains`. The `/diagrams/viewpoints-for-tab` picker uses layers of allowed Enterprise Objects. Keep each route's visibility and permission filters. On each surface explicit 3.2 and omission give the same result even when domains diverge from object layers. |
| Native creation | Optional top-level field on `POST /diagrams` with `kind="archimate"` and `POST /archimate/dependency-view/diagrams`. UI sends 3.2. An omitted native version resolves to 3.2. Non-native requests must omit it. Validate dry runs too. |
| Authenticated diagram responses | Add the resolved top-level field to native list items, create responses, LDV creation and replay, full and filtered detail and update responses wherever a diagram object or creation receipt is returned. Preserve present response shapes otherwise. No version on non-native rows or public, event and Sync payloads. |
| Saved diagram | The version is immutable. `PATCH /diagrams/{id}` must omit it, even if unchanged. Keep existing kind and revision checks. Sync preview and apply, reconciliation, re-open and export use the server-side profile. Do not reinterpret `data.format` or persist a second version inside `data`. |

Use one validation policy at each declared carrier. Reject misplaced version fields (including native `data.archimate_version`), duplicate version query parameters and conflicting carriers on these routes. Do not change unrelated extension or DrawIO data semantics. Preserve authentication, authorization and concealment. An unauthenticated, unauthorized or hidden-resource result keeps its existing 401, 403 or 404 before any resource-dependent version error. For otherwise authorized requests, resolve version errors as follows, first match wins. Each returns HTTP 422 with a stable detail.

| Priority | Condition and example | Detail |
|---|---|---|
| 1 | Top-level version supplied in a native diagram PATCH, even `"3.2"`, `"4.0"` or null | `archimate_version_immutable` |
| 2 | Duplicate query, misplaced or conflicting carriers, unsupported value or wrong type. Includes a DrawIO POST with a top-level `"4.0"` or a native POST with a version inside `data`. | `archimate_version_invalid` |
| 3 | Single `"4.0"` in an allowed location such as a native POST or a catalogue DELETE query | `archimate_version_unavailable` |

Treat a single `"4.0"` in a valid location as recognized at step 2. Do not expose hidden data in errors. Translate these outcomes in the UI. Rejection produces no persisted object, event, receipt, audit mutation or partial change.

Start contract changes in `backend/app/schemas/` (the current `DiagramCreate` is local to `api/v1/diagrams.py`). Preserve the compatibility import where needed. Update shared frontend types, API adapters and the generated OpenAPI document. Keep the current authenticated clients working without a new bootstrap request or additional per-row lookup.

**Storage.** One additive Alembic revision on the actual fork head, currently 224. Add a nullable string column `diagrams.archimate_version` without a global default. Backfill existing native rows to 3.2 only. Preserve every other kind with NULL. Use a named check requiring a non-null supported version for native diagrams and NULL otherwise, including an explicit NULL check for SQL three-valued logic. Match the SQLAlchemy model and all native writers, including `services/diagram_creation.py`, fresh installs and import. A downgrade drops only the new check and column in this 3.2-only release. No change to keys, taxonomy tables, 3.2 mappings, admin choices, relation defaults, example XML or business timestamps. No writes on opening the page. A stored unsupported version must fail closed with 409 `archimate_version_unavailable` for an authorized caller. Preserve the existing visibility checks, including read-only extraction of references where necessary before returning a resource-dependent error. The extension gateway still returns 404 for a hidden XML reference. Never start the 3.2 engine for an unsupported profile.

**Retries and data movement.** Keep the pre-upgrade byte representation of 3.2 LDV fingerprints for both omitted and explicit 3.2. Exclude only the new field from 3.2 canonical input. For LDV, authenticate and check the module first. A correctly placed 4.0 then returns 422 `archimate_version_unavailable` regardless of whether a receipt exists. This input-only result precedes any receipt lookup and discloses no resource state. For omitted or explicit 3.2, preserve the current distinction. A new diagram requires view and manage. A matching retry by the same actor requires view on the stored viewpoint and can succeed after manage is revoked. Without view retain the existing 404. Keep 409 for conflicting content on the same actor-scoped UUID. Keep existing 3.2 Sync digests, request fingerprints, authenticated replay checks and actor scoping unchanged. Version is fixed per row and outside `data`. Future versions must have separate digest and receipt domains before enabling writes.

The Diagrams section in `services/workspace_io/sections.py` carries a plain scalar by introspection. Export the version for native rows. In a legacy bundle, a missing column or blank native cell denotes 3.2. For other kinds accept only blank/absent. Reject unsupported nonblank versions and any native `archimate_version` key in `data__meta`, even a matching 3.2 or null. A matching UUID with different kinds where either side is native is a conflict in both directions. The same applies to a different native profile. Report identity conflicts in the preview conflict count, separate from invalid version cells in the failure count. Check again under lock at apply. Do not convert an existing diagram, change its XML or links, create partial records or publish anything. Extension content packs already reject the entire `Diagrams` sheet at parse time. Keep that boundary and the existing SDK `DiagramRef` fields, link visibility and digest checks. Keep the existing bundle major version, local default shapes, receipts, publication and native link-remapping rules. The seeded catalog remains local. XML import into a native model retains its current profile and validator. Preserve the existing Archive/Exchange format behaviour. MCP clients omitting the field continue to create 3.2 diagrams. No new MCP or plugin command.

**Who sees what.** Keep the existing permission checks for each surface. Show new admin controls only with `admin.metamodel` and ArchiMate enabled. Do not change access to unrelated type properties. Require the enabled module for native creation. Preserve the two existing authorization paths. Ordinary creation through `POST /diagrams` requires `manage` on the chosen viewpoint, including dry runs and reauthorization after XML processing. Do not add a separate `view` requirement to that endpoint. Dependency creation and its viewpoint list require both `view` and `manage` under the existing LDV checks. A role with only `manage` passes the ordinary creation permission check and fails the LDV check. It gains no read rights. Keep visibility checks for linked cards on both paths. Existing read-only users get no new write actions. Keep the actual `archimatediagrams.{business,application,technology}.{view,manage,publish}` decisions and reauthorization after awaits. Querying the preview must not broaden read access. When the module is disabled, hide the selectors. For existing catalogue reads, omitted and explicit 3.2 give the same result under each current gate. For example, an authenticated `/metamodel/viewpoints` GET still succeeds with the same filtered rows, while LDV viewpoint discovery stays 403. No new access through a version parameter. Preserve existing write gates, including 403 for shape and preference writes. Require the module for every native creation including legacy requests, dry runs and MCP through the same backend route. A disabled module returns 403 before version resolution. Never return hidden cards, counts, endpoints or XML via a versioned response. A filtered native read retains its safe projection and stays read-only. No direct writes to linked cards or relations.

## Evidence required before release

| Scenario | Expected proof |
|---|---|
| Fresh install, upgrade, restart and downgrade | Test pre-existing native diagrams including a legacy null viewpoint, DrawIO and other kinds. Verify constraints, no XML diff, unchanged preferences including cleared choices, names and links. Verify a fresh base and migrated DB agree. |
| All and subtype | Round trip between the two admin views. Explicit same-as-parent, inherited, ambiguous and unavailable shapes remain distinct. From a type showing 4.0 open its subtype, verify 4.0, switch the child to 3.2, close and verify the parent still shows 4.0. Test the reverse as well. Try a dirty switch, cancel it, then discard. Saving unrelated metadata on 4.0 must not change a shape. |
| Version boundaries | Verify missing, valid, unsupported, malformed, duplicate and misplaced inputs. Assert the precedence examples, a role with manage only, mismatched domains and layers, a direct write and DELETE on 4.0, a lost permission, hidden object, module off, out-of-order response, cache separation, errors and retry. Confirm a denied request cannot change a row. |
| Creation and reopen | Test gallery, layer-specific page, Studio, EA Delivery, report and card. Cover suggested card types present and absent, blank, example failure and retry, linked cards, disabled choice, keyboard, rapid double click, changing kind, reopening, and an old client with no version. Check the original diagram on failed update. |
| Existing Sync and transfer | Replay a pre-upgrade LDV request with the exact original fingerprint, assert same ID and one event. Assert stale Sync still fails, hidden links survive, and restricted reads stay filtered. Test import of an old bundle, round trip after clearing inventory, invalid and nested version fields, both directions of native versus DrawIO ID collisions, a destination changed after preview, pack rejection and view-only LDV retries. |
| Regression boundaries | Preserve current 3.2 mappings, palette, 3.1 file import/export and DrawIO pathways. Verify `mcp-server/tests/test_archimate_tools.py` compatibility. Regenerate and check OpenAPI. |

Use the Step 0 test pairs, `backend/tests/api/test_{metamodel_shape_palette,enterprise_objects_api,archimate_viewpoints_api,archimate_viewpoint_picker_api,archimate_viewpoint_examples_api,diagrams_archimate_kind,archimate_ldv_creation,archimate_ldv_retry,archimate_sync}.py`, the native workspace transfer tests and the migration/model guards as applicable. Include `frontend/src/features/archimate/ArchimateSandboxPage.test.tsx`, `frontend/src/hooks/useArchimateShapeForm.test.tsx` and contract tests on both API clients. Test new behaviour before implementation. Use the existing isolated DB and E2E runners, never the owner's instance.

**Visual acceptance.** Apply [UI guidelines §§1.1–1.4](https://github.com/TommasoChi/turbo-ea/blob/7b149fb9fcc344e4cd3e2678419e0bdeb18afa8f/frontend/UI_GUIDELINES.md#11-when-a-ui-change-needs-approval) and the [component catalogue](https://github.com/TommasoChi/turbo-ea/blob/7b149fb9fcc344e4cd3e2678419e0bdeb18afa8f/frontend/system-design.md). Treat the shared control as level 3, requiring explicit approval of the affected surfaces before implementation. Reuse MUI, project tokens and static labels. Give both options accessible names, keyboard operation, visible focus, selected-state semantics and a visible availability reason, including in long translations and RTL. Stack fields on narrow screens. No colour-only signal, overflow or inaccessible action.

Translate the English strings and manual into all nine other languages, verify rendered links, images and parity. After targeted tests, capture successful real flows on isolated Playwright with synthetic data at 1600 × 1000 and 390 × 844 where applicable. Cover M1–M7, creation and editing of types and subtypes, dirty confirmation, errors, 4.0 empty and disabled states, mobile and filtered reads. Compare previous UI where available, approved mockups and actual renders. Report missing evidence. Fix defects, show the results together and get explicit owner acceptance or waiver **before** simplify. Recheck only affected states after later visual changes. Include model, transfer, permission and API checks in the normal project review chain.

## Independent review

The builder check of `0a4ed85fe` used the committed design, HTML, project rules and selected code and test excerpts. The author checked the rendered previews separately. The revisions preserve the distinct creation permissions and viewpoint filters, order version errors, scope the modal guard, and correct the M1 → M2 transition and M5 card selection. The owner approved the empty preview for PR 1 and deferred the catalogue to PR 2.

The second independent review clarified LDV authorization on retry, workspace collisions, metadata validation and module-off reads. These decisions preserve current access and prevent implicit conversions. The 4.0 catalogue remains in PR 2.

## Agent's calls

- Use local selectors instead of a global preference. Read the stored profile on reopen. Each form starts independently except the nested subtype and the two Studio sub-tabs.
- Keep existing access and filtering differences between entry points. Treat a version on a native PATCH as immutable before considering its value.
- Use an empty 4.0 preview until real data exists. The native version remains fixed after creation. The owner confirmed this split before planning.
- Persist the profile as diagram metadata. Leave native XML and existing fingerprints untouched. Avoid a second catalogue or duplicated mapping columns in this increment.
- Treat native and non-native rows with the same ID as a transfer conflict. Reject a second version inside native metadata. Keep legacy catalogue read gates and distinguish a retry from a new creation.
- The mockups are focused excerpts, with illustrative labels, object counts and type colours. Product controls and permissions outside the excerpts remain in place.

## Feature map coverage

[Capability relationships](https://github.com/TommasoChi/turbo-ea/blob/7b149fb9fcc344e4cd3e2678419e0bdeb18afa8f/.claude/rules/feature-map.md) at the pinned base, extended here with the three relationships added by this branch (36 → 16, 36 → 18 and 42 → 16). Primary changes are 3, 16 and 18. Include hosts 2 and 21 and compatibility surfaces 36, 39, 40, 43 and 45 conservatively. Row order and direction follow §2a, including its grouped card row. The additional platform rows cover §2b. Read the corresponding §3 rules before planning.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 2 Card page | 13 BPM | BPMN process tabs keep their current model. |
| 2 Card page | 12 PPM / Initiatives | Initiative finances never read the diagram profile. |
| 2 Card page | 23 ADR & SoAW | Standing and mentions are independent of diagrams. |
| 2 Card page | 24 Risk Register | No change to risk links. |
| 2 Card page | 25 TurboLens & Compliance | Findings retain their current visibility. |
| 2 Card page | 21 Reports | Use the same native version and review dialog in both LDV hosts. |
| 2 Card page | 10 Costs | No cost fields move into a diagram. |
| 2 Card page | 11 Licensing | License sections retain their access check. |
| 2 Card page | 26 EOL | No product lifecycle edits. |
| 2 Card page | 8 Data quality & flags | No changes to card scoring inputs. |
| 2 Card page | 27 Calculations | No calculated field depends on the profile. |
| 2 Card page | 30 Live updates | Keep existing subscriptions and refresh events. |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Resources still open the saved diagram by ID. No new links or hidden IDs in any tab. |
| 2 Card page | 42 Extensions | Extension tabs and header slots are unchanged. |
| 3 Metamodel admin | 16 ArchiMate | Share the 3.2 preference between the type or subtype and the mapping editor. |
| 3 Metamodel admin | 8 Data quality & flags | Switching a version never saves a type or recomputes scores. |
| 3 Metamodel admin | 21 Reports | Leave filter visibility and report fields alone. |
| 3 Metamodel admin | 12 PPM / Initiatives | The selector is outside the PPM field schema. |
| 3 Metamodel admin | 32 Web portals | Portal filter defaults stay unchanged. |
| 3 Metamodel admin | 10 Costs | No cost-bearing field changes. |
| 3 Metamodel admin | 15 Catalogues & principles | No regulation or principle changes. |
| 3 Metamodel admin | 5 Stakeholders | No role changes. |
| 3 Metamodel admin | 6 Org chart & cones | Visibility cones stay independent of the catalogue. |
| 3 Metamodel admin | 42 Extensions | Keep extension-owned type and subtype protections. |
| 8 Data quality & flags | 3 Metamodel admin | No field weight or scoring changes. |
| 10 Costs | 2 Card page | Cost side panels keep the standard card context. |
| 10 Costs | 36 Workspace transfer | Archive size limits remain in force. |
| 12 PPM / Initiatives | 2 Card page | Initiative pages keep their card context. |
| 12 PPM / Initiatives | 21 Reports | No change to the report shell or PPM filters. |
| 13 BPM | 3 Metamodel admin | BPM keeps the configured relation keys. |
| 13 BPM | 21 Reports | No change to the process map. |
| 14 Value chain | 21 Reports | No value-chain export change. |
| 16 ArchiMate | 18 Diagrams | Persist and reopen a native profile with its original viewpoint. |
| 16 ArchiMate | 3 Metamodel admin | Type-wide 3.2 preferences still drive palette colours. |
| 17 Data Modeller | 16 ArchiMate | No changes to shared shortcuts or download components. |
| 18 Diagrams | 16 ArchiMate | Guard native creation and preserve Exchange and Sync compatibility. |
| 18 Diagrams | 32 Web portals | No new publication surface or public metadata. |
| 21 Reports | 11 Licensing | No change to license filtering. |
| 21 Reports | 26 EOL | No change to product rollups. |
| 21 Reports | 14 Value chain | No value-chain API changes. |
| 21 Reports | 22 Dashboards | No change to KPI snapshots. |
| 21 Reports | 32 Web portals | Portal stakeholder filtering is unchanged. |
| 21 Reports | 23 ADR & SoAW | Preserve the EA Delivery creation callback and caller navigation. |
| 21 Reports | 18 Diagrams | Detailed LDV passes 3.2 for native creation. Keep DrawIO export separate. |
| 21 Reports | 16 ArchiMate | Reviewed graph, viewpoints and retry identity keep the same profile. |
| 21 Reports | 8 Data quality & flags | Report quality bands are unchanged. |
| 23 ADR & SoAW | 18 Diagrams | Decisions still link by diagram ID. |
| 25 TurboLens & Compliance | 3 Metamodel admin | Compliance regulations do not use preferred shapes. |
| 25 TurboLens & Compliance | 21 Reports | Shared LDV hosts keep their existing creation permissions. |
| 30 Live updates | 43 MCP server | No change to token revalidation. |
| 33 Users & auth | 40 Custom locales | No change to supported user languages. |
| 36 Workspace transfer | 16 ArchiMate | Validate the native version, Exchange XML and destination catalogue on import. |
| 36 Workspace transfer | 18 Diagrams | Transfer the version separately from XML. Check legacy rows and destination kind and version conflicts. |
| 40 Custom locales | 3 Metamodel admin | Register the new UI strings for custom locales. Keep viewpoint names and existing entity label resolution. |
| 40 Custom locales | 41 AI features | No changes to AI translation. |
| 42 Extensions | 36 Workspace transfer | Reject the Diagrams sheet at the existing content-pack parser. Workspace transfer alone carries the profile. |
| 42 Extensions | 18 Diagrams | The artifact gateway cannot override the profile or bypass filtering. |
| 42 Extensions | 16 ArchiMate | Check the stored version on native artifact reads and writes after authorization. |
| 42 Extensions | 43 MCP server | No changes to extension grants or tools. |
| 34 Module flags | 3, 16, 18, 21 | Suppress new controls when disabled, preserve permission and module enforcement. |
| 36 Workspace transfer | 16, 18 | Keep the registry and native submission receipts local to the destination. |
| 39 REST / OpenAPI | 3, 16, 18 | Document the version parameter, response and errors in the generated contract. |
| 43 MCP | 16, 18 | Keep existing 3.2 create and save requests valid. No 4.0 tools. |
| 35 Audit and 30 live updates | 16, 18 | Browsing emits nothing. Creation emits once. No payload expansion for events. |
| 45 Manual | 3, 16, 18, 21 | Explain selection, availability, formats and existing diagrams. Register new manual captures in `scripts/screenshots/pages.ts` separately from acceptance images. |
| 46 Demo data | 16, 18 | Use isolated fixtures for previews. No new production or demo records. |

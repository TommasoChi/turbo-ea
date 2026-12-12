# ArchiMate dependency view implementation plan

**Shipped in two increments.** [PR #138](https://github.com/TommasoChi/turbo-ea/pull/138) added the ArchiMate view and mapping defaults. [PR #149](https://github.com/TommasoChi/turbo-ea/pull/149) added native diagram creation from the report and card. The checklists below record the original implementation plan.

> **For agentic workers:** Use `superpowers:subagent-driven-development` with the project's named agents. Steps use checkboxes. The calling session owns Git.

**Goal:** Show the filtered dependencies of an inventory card in native ArchiMate notation and create an editable, card-linked diagram from the reviewed graph.

**Architecture:** The report and the card detail share the LDV. Map its scoped records to the fork's native element and relationship types. The browser owns display and diagram-local choices. The backend checks the reviewed result and writes one Exchange diagram in one transaction.

**Tech stack:** React Flow, MUI, TypeScript, diagram-js, Open Group Exchange XML 3.1, FastAPI, SQLAlchemy, PostgreSQL and Alembic.

**Spec:** [Approved design and visual walkthrough](../specs/2026-12-09-archimate-dependency-view-design.md#visual-walkthrough). [Open the interactive mockups](../specs/2026-12-09-archimate-dependency-view-design-assets/mockups.html).

## Step 0 — Upstream reuse inventory

- [x] Fetched upstream main. Source `cb17624b766c4057a41e1d6e62842f3a5c8d2678` (2.239.1), fork main `a1807772a94166c8a19fd1d2c712eaefe2dd53b4`, merge base `aa91cb15073462eb2beaf0fda2c69a5d89d44e1c`. Relevant upstream commits are `97f6585ef` (#1499), `2d21ad067` (#1501) and `70f046359` (#1503). The fetched upstream tip matches the spec.
- [x] Compared the upstream changes and the fork's edits since that base. Use the existing Git objects in the primary checkout. For each row below, the source is the pinned upstream tree and the destination is the **same path** unless specified. `reports/` below abbreviates `frontend/src/features/reports/`. New fork-specific files are identified in the tasks. If a sync lands before execution, recheck just the affected rows.
- [x] Identified what can be taken verbatim, which tests need changes, and which behaviors the native editor already owns.

| Upstream source → fork destination | Reuse decision | Test disposition |
|---|---|---|
| `reports/LdvNotationSelect.tsx` | Take the component verbatim. Keep its default export, props and accessible button group. In `frontend/src/types/index.ts` take the `DiagramNotation = "standard" \| "archimate"` declaration only. | Take `reports/LdvNotationSelect.test.tsx` at the same path. Preserve the six button, value, order and accessibility cases. Adapt the seventh assertion about the hint to cover an unresolved mapping. |
| `frontend/src/i18n/locales/en/reports.json` | Port `dependency.notation`, `dependency.notationHint`, `dependency.createDiagramStandard` and `dependency.createDiagramArchimate`. Keep the upstream button labels. Explain when the card keeps its ordinary shape in the hint. | Selector assertions above, then normal translation and locale parity checks. |
| `reports/LayeredDependencyView.tsx`, `reports/ldvViewModel.ts`, `reports/ldvDisplaySettings.ts` | Adapt the selector wiring, display patch and handle remeasurement to fork live nodes. Preserve dragged positions and fork marker/extra-field updates. Persist only the new notation under a user-specific key. | Port the applicable cases in `LayeredDependencyView.test.tsx`, `LdvNode.test.tsx`, `ldvViewModel.test.ts`, `ldvDisplaySettings.test.ts` under `reports/`. Keep fork `LayeredDependencyView.change-markers.test.tsx` and `LayeredDependencyView.display-fields.test.tsx`. |
| `reports/ArchimateNodeShape.tsx`, `reports/LdvArchimateMarkers.tsx`, `reports/ldvArchimateEdges.ts` | Keep names, paths and display responsibilities. Adapt the implementations to the fork's `engine/notation.ts`, glyphs and `engine/connectionStyle.ts`. Preserve accessible labels, neutral cards, fallback reasons and the native allowed-relationship check. | Adapt same-stem `.test.tsx` / `.test.ts` files and `reports/LdvEdge.test.tsx`. Assert native Device body, marker ends, Access mode and plain fallback, in place of DrawIO stencil identifiers. |
| `reports/layeredDependencyLayout.ts`, `reports/ldvEdgeGeometry.ts`, `reports/ldvLineStyle.ts`, `reports/LdvLineStyleSelect.tsx` | Port only data fields for native display and applicable outline/line-style handling. Keep the existing routing and the fork's per-record semantic edge identity. A native mapped line uses its relationship pattern. | Adapt `layeredDependencyLayout.test.ts`, `ldvEdgeGeometry.test.ts`, `ldvLineStyle.test.ts`, `LdvLineStyleSelect.test.tsx` in the same directory. Exercise standard lines, native lines and grouped connectors separately. |
| `reports/ldvDiagramExport.ts`, `reports/ldvDiagramExport.test.ts` (#1499) | Keep the fork versions. For the native snapshot reuse `absolutePosition` and `exportRoute` from `reports/ldvEdgeRouting.ts`. Source relation IDs come from Task 2. `withArchimateInputs` produces DrawIO styles. | Retain the fork export tests. Adapt dragged-node and waypoint expectations into the new native snapshot test in Task 5. |
| `frontend/e2e/dependency-view.spec.ts` | Port the #1503 case that switches notation and back. Keep the fork's fixtures and selectors where they differ. | Assert native bodies, accessible reasons, drag stability and equivalent card/report behavior. Add native creation to the fork's `frontend/e2e/archimate-editor.spec.ts`. |
| Upstream-only vocabulary and flows | Leave upstream `frontend/src/lib/archimate.ts`, generated `archimateNodeShapes.ts`, `reports/archimateSvg.ts`, DrawIO `features/diagrams/notation.ts`, stencils, palette and migration `186_archimate_mapping.py` with their own implementation. Use the existing fork taxonomy, Enterprise Object bridge and native editor. | Skip DrawIO-specific `archimateEnds.parity.test.ts`, stencil/generator assertions, `diagram-archimate.spec.ts` and #1501 palette/notation mutation cases for native behavior. Keep the equivalent fork taxonomy, Exchange round-trip and permission tests. |

## Mockups shared with the spec

These are the same assets referenced in the spec. The screenshots illustrate the flow. Native outlines and exclusion behavior follow the written design.

| Mapping default · Task 1 | Dependency view · Task 3 |
|---|---|
| ![Administrator chooses the Hardware default](../specs/2026-12-09-archimate-dependency-view-design-assets/card-mapping.png) | ![Report shows a Device and a software card awaiting resolution](../specs/2026-12-09-archimate-dependency-view-design-assets/dependency-view.png) |

| Create and review · Tasks 4–5 | Native editor · Tasks 5–6 |
|---|---|
| ![Author reviews shapes and the excluded relation](../specs/2026-12-09-archimate-dependency-view-design-assets/create-diagram.png) | ![Native diagram with three linked cards](../specs/2026-12-09-archimate-dependency-view-design-assets/native-diagram.png) |

## Global constraints

- Ship in two usable increments. Tasks 1–3 deliver defaults and read-only visualization. Tasks 4–6 deliver creation and native editing. Keep the ordinary LDV as the initial view and gate the two participating surfaces on the module switch.
- Reuse the fork's `archimate_type`, `archimate_reversed` and `archimate_access`, native relationship matrix, `propid-turboea-cardId` and `archimate-exchange-3.1`. Standard DrawIO export, TurboLens, manual linking and the MCP mapping catalogue keep their existing contracts.
- Use the primary checkout, feature branch from updated fork main, targeted tests in sequence, scoped ORM reads, existing audit/events and translated labels. Read the five feature entries in [.claude/rules/feature-map.md](https://github.com/TommasoChi/turbo-ea/blob/a1807772a/.claude/rules/feature-map.md#3-where-to-look) and their listed rules before the related task. For migrations also read `workspace-transfer.md`; for contract changes read `api-contracts.md`; for React requests read `frontend-patterns.md`.
- In each task first add its regression tests, run the listed selection red, implement, run it green, then commit the tested change. Backend commands below use the repository root and Git Bash on Windows; frontend npm commands run from `frontend/`. Run Ruff before each commit. Keep the local checks scoped to the affected files.

## Review focus

| Failure mode | Proof |
|---|---|
| Hidden exact-subtype rows incorrectly fall through to a type default | Task 1 shared cases include hidden-only, unsupported-only and sibling-only scopes. |
| Opposite or parallel rows are lost inside a single LDV edge | Tasks 2–3 assert distinct IDs and oriented ends at the selected date. |
| A notation flip moves a dragged card or leaks a previous user's preference | Task 3 switches twice after dragging and changes signed-in identity. |
| A view or default changes between preview and save | Task 4 denies or returns a fresh-review conflict before writing, including for automatic choices. |
| A lost response or simultaneous confirmation creates two diagrams | Task 4 uses two independent transactions and asserts a single diagram and creation event. |

## Task 1 — Administrator default and shape resolution

**Owners and files.** Backend-dev: `backend/app/models/enterprise_object.py`, new `backend/alembic/versions/222_archimate_ldv_defaults.py`, `backend/app/api/v1/metamodel.py`, new `backend/app/schemas/archimate_ldv.py` and `backend/app/services/archimate/ldv_mapping.py`. Frontend-dev: `frontend/src/api/enterpriseObjects.ts`, `frontend/src/types/index.ts`, `features/admin/metamodel/CardMappingTabContent.tsx`, `CardMappingRowEditor.tsx` and their colocated tests (feature paths are under `frontend/src/`). Migration numbers here and in Task 4 assume head 221; take the next free revisions at execution. [Mapping mockup](../specs/2026-12-09-archimate-dependency-view-design-assets/card-mapping.png).

- [ ] Add cases to `backend/tests/api/test_enterprise_objects_api.py` and new `backend/tests/services/test_archimate_ldv_mapping.py`. Add shared JSON cases at `backend/tests/fixtures/archimate/ldv_mapping.json` for the Python resolver. Task 3 will consume this same fixture in Vitest. Include exact > type, sibling, null subtype, zero/one/many, absent default, hidden or unsupported default, clearing, deleting, hiding and reordered candidates. Unrelated manual/MCP mappings still return all existing choices.
- [ ] Implement a default flag on a mapping with a partial unique index on (card type, subtype) for preferred rows, treating null subtypes as equal. Legacy rows start false. Serialize changes on the parent card type; compare the supplied previous default with the current one and replace/clear atomically. Reject a mapping outside the scope or an ineligible choice. Test two competing writers on an initially empty scope and on an all-subtypes scope, 403 for a non-admin, 422 invalid choice, 409 stale edit with latest selection.
- [ ] Add `PUT /metamodel/archimate-ldv/default` with `{card_type_key, card_subtype_key, mapping_id, expected_mapping_id}` (nullable IDs for clear/unset). Reuse `admin.metamodel` and record changed defaults in the metamodel audit. Add one bulk authenticated `GET /metamodel/archimate-ldv/scopes` with entries `{card_type_key,card_subtype_key,candidates:[{mapping_id,element_type}],default_mapping_id}`. Emit an empty entry for hidden-only exact scopes and suppress hidden object identities. A distinct scope with one eligible candidate resolves even if its old default became ineligible. Cache this query and invalidate after a successful admin change.
- [ ] In Card Mapping, show candidates for the selected scope and one preference control. Saving, clearing and handling a stale response update the same scope. Prove alternative mappings survive and a second administrator can review the latest choice before retry. Add a workspace import/export regression to `backend/tests/services/test_workspace_io_roundtrip.py` covering preservation of the destination preference and omission of the registry-owned preference. In that test inspect the exported bundle and assert the object registry, mapping rows and preference fields are absent. An import into an instance with a configured default must preserve it. This is the coverage guard for this exclusion: the existing ID-column guard covers registered export sections only. Record the exclusion in the workspace-transfer checklist via the project's rule-change approval procedure. Apply the same bundle-content check to instance-local submission receipts in Task 4.
- [ ] Verify with `./scripts/test.sh tests/api/test_enterprise_objects_api.py tests/services/test_archimate_ldv_mapping.py tests/services/test_workspace_io_roundtrip.py` and `npm run test:run -- CardMappingRowEditor.test.tsx CardMappingTabContent.test.tsx`. Commit increment 1's mapping feature.

## Task 2 — Source records in the existing dependency query

**Owner and files.** Backend-dev: `backend/app/api/v1/reports.py` (dependencies), new response types in `backend/app/schemas/archimate_ldv.py`, `backend/tests/api/test_reports.py`, `backend/tests/services/test_dependency_edge_collapse.py`. Frontend-dev: extend `GEdge` in `features/reports/layeredDependencyLayout.ts` and the shared response typing.

- [ ] Cover the existing plain graph and an opted-in graph with A→B and B→A of the same type, a different type, distinct CRUD attributes, dated records and a hidden endpoint. Assert identical representative edges for existing callers, accurate IDs/dates per opted-in edge, and absence of hidden nodes, counts and relations.
- [ ] Add `include_relation_records: bool = false` to `GET /reports/dependencies`. Each existing representative gains `records: [{id,source,target,type,lifecycle,crudCreate,crudRead,crudUpdate,crudDelete}]` only when requested. Reuse the already loaded rows and scoped endpoint pairs before the representative collapse. Whitelist the four booleans. Source subtype is already on the node. Omit synthetic hierarchy lines from these records. The request keeps the existing host permission and `CardReadScope(mode="module")` with subtype denials.
- [ ] With the module enabled, report and card hosts request records on their initial graph load even when Standard is selected. On toggle, reuse that response and the bulk scoped mapping. Lifecycle and user filters operate on individual records before review. Verify both opt-in/legacy responses with `./scripts/test.sh tests/api/test_reports.py -k dependenc` then `./scripts/test.sh tests/services/test_dependency_edge_collapse.py tests/services/test_card_read_scope_guard.py tests/services/test_relation_lifecycle_guard.py`. Commit the additive contract.

## Task 3 — Native notation in the two LDV hosts

**Owner and files.** Frontend-dev: Step 0 report files, `features/reports/DependencyReport.tsx`, `features/cards/sections/LayeredDependencySection.tsx`, `features/archimate/mapping/resolveMapping.ts` and new `features/archimate/mapping/resolveLdvShape.ts`. Reuse `engine/notation.ts`, `engine/icons.ts`, `engine/connectionStyle.ts` and `taxonomy/relationships.ts` under `features/archimate/`. [Dependency mockup](../specs/2026-12-09-archimate-dependency-view-design-assets/dependency-view.png).

- [ ] Implement `resolveLdvShape(typeKey, subtypeKey, scopes)` returning eligible candidates and a resolved type or reason. Create `features/archimate/mapping/resolveLdvShape.test.ts` beside the resolver in this task. Run it against the JSON fixture written and exercised in Python in Task 1. Keep existing manual linking functions intact. Use native body/glyph, lifecycle markers and accessible card labels. Show an unresolved card in ordinary notation with its reason. In both hosts a failed mapping read shows the ordinary view plus retry. TurboLens never opts in.
- [ ] Implement the Step 0 components. Restore the viewer's notation independently of existing shared display settings; clear cached state when identity changes. Preserve filters, zoom, selected node, grouping and live positions. Test first visit, module off, failure/retry, switching users, toggling after drag, and one dependency fetch across toggles.
- [ ] In detailed notation, keep relation UUIDs as semantic edge keys. Apply host date/preview settings to each source row, orient by inventory relation type, apply native reversal exactly once, translate the four CRUD flags for Access, then call `isRelationshipAllowed` and `connectionStyle`. Keep a rejected relation as a labelled ordinary line with the reason. Keep synthetic hierarchy and count connectors as LDV decorations. Test mixed mapped/unmapped endpoints, two same-type opposite relations, reversed Serving and Read/Write/ReadWrite/Access. Verify geometry on a shape change without resetting the graph. Use fork upstream-regression tests from Step 0 alongside the new cases.
- [ ] Run `npm run test:run -- LdvNotationSelect ldvDisplaySettings ldvViewModel resolveLdvShape ldvArchimateEdges ArchimateNodeShape LdvArchimateMarkers LdvEdge ldvEdgeGeometry ldvLineStyle LdvLineStyleSelect LdvNode layeredDependencyLayout LayeredDependencyView DependencyReport LayeredDependencySection`. Commit. **Increment 1 can be released at this point.**

## Task 4 — Atomic native creation API

**Owner and files.** Backend-dev: `backend/app/api/v1/archimate.py`, `backend/app/api/v1/diagrams.py`, schemas from Task 1, new `backend/app/services/archimate/ldv_creation.py`, new `backend/app/models/archimate_ldv_submission.py` registered in `models/__init__.py`, new `backend/alembic/versions/223_archimate_ldv_submissions.py`. Reuse `services/archimate/taxonomy.py`, `validate.py`, and the diagram persistence and event path. Read `db-sessions-events-audit.md`, `public-access.md`, `card-read-scope.md` and `workspace-transfer.md`.

- [ ] Implement bulk `GET /archimate/dependency-view/viewpoints` returning visible, **viewable and manageable** viewpoints and their allowed object keys. Reuse the native backend permission-tab calculation from allowed-object layers, including the empty-tab fallback. Evaluate both grants independently. Share the effective predicate with the write. Use one batched catalogue/permission read, including for a reports-only viewer who can read the graph but has no native command.
- [ ] Add `POST /archimate/dependency-view/diagrams` with name, viewpoint key, submission UUID, frozen host context and reviewed structured rows. Host context includes `host` (report/card), effective date, `previewPlanned`, `persistRetired` and the optional active timeline span used by `edgesAtDate`. Card detail uses its snapshot date with both flags false and no span. Local filters, centre, expansion and layout delimit the submitted IDs; the server validates the submitted rows without re-running inventory exploration. Card rows carry inventory ID, reviewed label, winning shape, decision (auto/explicit/exclude) and finite model bounds. Relation rows carry inventory ID, stored inventory source/target, separately reviewed native source/target, native type and Access mode if included, reason/acknowledgement if excluded, and finite ordered bendpoints. Distinguish exclusions covered by an explicitly excluded endpoint. Reject duplicate IDs, missing endpoints, foreign choices, unknown keys, zero included cards and oversized requests. No caller-supplied XML or parallel link set. Success returns diagram ID and kind.
- [ ] Re-read module switch, visible viewpoint, both grants, referenced cards in module scope, relation identities and canonical names in bulk. Recompute shape/default, viewpoint eligibility (including visible cross-cutting types such as Location), relation matrix, Access and direction. Compare reviewed vs current semantic outcomes including exclusions. A stale selection needs a new review (409); hidden/purged inputs return the same anonymous unavailable response (404). Verify relation lifecycle against the frozen host context. At the same date, test a future relation with preview on/off and an ended relation at an active timeline mark. Compare the approved native endpoint pair as well as type and Access: if only the Serving reversal changes before confirmation, return 409 and write nothing. Render a blank-model Exchange document with unique element/relationship/node/connection identifiers, reviewed layout, names and card properties. Validate against native rules and its XML size cap. Derive link rows from that accepted document.
- [ ] Persist unique `(actor_id, submission_uuid)`, canonical request fingerprint and nullable resulting diagram FK (`ON DELETE SET NULL`, retain the receipt until its actor is deleted). Reserve the key atomically and save diagram, links, event/audit and receipt in one transaction. Reuse native persistence below its current commit boundary. Keep generic creates and MCP dry-run behavior intact. On identical retry after commit, check current access to the saved diagram and return it, including after a mapping change. Reusing the key for a different request returns conflict. A missing or inaccessible result returns unavailable. Exercise two overlapping transactions, rollback after a failed validation/write, a lost response and deletion. Keep receipts instance-local and test their exclusion from workspace bundles.
- [ ] Add `backend/tests/api/test_archimate_ldv_creation.py` and `backend/tests/services/test_archimate_ldv_creation.py`. Pin success, 403/manage-only, disabled module, 404 hidden endpoint, invalid pair, stale default, distinct parallel relationships, explicit exclusion, retry and exact XML/DB links. Verify a second authorized diagram reader sees the stored artifact while current card permission governs linked-card reads. Run `./scripts/test.sh tests/api/test_archimate_ldv_creation.py tests/services/test_archimate_ldv_creation.py tests/api/test_archimate_diagram_permissions.py tests/api/test_diagrams_archimate_kind.py tests/services/test_archimate_validate.py`; include Task 1 workspace round-trip and scope guard. Commit.

## Task 5 — Review dialog and open in the native editor

**Owner and files.** Frontend-dev: new `features/reports/LdvArchimateCreateDialog.tsx`, `features/reports/ldvArchimateSnapshot.ts` and adjacent tests, `api/diagrams.ts`, types, both host components and `LayeredDependencyView.tsx`. Reuse the fork's existing native editor route and Exchange tests. [Review dialog](../specs/2026-12-09-archimate-dependency-view-design-assets/create-diagram.png) · [Native result](../specs/2026-12-09-archimate-dependency-view-design-assets/native-diagram.png).

- [ ] Capture the live graph and Task 4 host context when the command opens in either notation. For the report feed the per-record view into date filtering before a representative row can hide an eligible sibling. For card detail apply its in-effect-today filter to each record. Include off-screen cards inside the filtered graph once, exclude collapsed-away records, require detailed mode when aggregation conceals members. Use absolute node positions after drag and valid bends in the **native** source-to-target order (reverse the bend list when the ends flip). Drop lane backgrounds, synthetic hierarchy and report overlays. Test distinct IDs for two lines with the same mapped type. Keep a frozen snapshot while the user reviews it.
- [ ] Show the native action independently of standard DrawIO permissions and require at least one Task 4 viewpoint. Start from a blank model. Review name, viewpoint, resolved card/shape pairs, included counts, and each conflict. At the winning mapping scope offer only eligible alternatives for the viewpoint, or exclude the card. Offer authorized users a return to Card Mapping for a missing mapping. Changing shape/viewpoint recalculates incident lines and invalidates obsolete acknowledgements. List every affected edge once before confirming a card exclusion. A remaining invalid line needs its own acknowledgement. Cover cancellation and no eligible card.
- [ ] Generate the submission UUID on first valid confirmation. Reuse the same request on timeout; editing it or refreshing a stale review creates a new UUID. Handle anonymous unavailable and permission changes using the latest scoped graph. Navigate to `/admin/architectureStudio/<id>` only on success. Reopening uses stored semantics and the existing editor. Verify `npm run test:run -- LdvArchimateCreateDialog ldvArchimateSnapshot ldvDiagramExport DependencyReport LayeredDependencySection readExchange writeExchange`. Commit.

## Task 6 — Verify the two increments through their normal entry points

- [ ] Frontend-dev and backend-dev complete the English UI/manual changes in `docs/guide/reports.md`, `docs/guide/archimate.md`, EN reports/admin/archimate namespaces, and regenerate `docs/api/openapi.json` with `scripts/dump_openapi.py` for both new contracts and additive report fields. Update VERSION and changelog for the product PR. Apply the runtime docs, i18n and pre-PR sequence at the boundary of each increment if shipped separately.
- [ ] Run the project translator, docs-keeper's `./scripts/docs/docker-docs.sh all`, targeted backend/ frontend tests and backend mypy. E2e-tester adapts the Step 0 browser case and extends `frontend/e2e/archimate-editor.spec.ts`: on the isolated stack, set Hardware's default, visit report and card LDVs, drag, switch notation, resolve a Software ambiguity, acknowledge an unmapped edge and open the native editor. Verify XML on export/reimport, positions, types, view connections and real card IDs. Test that changing the default later affects a new graph and leaves the saved diagram intact. Use `./scripts/e2e/docker-e2e.sh all e2e/dependency-view.spec.ts e2e/archimate-editor.spec.ts`. The two existing specs are the e2e scope.
- [ ] Run the project's simplify and independent review sequence and record the targeted results before proposing a PR. No production deployment or sync is part of this plan.

## Feature map coverage

Each row carries forward the impact from the spec and identifies the task that implements or checks it.

| Feature | Related feature | Impact | Task |
|---|---|---|---|
| Card page | BPM | The dependency section does not edit process flows. | 3, 5 |
| Card page | PPM / Initiatives | Initiative-specific fields stay in their own sections. | 3, 5 |
| Card page | ADR & SoAW | Document links remain in their tab. | 3, 5 |
| Card page | Risk Register | Risk sections are independent of notation. | 3, 5 |
| Card page | TurboLens & Compliance | Report rendering does not alter findings. | 3, 5 |
| Card page | Reports | The embedded and full LDV share resolution and creation behavior. | 3, 5 |
| Card page | Costs | Cost displays and permissions stay local to their sections. | 3, 5 |
| Card page | Licensing | Licence values are outside native diagram content. | 3, 5 |
| Card page | EOL | Preserve lifecycle indicators already visible on nodes. | 3, 5 |
| Card page | Data quality & flags | Existing card health indicators keep their own rules. | 3, 5 |
| Card page | Calculations | Creating a diagram never writes a card field. | 3, 5 |
| Card page | Live updates | Continue using the host's card updates; snapshot starts on opening the dialog. | 3, 5 |
| Card page | Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Existing Resources linkage discovers the saved diagram; the other tabs keep their contracts. | 3, 5 |
| Card page | Extensions | Card slots remain independent of the dependency section. | 3, 5 |
| PPM / Initiatives | Card page | The embedded card detail uses the same component where already exposed. | 3, 5 |
| Metamodel admin | ArchiMate | Manage optional defaults on the existing mapping bridge. | 1 |
| Metamodel admin | Data quality & flags | Default selection does not change field definitions or scores. | 1 |
| Metamodel admin | PPM / Initiatives | PPM field mapping is independent. | 1 |
| Metamodel admin | Costs | Cost field keys and visibility are independent. | 1 |
| Metamodel admin | Catalogues & principles | The mapping editor has no catalogue writes. | 1 |
| Metamodel admin | Stakeholders | Stakeholder role definitions are independent. | 1 |
| Metamodel admin | Org chart & cones | Current read scope is authoritative at create time. | 1 |
| Metamodel admin | Extensions | Extension-contributed subtypes use the same exact-key rule where mapped. | 1 |
| Data quality & flags | Metamodel admin | Existing field weights do not consume Enterprise Object defaults. | 1 |
| PPM / Initiatives | Reports | Reusing the report shell does not change portfolio reports. | 2–3 |
| BPM | Metamodel admin | BPM relation creation continues to use metamodel keys. | 1 |
| BPM | Reports | Process-map notation stays independent. | 2–3 |
| Value chain | Reports | Value-chain views keep their existing renderer. | 2–3 |
| ArchiMate | Diagrams | Create a native row with a viewpoint and Exchange XML. | 4–5 |
| ArchiMate | Metamodel admin | Resolve eligible mappings and administrator defaults; persist the resulting type. | 1 |
| Data Modeller | ArchiMate | Shared shortcuts and downloads retain their contracts. | 4–5 |
| Diagrams | ArchiMate | Validate the Exchange model and reopen it in the native editor. | 4–5 |
| Diagrams | Web portals | Creation opens a private editable diagram; existing publication rules apply separately. | 4–5 |
| Reports | Licensing | No licensing query or rendering changes. | 2–3 |
| Reports | EOL | Reuse the host's existing lifecycle data. | 2–3 |
| Reports | Value chain | Value-chain export is separate from the LDV. | 2–3 |
| Reports | Dashboards | Saved report/dashboard references continue to open the report. | 2–3 |
| Reports | Web portals | No change to public filters or portal access. | 2–3 |
| Reports | ADR & SoAW | Existing report references stay valid. | 2–3 |
| Reports | Diagrams | Add the native action alongside standard creation. | 3–5 |
| Reports | Data quality & flags | Notation does not recalculate quality flags. | 2–3 |
| ADR & SoAW | Diagrams | The new diagram uses the existing artifact identity. | 4–5 |
| TurboLens & Compliance | Metamodel admin | Compliance settings do not consume these defaults. | 1 |
| TurboLens & Compliance | Reports | Its scenario host does not opt into native creation. | 2–3 |
| Custom locales | Metamodel admin | Use localized labels and stable keys for mappings. | 1, 6 |
| Extensions | Diagrams | Existing diagram gateway continues to serve its documented kinds and permissions. | 4–5 |
| Reports | ArchiMate (new) | Render scoped inventory as native symbols and create an editable snapshot. | 2–5 |
| Settings / module flags | ArchiMate, Reports | Honor the ArchiMate module switch and independent native create permissions. | 3–5 |
| Workspace transfer | Metamodel admin, ArchiMate, Diagrams | Existing bundles omit the registry, mappings and viewpoints. Keep preferences instance-local with these records; importing a bundle preserves destination preferences. | 1, 4 |
| MCP server | ArchiMate, Diagrams | Existing native tools keep working; diagram-local choices live in Exchange XML. | 1, 4 |
| Excel import/export | Reports, Metamodel admin | A report worksheet does not serialize a native diagram or set mapping defaults. | 2–3 |
| REST / OpenAPI / OData | Metamodel admin, Diagrams | Update schemas and regenerate OpenAPI for affected contracts. Existing saved-view OData is independent. | 6 |
| Audit / rollback | Metamodel admin, Diagrams | Record default changes using existing metamodel audit conventions and create the native diagram using the existing creation audit/rollback path. | 1, 4 |
| Live updates | Reports, Diagrams | Use normal query refresh; future inventory edits do not rewrite an existing diagram. | 3–5 |
| Custom locales & i18n | Reports, ArchiMate, Diagrams | Translate control names, states, errors and accessible descriptions; resolve metamodel labels by key. | 6 |
| Deploy | ArchiMate | New metamodel storage needs an Alembic migration and workspace compatibility checks. Use existing runtime components. | 1, 4 |
| User manual | Reports, Metamodel admin, ArchiMate | Document the two actions, fallback, exception choices and required permissions. | 6 |
| Demo data | Cards, ArchiMate | Exercise mappings with fixtures; existing installs gain no arbitrary default. | 6 |
| Platform migration | Cards, Diagrams | Third-party inventory import keeps its existing scope. | 6 |

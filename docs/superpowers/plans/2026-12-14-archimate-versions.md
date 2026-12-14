# ArchiMate versions · PR 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Keep the native diagram's language version independent of the admin's selection and preserve every existing 3.2 diagram and mapping.

**Architecture:** Store an immutable profile on the diagram row. Resolve missing legacy input at the boundary. Share a controlled version selector across local forms. Mount only the active 3.2 catalogue, leaving both registries and the Exchange document intact.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy, Alembic, PostgreSQL, React, TypeScript, MUI, Vitest, pytest, Playwright. No new dependencies.

**Spec:** [Approved PR 1 design](../specs/2026-12-14-archimate-versions-design.md) · [Interactive mockups](../specs/2026-12-14-archimate-versions-design-assets/index.html). Approval on 14 December 2026 resolves the review question. **4.0 is a local empty preview in administration and disabled in creation. The catalogue belongs to PR 2.** This plan awaits review and owner confirmation.

## Global Constraints

- Use `feat/archimate-versions` in its dedicated worktree. The baseline is fork `7b149fb9f`, design `3db8907dd` and upstream `46e49c879`. Follow the [Step 0 comparison](../specs/2026-12-14-archimate-versions-design.md#step-0--what-transfers-from-upstream). Inspect the pinned files with `git show 46e49c879:frontend/src/features/diagrams/CreateDiagramDialog.test.tsx` and the paths in that table. Port behaviours and tests into the existing fork files. Leave upstream’s 186 migration, scalar mappings, DrawIO notation and icon generator upstream.
- `archimate_version` is a string. Only `"3.2"` can be written. Omission is compatible. Never infer the profile from Exchange 3.1, the selected tab or an example. No global setting, new endpoint, access grant, second catalogue, new mapping columns, reversal of relations, conversion or backfill of preferences. Existing 3.2 digests, receipt ownership, relation direction and Access remain intact.
- Use the existing module, admin, layer, linked-card and visibility checks. No change to public, extension, event, MCP or Sync payload contracts. No per-row queries. No new 4.0 calls, keys, views or writes on page load. Preserve the existing stale-write checks and unrelated form input.
- Read [feature map `3](../../../.claude/rules/feature-map.md) and its rules under `.claude/rules/`. T1–T3 use `workspace-transfer.md`, `api-contracts.md`, `archimate.md`, `diagrams.md`, `card-read-scope.md`, `public-access.md`, `settings-and-seed.md` and `mcp-server.md`. T4–T7 also use `i18n-locales.md`, `custom-locales.md`, `relations.md`, `frontend-grids.md`, `cost-fiscal-year.md`, `card-flags-eol.md`, `cost-items.md`, `licensing-items.md`, `ppm.md`, `risk-register.md` and `turbolens-grc.md` for host boundaries. T8 uses `docs.md` and `testing-ci.md`. No protected rule changes without specific approval.
- Keep the existing design system and [UI approval rules](../../../frontend/UI_GUIDELINES.md#11-when-a-ui-change-needs-approval). M1–M7 link the same assets throughout. Level 3 approval of these surfaces precedes implementation. Real captures and acceptance precede simplification.

## Review Focus

1. A bundle missing the new column must still import exactly once. A different profile or destination after preview must fail atomically (T1).
2. A submission created before upgrade must replay with explicit 3.2 without duplicating a diagram or publishing twice (T2).
3. An immutable PATCH or misplaced 4.0 must give the correct error without disclosing hidden records or writing other fields (T2–T3).
4. A late response or child selection must never replace a parent's choice or save a hidden shape (T4–T5).
5. A user with manage alone, a filtered reader and an admin changing domains each keep the existing rights and viewpoint selection for their entry point (T2, T3, T6, T7).

---

## Execution conventions and file map

`backend-dev` owns T1–T3, `frontend-dev` T4–T7, `e2e-tester` and `docs-keeper` T8 with `translator` for translations. The calling session owns Git. Run in order. Each task below defines its production files before the steps. `B` means `backend/app/`, `F` means `frontend/src/`, `A` means `frontend/src/features/admin/metamodel/`. Tests are explicit in each command. A new named test goes in the first listed file for that area unless specified. Test assertions use the local fixture result names.

Use Git Bash from the worktree root on Windows and the repository venv. Run each command separately. The first run of the focused command must fail on the new assertion, never because a dependency is missing. Repeat after the change until green. `./scripts/test.sh --serial` starts a disposable test DB. Use only this worktree's isolated runners. No local mutation runs. Run the file hooks or the [SETUP examples](../../../SETUP.md) for all changed Python and TypeScript files. Resolve new warnings. Before every commit run `(cd backend && ruff format . && ruff check .)` and `git diff --check`. Stage only that task's paths, check the staged diff and commit with the message shown. Review the committed task against its tests and spec before continuing. T8 is the combined release check.

### Task 1 · Persist the profile and preserve workspace transfer

**Files** — Create `backend/alembic/versions/225_archimate_version.py` and `backend/tests/services/test_archimate_version_migration.py`. Modify `B/models/diagram.py`, `B/services/diagram_creation.py` and `B/services/workspace_io/native.py`. Verify `sections.py` and `applier.py` in that package. Inspect `seed.py`, `seed_demo_extras.py` and `extensions/bridges.py` under `B/services/` for non-native defaults. Update native test factories that insert rows directly.

**Interfaces** — Add `Diagram.archimate_version: Mapped[str | None]` and `transfer_version(row: dict) -> str | None` in `native.py`. Keep `persist_diagram`'s signature. It sets the currently writable version by kind for both creation paths.

- [ ] Write `test_only_native_rows_get_32`. On a disposable database at revision 224 include a native diagram without a viewpoint, DrawIO and another existing kind. Assert `versions == ["3.2", None, None]` in fixture order, `before == after` for XML, timestamps, links, mapping preferences and digests, and failed inserts for native NULL, native 4.0 and non-native 3.2. Verify downgrade, re-upgrade and fresh model agreement. Reuse upstream `test_alembic_186_archimate_mapping.py` preservation cases.
- [ ] In `test_workspace_io_native_review.py` add `test_profile_preflight_and_apply`. Assert `transfer_version({"kind": "archimate"}) == "3.2"` and the same for blank and explicit 3.2. Test round trip after clearing inventory, native 4.0, unknown, non-native nonblank, incompatible destination, changed destination after preview and content-pack rejection via `test_extension_content_pack.py` on `preview_content` and `apply_content`. Assert `after_failure == before` for diagram data, local defaults, links and publications.
- [ ] Run `./scripts/test.sh --serial tests/services/test_archimate_version_migration.py tests/services/test_workspace_io_native_review.py tests/services/test_workspace_io_roundtrip.py tests/services/test_extension_content_pack.py` and confirm red.
- [ ] Verify `(cd backend && alembic heads)` reports 224 as the only head. If advanced, choose the next free revision over the actual head and update the test. Add a nullable string without server default, backfill only native rows using an Alembic table expression with no timestamp on-update handler, then add `ck_diagrams_archimate_version` to migration and model. Require native IS NOT NULL and equal to 3.2, otherwise NULL. Downgrade drops just constraint and column. Fix direct native fixture inserts explicitly, never relax the check.
- [ ] In `configuration_errors` validate every Diagrams row, including non-native cells, before skipping unrelated kinds. Apply the same normalization in `_native_values`. Check the locked destination profile before changes and preserve `check_preview`. Confirm `_prepare_native_transfer` and content packs perform the same validation on preview and apply. Export through scalar introspection. Keep bundle major, local receipts and link remapping unchanged.
- [ ] Repeat the focused command and verify one new Alembic head. Commit `feat(archimate): preserve native diagram version on upgrade and transfer`.

### Task 2 · Native creation, reads, immutable saves and retries

**Files** — Create `B/schemas/archimate_version.py` and `backend/tests/api/test_archimate_version.py`. Modify `B/schemas/{diagrams,archimate_ldv}.py`, `B/api/v1/{diagrams,archimate}.py` and `B/services/archimate/ldv_creation.py`. Check `filtered_view.py`, `sync_revision.py`, `sync_preview.py`, `sync_apply.py` and `sync_save.py` in that service package.

**Interfaces** — Consume T1. In the new module define `require_version(value: object, *, supplied: bool) -> Literal["3.2"]`, `version_query(request: Request, archimate_version: str = "3.2") -> Literal["3.2"]` and `stored_version(diagram: Diagram) -> Literal["3.2"]`. Missing input resolves to 3.2. Invalid stored native profiles stop reads and writes with 409 `archimate_version_unavailable`. Use `DiagramCreate` from `schemas/diagrams.py` with its old import preserved, `DiagramUpdate`, `LdvDiagramCreate` and `LdvDiagramCreated`.

- [ ] Write `test_native_profile_contract`. Compare omitted and explicit 3.2 including dry runs. Assert `body["archimate_version"] == "3.2"` on authenticated native rows, create receipt, full and filtered reads and update. Assert `"archimate_version" not in public_body` and the same for DrawIO, events and Sync. Filtered users still receive only their projection. Check legacy null viewpoint reads and no additional query per row.
- [ ] Add `test_version_error_order`. With otherwise valid payloads assert `(status, detail) == (422, "archimate_version_immutable")` for a native top-level PATCH even null or 4.0. Assert `"archimate_version_invalid"` for wrong location, repeated query, conflicting carriers, null, empty string, number, boolean, unknown, native `data.archimate_version` or DrawIO top-level. Only a single properly placed 4.0 gives `"archimate_version_unavailable"`. Verify missing authentication, lost permissions, module off and hidden resources retain 401/403/404 as applicable. Assert no changed row, event, audit entry or receipt.
- [ ] In `test_archimate_ldv_retry.py` write `test_legacy_profile_retry` using a pre-change request and original digest. Assert `explicit.id == replay.id`, `event_count == 1` and `changed_name.status_code == 409`. Exercise 4.0 with a known UUID, actor mismatch and access lost after preparation. In `test_archimate_sync.py` check unchanged digest, stale write denial, hidden links and XML import/export. Verify manage-only ordinary creation including dry run and LDV denial.
- [ ] Run `./scripts/test.sh --serial tests/api/test_archimate_version.py tests/api/test_diagrams_archimate_kind.py tests/api/test_archimate_filtered_view.py tests/api/test_archimate_ldv_creation.py tests/api/test_archimate_ldv_retry.py tests/api/test_archimate_sync.py tests/services/test_archimate_sync_revision.py` and confirm red.
- [ ] Preserve key presence before Pydantic can drop misplaced fields. Use `model_fields_set` for omitted body values, `request.query_params.getlist` for duplicates and typed schema fields with version-specific errors for malformed input. Use a schema-level pre-validator to retain explicit null, invalid and misplaced markers until authorization without allowing these markers into persistence or fingerprints. Keep unrelated validation and DrawIO data semantics. Enforce existing authentication and concealment first for resource-dependent errors, then immutable, invalid, unavailable in order. Check the module, ordinary viewpoint manage, LDV view and manage, linked visibility and existing reauthorization. Validate before persistence or receipt lookup, including preview.
- [ ] Add top-level metadata to the native branches only, including successful creation and dry-run previews, full and filtered lists/details, ordinary save responses and LDV initial/replay responses. Leave public data and Sync results unchanged. Guard stored profiles before native loading, saving and Sync preparation, apply and replay. Do not change XML, `data` or digests.
- [ ] In `submission_fingerprint` use `body.model_dump(mode="json", exclude={"archimate_version"})` for supported 3.2 only. Preserve current sorted compact JSON and hashing. Do not remove any other default. Repeat the command until green. Run `python scripts/dump_openapi.py` and include the generated contract in this commit. Commit `feat(archimate): validate native versions and preserve legacy retries`.

### Task 3 · Versioned mapping, viewpoint and discovery requests

**Files** — Modify `B/api/v1/{metamodel,diagrams,archimate}.py` and `B/schemas/metamodel_type.py`. Add `B/schemas/archimate_catalogue.py` for the affected legacy JSON bodies. Create `backend/tests/api/test_archimate_catalogue_version.py`. Regenerate `docs/api/openapi.json`.

**Interfaces** — Consume T2 `version_query` and `require_version`. Extend `ArchimateShapeChoice` with optional-on-input string `archimate_version` defaulting to `"3.2"` only when omitted. Preserve the existing choice's required nullable keys and absent-choice semantics.

- [ ] Write `test_catalogue_profile_matrix`. For each existing method on `/metamodel/{enterprise-objects,viewpoints,archimate-ldv}` and children, `/diagrams/viewpoints-for-tab` and children and `/archimate/dependency-view/viewpoints` compare omitted and explicit 3.2 on equivalent fixtures. Test 4.0 including DELETE, example upload, duplicate query keys, misplaced body, revoked admin rights and disabled module. Assert `(response.status_code, detail) == (422, "archimate_version_unavailable")` on authorized correctly placed 4.0 and zero side effects. Include a viewpoint whose configured domains differ from allowed-object layers. Assert the scoped picker keeps using the latter and the gallery its configured domains.
- [ ] Write `test_choice_rejects_whole_type_write` on type POST and PATCH. With 4.0 nested, no type, label, colour or mapping changes. Assert `current == original`. Exercise omitted choice, explicit clear, top-level misuse, same-as-parent, stale expected ID and normal unrelated metadata with module off. Adapt upstream `test_metamodel.py` invalid and clear cases while retaining multiple Enterprise Objects.
- [ ] Run `./scripts/test.sh --serial tests/api/test_archimate_catalogue_version.py tests/api/test_metamodel_shape_palette.py tests/api/test_metamodel_archimate.py tests/api/test_enterprise_objects_api.py tests/api/test_archimate_viewpoints_api.py tests/api/test_archimate_viewpoint_picker_api.py tests/api/test_archimate_viewpoint_examples_api.py` and confirm red.
- [ ] Define `EnterpriseObjectCreate`, `EnterpriseObjectPatch`, `CardMappingCreate`, `ViewpointCreate`, `ViewpointPatch`, `ViewpointObjectCreate` and `ViewpointExampleCreate` from the exact seven existing command shapes, preserving current absent/null handling, ignored extras and existing business validation. Validate misplaced versions without accepting them as metadata. Use `model_dump(exclude_unset=True)` on validated commands. Apply the shared query contract only to listed routes. Keep authenticated non-admin reads and existing legacy omission behaviour. Preserve unrelated URL parameters and JSON example uploads. For type writes accept a version only inside the choice. Validate before mutating, exclude command fields from type metadata, preserve module gating and existing 409 responses. Keep scopes, defaults, palette and seed data at 3.2.
- [ ] Repeat tests. Run `python scripts/dump_openapi.py` using the backend venv. Inspect native inputs, typed receipts, response variants and all three error details. Document conditional fields on dict responses through route metadata without stripping existing keys. Regenerate twice and verify stable output. Commit `feat(archimate): scope metamodel commands and discovery to 3.2`.

### Task 4 · Card Types and the shared selector

**Mockups** — M1 [type](../specs/2026-12-14-archimate-versions-design-assets/type.png) · [preview](../specs/2026-12-14-archimate-versions-design-assets/type-4.png) · M2 [subtype](../specs/2026-12-14-archimate-versions-design-assets/subtype.png) · [inherited preview](../specs/2026-12-14-archimate-versions-design-assets/subtype-4.png) · [mobile](../specs/2026-12-14-archimate-versions-design-assets/subtype-mobile.png).

**Files** — Create `F/features/archimate/ArchimateVersionSelect.tsx` and sibling test. Modify `F/types/index.ts`, `F/api/enterpriseObjects.ts`, `F/hooks/{useArchimateShapeForm,useEnterpriseObjectRegistry,useArchimateLdvScopes}.ts`, `F/features/admin/MetamodelAdmin.tsx`, `A/{TypeDetailDrawer,ArchimateShapeField}.tsx` and `F/i18n/locales/en/archimate.json`.

**Interfaces** — Consume T3. Export `type ArchimateVersion = "3.2" | "4.0"` and `type NativeVersion = "3.2"` in the types file. Add `archimate_version?: NativeVersion` to `ArchimateShapeChoice`. Export `ArchimateVersionSelect({ value, mode, busy, onChange }: { value: ArchimateVersion; mode: "admin" | "create"; busy: boolean; onChange: (next: ArchimateVersion) => void }): ReactElement` and `ArchimateCatalogPending({ onReturn }: { onReturn: () => void }): ReactElement` in the new file. Export `useArchimateShapeForm(typeKey: string, subtypeKey: string | null, active: boolean, version: ArchimateVersion = "3.2")` retaining the return fields plus `dirty: boolean`. Expose one reusable `useArchimateVersion(initial: ArchimateVersion)` in `F/hooks/useArchimateVersion.tsx` returning `{ version, requestVersion, confirmation }`, where `requestVersion(next: ArchimateVersion, dirty: boolean, busy: boolean, discard: () => void): void` and `confirmation: ReactNode`. Instantiate per form session before the shape hook. Pass the current shape state and reset callback only when requesting a change. Use the same confirmation behaviour in T5.

- [ ] Write `it("separates availability from selection")`. Assert `expect(option32).toHaveAttribute("aria-pressed", "true")`, keyboard focus, exclusive toggle, no deselection, visible reason in create mode, disabled 4.0 and locked pending navigation. Use real MUI roles and visible names.
- [ ] In `TypeDetailDrawer.test.tsx` and `MetamodelAdmin.test.tsx` cover new type, header, add row, subtype chip versus rename pencil, extensions, parent→child 4.0 then child 3.2 and reverse. Assert `expect(body).not.toHaveProperty("archimate_shape_choice")` on metadata-only save in preview. Check dirty cancel, discard keeping labels, failed save, stale retry, no action when module or permission is lost. In the hook and adapter tests resolve a delayed read after switching, account change and close. Expect no stale option, hidden save or background 4.0 fetch.
- [ ] Run `(cd frontend && npm run test:run -- src/features/archimate/ArchimateVersionSelect.test.tsx src/features/admin/MetamodelAdmin.test.tsx src/features/admin/metamodel/TypeDetailDrawer.test.tsx src/hooks/useArchimateShapeForm.test.tsx src/hooks/useArchimateLdvScopes.test.tsx src/api/enterpriseObjects.test.ts)` and confirm red.
- [ ] Build the MUI selector with persistent **ArchiMate version**, keyboard focus and the exact localized spec copy. Use static translation keys for the empty state, return action, disabled reason, three errors, confirmation and read-only version. Preserve existing i18n namespaces. **Keep editing** is the default. **Discard and switch** resets only the affected ArchiMate draft. Lock during save, example load or an additional modal. Close resets session.
- [ ] Reuse the upstream picker locations and accessible add-row labels. Mount the field for eligible admins only. Start each form at 3.2 except a nested child seeded from its parent at open. Keep the parent independent. Expose the dirty draft before change, including pending clears. Scope registry and LDV reads by identity, filters and active 3.2. Ignore old responses and revalidate on return. Unmount or disable shape reads in 4.0. Preserve subtype precedence and explicit same-as-parent. Send the nested 3.2 only on an actual choice. Add the query on enterprise object, mapping and LDV scope/default calls, preserving existing options.
- [ ] Repeat tests and commit `feat(archimate): select the profile in card type and subtype forms`.

### Task 5 · Studio catalogue isolation

**Mockups** — M3 [mapping](../specs/2026-12-14-archimate-versions-design-assets/mapping.png) · [4.0](../specs/2026-12-14-archimate-versions-design-assets/mapping-4.png) · M4 [viewpoints](../specs/2026-12-14-archimate-versions-design-assets/viewpoints.png) · [4.0](../specs/2026-12-14-archimate-versions-design-assets/catalog-4.png) · [mobile](../specs/2026-12-14-archimate-versions-design-assets/catalog-4-mobile.png).

**Files** — `A/{ArchitectureStudioTab,CardMappingTabContent,ViewpointCatalogTabContent}.tsx`, `F/api/archimateViewpoints.ts` and paired tests plus `A/ArchimateSharedMapping.test.tsx`.

**Interfaces** — Consume T4 control, pending panel and confirmation. Keep `ArchitectureStudioTab({ types }: Props)`. Pass the selector as `versionControl: ReactNode` to the active 3.2 toolbar. Each active panel reports `onEditStateChange(state: { dirty: boolean; busy: boolean }): void` to its parent. Discard resets the ArchiMate panel by unmounting only after confirmation.

- [ ] Write `it("keeps the profile across Studio tabs but not after exit")`. Assert `expect(screen.queryByRole("table")).not.toBeInTheDocument()` in preview and unchanged request count. Exercise no counts, actions, examples, mapping link or Relations tab. Cancel/confirm mapping, viewpoint and example edits, lock while saving/uploading, handle a stale response or failed 3.2 read with localized Retry. Verify shared All and subtype edits in both directions, ambiguous/automatic/inherited/explicit/cleared choices, 409 recovery, All colour source and permission loss.
- [ ] Run `(cd frontend && npm run test:run -- src/features/admin/metamodel/ArchitectureStudioTab.test.tsx src/features/admin/metamodel/CardMappingTabContent.test.tsx src/features/admin/metamodel/ViewpointCatalogTabContent.test.tsx src/features/admin/metamodel/ArchimateSharedMapping.test.tsx src/api/archimateViewpoints.test.ts)` and confirm red.
- [ ] Keep local state above both tabs. At 4.0 render only the tabs, selector and pending panel. Revalidate active reads on return. Manage mappings starts in 3.2. Add `archimate_version=3.2` to viewpoint requests including attachments and deletes, retaining hidden filters and URL encoding. Keep non-Archimate type settings and the palette separate.
- [ ] Repeat tests and commit `feat(archimate): isolate the Studio version preview`.

### Task 6 · Gallery, layer pages, EA Delivery and Studio creation

**Mockup** — M5 [choose version before viewpoint](../specs/2026-12-14-archimate-versions-design-assets/create.png). The native-only Studio dialog omits the kind toggle.

**Files** — `F/api/diagrams.ts`, `F/features/diagrams/{CreateDiagramDialog,ArchimateViewpointPicker}.tsx` and `F/features/archimate/ArchimateSandboxPage.tsx` plus the tests below.

**Interfaces** — Consume T2–T5. Extend `DiagramCreateBody` and `DiagramCreated` with `archimate_version?: NativeVersion`. Preserve `createDiagram(body: DiagramCreateBody): Promise<DiagramCreated>` and existing picker callbacks. Append the 3.2 query in `listViewpointsForTab`, `getSuggestedCards` and `getViewpointExampleXml`. Preserve the null-tab catalogue fallback through T5.

- [ ] Adapt pinned upstream dialog name retention and reopen tests as `it("sends a native profile only while ArchiMate is selected")`. Assert `expect(nativeBody.archimate_version).toBe("3.2")` and `expect(drawioBody).not.toHaveProperty("archimate_version")`. Verify blocked option, no example calls for 4.0, name fallback versus required Studio name, zero suggestions, selected eligible cards, hidden viewpoint, failed example then retry, double submission, closing while pending, EA Delivery navigation and divergent domains/layers.
- [ ] Run `(cd frontend && npm run test:run -- src/features/diagrams/CreateDiagramDialog.test.tsx src/features/diagrams/ArchimateViewpointPicker.test.tsx src/features/diagrams/DiagramsPage.test.tsx src/features/archimate/ArchimateSandboxPage.test.tsx src/features/reports/EaDeliveryReport.test.tsx src/api/diagrams.test.ts)` and confirm red.
- [ ] Show the locked selector before the viewpoint only in authorized native forms. Localize **Creating 4.0 diagrams requires the 4.0 editor.** Switching to DrawIO clears native pending state and retains the typed name. Send 3.2 from both native submit handlers, including the direct Studio POST. Keep the contextual linked-card picker, tile as submit action and navigation. Ignore callbacks from superseded requests. Reset to 3.2 on reopen.
- [ ] Repeat tests and commit `feat(archimate): include the native profile in diagram creation`.

### Task 7 · Dependency creation and read-only version display

**Mockups** — M6 [report and card](../specs/2026-12-14-archimate-versions-design-assets/dependencies.png) · [mobile](../specs/2026-12-14-archimate-versions-design-assets/dependencies-mobile.png) · M7 [reopened editor](../specs/2026-12-14-archimate-versions-design-assets/reopen.png).

**Files** — `F/types/index.ts`, `F/api/diagrams.ts`, `F/features/reports/{LayeredDependencyView,LdvArchimateCreateDialog}.tsx` and `F/features/archimate/ArchimateModeler.tsx`. Keep `FilteredArchimateView.tsx` projection-only.

**Interfaces** — Consume T2, T4 and T6. Add `archimate_version: NativeVersion` to native full/filtered details and `ArchimateLdvCreateBody`, optional on mixed `DiagramSummary`. Return `Promise<{ id: string; kind: "archimate"; archimate_version: NativeVersion }>` from `createArchimateDependencyDiagram(body: ArchimateLdvCreateBody)`. Preserve `onCreated(id: string): void`. Update typed fixtures.

- [ ] Write `it("freezes the native profile with the reviewed graph")`. Assert `expect(retryBody).toEqual(initialBody)` including profile 3.2 and submission UUID. Cover detailed report and card hosts, both notations, aggregate denial, geometry, individual relations, excluded nodes, acknowledged warnings, stale review, permission loss and disabled control. Reuse upstream `LdvNotationSelect.test.tsx` and `ldvDiagramExport.test.ts` semantics in existing fork hosts without versioning DrawIO.
- [ ] In `ArchimateModeler.test.tsx` add `it("labels only the authorized native response")`. Assert `expect(await screen.findByText("ArchiMate 3.2")).toBeVisible()` for an existing and a fresh diagram, including filtered mode. Verify the restricted title, no real name, hidden IDs, XML or write tools in filtered state. An unsupported response must show a localized error and never initialize the 3.2 engine. Test access downgrade, switch of ID and failed refresh.
- [ ] Run `(cd frontend && npm run test:run -- src/features/reports/LdvArchimateCreateDialog.test.tsx src/features/reports/LayeredDependencyView.test.tsx src/features/archimate/ArchimateModeler.test.tsx src/features/archimate/FilteredArchimateView.test.tsx src/api/diagrams.test.ts)` and confirm red.
- [ ] In the existing LDV query retain its enable predicate and add the version parameter. Insert the locked creator control before viewpoint. Include `"3.2"` once when freezing the submission. Preserve host graph, retry and permissions. Never write the version into a PATCH, local storage, XML, Sync or the export.
- [ ] Carry the validated response profile into both successful editor load states and render a static label in each `DiagramEditorHeader`. On stale/error states remove the previous label with its data. Preserve restricted projection and generic title. Repeat tests and commit `feat(archimate): retain the profile from dependencies through reopen`.

### Task 8 · Prove the journeys, publish the manual and verify release readiness

**Evidence** — [M1–M7 interactive study](../specs/2026-12-14-archimate-versions-design-assets/index.html), all desktop and mobile captures in T4–T7 and the [design's acceptance matrix](../specs/2026-12-14-archimate-versions-design.md#evidence-required-before-release).

**Files** — Extend `frontend/e2e/{archimate-metamodel-shapes,archimate-editor,dependency-view}.spec.ts`. Keep `frontend/e2e/archimate-sync.spec.ts` as a regression. Update `docs/admin/metamodel.md`, `docs/guide/{archimate,diagrams}.md`, `scripts/screenshots/pages.ts`, affected manual images, locale siblings, `VERSION` and `CHANGELOG.md`.

**Interfaces** — Use T1–T7 as delivered. No new application interfaces. Adapt the upstream `frontend/e2e/diagram-archimate.spec.ts` choose/create/reopen flow to native API responses and editor state. Keep its DrawIO assertions for the future upstream sync.

- [ ] In the metamodel spec add `test("3.2 preferences survive the 4.0 preview")`. Verify an All and a subtype edit round trip in both directions, creation and editing of types and subtypes, dirty confirmation and recovery, and no 4.0 traffic. Assert `expect(version4Requests).toHaveLength(0)` after interaction. In the editor and dependency specs add `test("creates and reopens a native 3.2 diagram")`. Use isolated synthetic data, validate `expect(created.archimate_version).toBe("3.2")` and the visible label after reload. Cover all creators, blocked choice, errors, filtered user and DrawIO regression. Assert outcomes after rendering, never only requests.
- [ ] Document current limitations, diagram versus file version, scope inheritance, legacy records and availability in English. Register and capture affected real manual screenshots via `./scripts/docs/docker-docs.sh capture --only archimate_` and the affected diagram IDs in `pages.ts`. Never use design PNGs as evidence of shipped behaviour. Run `/translate` for UI and manual in ar, da, de, es, fr, it, pt, ru and zh. Run `./scripts/docs/docker-docs.sh all` before the combined tests. Require strict build and registered images with no broken links.
- [ ] Run affected tests in sequence against the final diff, including guard checks. Use `./scripts/test.sh --serial tests/services/test_api_conventions_guard.py tests/services/test_route_auth_guard.py tests/services/test_permission_keys_guard.py tests/services/test_card_read_scope_guard.py tests/services/test_no_raw_sql_guard.py tests/services/test_archimate_sync_migration.py tests/services/test_archimate_viewpoint_seed.py`. In the backend venv run `(cd backend && pip install -e ".[dev]" --upgrade --upgrade-strategy eager && python -m mypy app/)`. Require no errors. Re-run `python scripts/dump_openapi.py` and `git diff --exit-code -- docs/api/openapi.json`. Verify the legacy MCP shape against `mcp-server/tests/test_archimate_tools.py` and the backend omission and dry-run tests. No MCP product change.
- [ ] Run `(cd frontend && npm run test:run -- src/i18n/archimateKeys.test.ts src/i18n/translationKeys.test.ts src/i18n/i18n.test.ts src/i18n/customLocales.test.ts)` then `(cd frontend && npm run lint && npm run lint:biome && npm run build)`. Require clean checks, no missing keys. For asynchronous test changes run `npm run test:race -- <changed-test-file>` from `frontend/` using the affected test paths, one at a time.
- [ ] Run `./scripts/e2e/docker-e2e.sh all e2e/archimate-metamodel-shapes.spec.ts e2e/archimate-editor.spec.ts e2e/dependency-view.spec.ts e2e/archimate-sync.spec.ts`. Use the printed loopback address and project. Require all applicable cases green. Capture successful M1–M7 flows, filtered mode, unavailable states, cancellation and retry at 1600 × 1000 and 390 × 844, with keyboard, long translations and RTL. Check focus, wrapping and absence of overflow. Compare previous pages, approved mockups and actual pages together. Report gaps, fix and recheck affected states. Obtain owner acceptance or explicit waiver before simplification.
- [ ] For this feature bump only root `VERSION` once from 2.245.0 to 2.246.0 if baseline unchanged. Use the next minor of the actual base otherwise. Add a dated Added entry in `CHANGELOG.md` explaining the profile and preview. Commit `test(archimate): cover profile journeys and document availability`.
- [ ] On green results follow the [project PR sequence](../../../AGENTS.md). Use fresh `code-simplifier`, rerun affected tests, `code-reviewer` including one Ponytail pass, then independent `security-reviewer`. Resolve findings including Minor and retest. Check migration-triggered project requirements and flag any unperformed checks before PR. No isolated VAPT run under the owner's standing instruction. Ask about learnings before PR. Keep push, PR and CI outside this planning step. Report applicable CI mutation scores and survivors in chat when available. Never reduce a guard.

## Feature map coverage

[Capability relationships](../../../.claude/rules/feature-map.md) at the pinned base. Primary changes are 3, 16 and 18. Include hosts 2 and 21 and compatibility surfaces 36, 39, 40, 43 and 45 conservatively. Row order and direction follow §2a, including its grouped card row. The additional platform rows cover §2b. Task references also assign responsibility for unchanged boundaries.

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| 2 Card page | 13 BPM | BPMN process tabs keep their current model. | T7 |
| 2 Card page | 12 PPM / Initiatives | Initiative finances never read the diagram profile. | T7 |
| 2 Card page | 23 ADR & SoAW | Standing and mentions are independent of diagrams. | T7 |
| 2 Card page | 24 Risk Register | No change to risk links. | T7 |
| 2 Card page | 25 TurboLens & Compliance | Findings retain their current visibility. | T7 |
| 2 Card page | 21 Reports | Use the same native version and review dialog in both LDV hosts. | T7 |
| 2 Card page | 10 Costs | No cost fields move into a diagram. | T7 |
| 2 Card page | 11 Licensing | License sections retain their access check. | T7 |
| 2 Card page | 26 EOL | No product lifecycle edits. | T7 |
| 2 Card page | 8 Data quality & flags | No changes to card scoring inputs. | T7 |
| 2 Card page | 27 Calculations | No calculated field depends on the profile. | T7 |
| 2 Card page | 30 Live updates | Keep existing subscriptions and refresh events. | T7 |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Resources still open the saved diagram by ID. No new links or hidden IDs in any tab. | T7 |
| 2 Card page | 42 Extensions | Extension tabs and header slots are unchanged. | T7 |
| 3 Metamodel admin | 16 ArchiMate | Share the 3.2 preference between the type or subtype and the mapping editor. | T3–T5 |
| 3 Metamodel admin | 8 Data quality & flags | Switching a version never saves a type or recomputes scores. | T4 |
| 3 Metamodel admin | 21 Reports | Leave filter visibility and report fields alone. | T4 |
| 3 Metamodel admin | 12 PPM / Initiatives | The selector is outside the PPM field schema. | T4 |
| 3 Metamodel admin | 32 Web portals | Portal filter defaults stay unchanged. | T4 |
| 3 Metamodel admin | 10 Costs | No cost-bearing field changes. | T4 |
| 3 Metamodel admin | 15 Catalogues & principles | No regulation or principle changes. | T4 |
| 3 Metamodel admin | 5 Stakeholders | No role changes. | T4 |
| 3 Metamodel admin | 6 Org chart & cones | Visibility cones stay independent of the catalogue. | T4 |
| 3 Metamodel admin | 42 Extensions | Keep extension-owned type and subtype protections. | T4 |
| 8 Data quality & flags | 3 Metamodel admin | No field weight or scoring changes. | T4 |
| 10 Costs | 2 Card page | Cost side panels keep the standard card context. | T7 |
| 10 Costs | 36 Workspace transfer | Archive size limits remain in force. | T1 |
| 12 PPM / Initiatives | 2 Card page | Initiative pages keep their card context. | T7 |
| 12 PPM / Initiatives | 21 Reports | No change to the report shell or PPM filters. | T7 |
| 13 BPM | 3 Metamodel admin | BPM keeps the configured relation keys. | T4 |
| 13 BPM | 21 Reports | No change to the process map. | T7 |
| 14 Value chain | 21 Reports | No value-chain export change. | T7 |
| 16 ArchiMate | 18 Diagrams | Persist and reopen a native profile with its original viewpoint. | T1, T2, T7 |
| 16 ArchiMate | 3 Metamodel admin | Type-wide 3.2 preferences still drive palette colours. | T3–T5 |
| 17 Data Modeller | 16 ArchiMate | No changes to shared shortcuts or download components. | T7 |
| 18 Diagrams | 16 ArchiMate | Guard native creation and preserve Exchange and Sync compatibility. | T2, T6 |
| 18 Diagrams | 32 Web portals | No new publication surface or public metadata. | T2 |
| 21 Reports | 11 Licensing | No change to license filtering. | T7 |
| 21 Reports | 26 EOL | No change to product rollups. | T7 |
| 21 Reports | 14 Value chain | No value-chain API changes. | T7 |
| 21 Reports | 22 Dashboards | No change to KPI snapshots. | T7 |
| 21 Reports | 32 Web portals | Portal stakeholder filtering is unchanged. | T7 |
| 21 Reports | 23 ADR & SoAW | Preserve the EA Delivery creation callback and caller navigation. | T6 |
| 21 Reports | 18 Diagrams | Detailed LDV passes 3.2 for native creation. Keep DrawIO export separate. | T7 |
| 21 Reports | 16 ArchiMate | Reviewed graph, viewpoints and retry identity keep the same profile. | T7 |
| 21 Reports | 8 Data quality & flags | Report quality bands are unchanged. | T7 |
| 23 ADR & SoAW | 18 Diagrams | Decisions still link by diagram ID. | T6 |
| 25 TurboLens & Compliance | 3 Metamodel admin | Compliance regulations do not use preferred shapes. | T4 |
| 25 TurboLens & Compliance | 21 Reports | Shared LDV hosts keep their existing creation permissions. | T7 |
| 30 Live updates | 43 MCP server | No change to token revalidation. | T8 |
| 33 Users & auth | 40 Custom locales | No change to supported user languages. | T8 |
| 40 Custom locales | 3 Metamodel admin | Localize new labels and reasons, keep entity label resolution. | T8 |
| 40 Custom locales | 41 AI features | No changes to AI translation. | T8 |
| 42 Extensions | 36 Workspace transfer | Content packs follow the same import rejection rules. | T1 |
| 42 Extensions | 18 Diagrams | The artifact gateway cannot override the profile or bypass filtering. | T2 |
| 42 Extensions | 43 MCP server | No changes to extension grants or tools. | T8 |
| 34 Module flags | 3, 16, 18, 21 | Suppress new controls when disabled, preserve permission and module enforcement. | T2–T7 |
| 36 Workspace transfer | 16, 18 | Portable diagram profile, local registry and receipts, explicit compatibility tests. | T1 |
| 39 REST / OpenAPI | 3, 16, 18 | Document the version parameter, response and errors in the generated contract. | T2, T3 |
| 43 MCP | 16, 18 | Keep existing 3.2 create and save requests valid. No 4.0 tools. | T8 |
| 35 Audit and 30 live updates | 16, 18 | Browsing emits nothing. Creation emits once. No payload expansion for events. | T2 |
| 45 Manual | 3, 16, 18, 21 | Explain selection versus availability, versions versus formats, and existing diagrams. | T8 |
| 46 Demo data | 16, 18 | Use isolated fixtures for previews. No new production or demo records. | T8 |
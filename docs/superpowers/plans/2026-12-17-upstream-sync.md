# AREA upstream sync implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Integrate the 28 upstream commits up to `44ad51e20` into AREA without losing fork features, history, data, permissions or installed extensions.

**Architecture:** Keep one inventory and version its mapping keys. AREA owns native 3.2 and upstream supplies Draw.io 4.0 notation. Port and test individual changes on the sync branch, then reconcile the pinned upstream tree in one real merge. This is one integration, with separate reviewable commits and one eventual PR.

**Tech Stack:** Python, FastAPI, SQLAlchemy, Alembic, PostgreSQL, React, TypeScript, MUI 6, ECharts, Draw.io 32.7.10, Python MCP, pytest, Vitest and Playwright.

**Spec:** [Approved sync decisions and acceptance cases](../specs/2026-12-15-upstream-sync-archimate-design.md). The owner approved all twelve topics and the mockups. This plan awaits separate approval. Keep the [post-sync epics](../specs/2026-12-15-upstream-sync-archimate-design.md#future-epics-and-follow-up-decisions) out of every task.

## Global Constraints

- Use the existing `sync/upstream-main` worktree only. The main checkout stays on main. The approved specification records the analysis baseline `a14600ebe`. The fork baseline is `e93c13b2c` (2.247.0), integrated into the sync branch by `a1202fc38`. It includes #177 (`ad00dcb55`, semver), #176 (`9f0b43b04`, Vite), #179 (`fc9a269c2`, mypy 2.5 fixes), #178 (`634061750`, nginx) and #180 (`e93c13b2c`, fork cleanup). Pin upstream 2.244.2 at `44ad51e20` and common ancestor `aa91cb150`. No additional upstream commits by implication.
- The fresh simulation against both the fork and integrated sync branch found 206 conflicting paths among 878 incoming paths (203 added, 675 modified). Conflicts comprise 87 docs, 75 frontend, 27 backend, nine rules, two MCP, one screenshot registry, one GitHub issue configuration and four root files. The two dependency manifests still conflict. Preserve #176 and #177 in T01 and #178 in T28. Retain the #179 type fixes when merging backend changes, including changes Git merges automatically. Apply the #180 defaults throughout the sync, especially in T27–T29. Recheck all five PRs in T30.
- Follow [AGENTS.md](../../../AGENTS.md), [workflow recording](../../../.workflow/README.md), [architecture](../../../dev/ARCHITECTURE.md), [UI guidelines](../../../frontend/UI_GUIDELINES.md), [catalogue](../../../frontend/system-design.md) and [MCP guidelines](../../../dev/MCP_GUIDELINES.md). Main session owns integration, scripts, Git, packaging and monitoring. Assign backend and its API tests to backend-dev, server and its tests to mcp-dev, UI and Vitest to frontend-dev, browser cases to e2e-tester. Record actual agent starts, reported skills, checks, corrections, waits and stops. A task spanning layers has a separate handoff at each boundary. No parallel test suites.
- Preserve the fork when behaviours conflict. Author English source strings and English docs, run /translate for all ten languages. Obtain approval on exact lines before protected edits, including incoming changes that would otherwise merge cleanly. Already approved content stays intact. A plan approval does not authorize publishing, purchases, deployment, production data access or editing an unapproved protected file.
- Work only on synthetic data and checkout-specific isolated stacks. No shared or protected instance, live extension installation, external geocoder or live purchase. No VAPT run in this planning session. No local mutation runs. A database exercise uses a disposable test database and a verified rehearsal backup. Rollback before reopening uses the matching code and database. Preserve later writes through corrective reconciliation.
- Keep uploads disabled in the target deployment. Exercise both settings only on disposable test fixtures. Keep MCP file contents off by default. Keep the existing authentication, extension ownership, subtype and card checks. Route all UI calls through the current API client and MCP calls through the authenticated existing HTTP client. Separate permission from readiness. Preserve public redaction and private diagram protections.
- New mandatory policy or routing work outside the approved decision tables, a new native 4.0 model, Draw.io 3.2, Studio history, configurable approvals and extension migration are out of scope. Use the existing contract for duplicate relation IDs during transfer, including its limitations.

## Review Focus

| Failure mode | Evidence required |
| --- | --- |
| Another administrator edits 4.0 while 3.2 and a role are being saved | T03–04 roll back the entire type request on 409. An explicitly saved role survives and is never resubmitted. |
| A reader loses an assignment between selection and confirmation | T10–11 recheck the card, keep it unchanged and distinguish the refusal from a score failure. |
| An old workspace requests an archived role while the local Viewer is missing | T13 blocks only the dependent account and leaves unrelated imports and local rescore markers intact. |
| An old autosave reaches the editor after a restore | T08 preserves the restored drawing and history. Stale draft data cannot replace it. |
| Access to a previously readable file changes between chunks | T17–18 recheck every open and offset. No byte or cached preview escapes after revocation. |

## Baseline and integration method

The upstream changes overlap the fork in shared routers, models, manifests, tests and translations. The file groups below give primary ownership. Consume only the relevant hunks from a shared file, carry its existing tests forward and keep each interim commit runnable. The same file can appear in several tasks.

- [ ] Update `frontend/src/types/index.ts` with each using task. Add mapping types in T04, the dependency mode union in T05, approval policy in T07, PPM fields in T09 and per-card actions in T11. Reuse the fork's existing `DiagramNotation` (`standard` or `archimate`) in T05 and T06. Keep it separate from the three personal display modes. Add dashboard kinds only when each widget works. Likewise land the needed backend model registrations, test fixtures and English keys with their first consumers. The register assigns shared files once, without delaying these prerequisites.
- [ ] Before T01 verify a clean worktree on the sync branch with all five fork PRs and the integration commit in its history. Fetch refs, record the exact starting HEAD as `before` in the local run notes. Do not follow a moved upstream ref. If main moved, integrate its changes on this branch, recompute counts, migration IDs and review affected decisions first.
- [ ] Run the following in Git Bash from the worktree root. With these baselines the simulation exits 1 because it reports conflicts. Any other error stops integration. Keep the resulting tree ID for the reviewer, including when the plan commit changes it. Reproduce it from the pinned parents if Git collects the temporary tree.

```bash
before=$(git rev-parse HEAD)
incoming=$(git rev-parse 44ad51e20)
base=$(git merge-base "$before" "$incoming")
for ref in ad00dcb55 9f0b43b04 fc9a269c2 634061750 e93c13b2c a1202fc38; do
  git merge-base --is-ancestor "$ref" "$before" || exit 1
done
git diff --name-status "$base" "$incoming"
git merge-tree --write-tree --name-only --no-messages "$before" "$incoming"
```

- [ ] Before the first product edit, preserve verified baseline screenshots or have e2e-tester capture the affected baseline pages using the existing isolated specs on synthetic data. Save each run outside tracked files before starting another Playwright run. Keep the approved mockups as separate target references.
- [ ] Assign each incoming path to the task register. Compare `git diff "$base" "$incoming" -- <path>` with `git diff "$base" "$before" -- <path>`. For a genuinely new, non-colliding path read the incoming blob. For shared files reuse the compatible upstream change on the fork version. Do not replay upstream migration files at their old numbers. Do not use blanket ours/theirs or a synthetic merge. Track each path as adopted, adapted, superseded or omitted with rationale. Use the path register to locate related files, not as permission to import a whole directory. A conflict already resolved in an earlier task may still appear in T29.
- [ ] Recheck `cd backend && python -m alembic heads` in the isolated environment. The expected starting result is one head, 225. Adapt upstream 186 → 226 (T02), 187 → 227 (T07), 188 → 228 (T08), 189 → 229 (T09). T10 adds 230 for the fork's role changes. Each revision has exactly the preceding revision as its parent. Keep all applied migrations through 225 byte-identical. Inspect fresh install and upgrade to each new head. The existing 225 check continues to allow only native 3.2 and null for non-native diagrams.
- [ ] The working order is T01–06 mapping and rendering, T07–11 policies, history and PPM storage, T12–18 interoperability, grids and attachments, T19–27 reporting and application flows, T28–30 packaging, merge and final review. Shared source files require small commits in this order. A failure goes back to its owning task.

## How to execute each task

Each task's assertion is a test oracle for its named fixture. Bind the values to actual returned objects, API responses, recorded requests or rendered controls in the listed tests. Use the test name as a pytest case or Vitest title. Use upstream tests unchanged where they already prove the requirement. Add the AREA counterexample for each divergence. The [approved SPEC](../specs/2026-12-15-upstream-sync-archimate-design.md) supplies the full input tables even when this plan names only their boundaries.

1. Copy or extend the named cases first. Run the focused command, confirm failure for the missing behaviour and record the reason. A compatibility test already green is a baseline to retain. Missing dependencies and unrelated failures are not proof of the intended failure.
2. Implement only the named slice. Reuse upstream signatures for imported functions unless the interface below changes them. Resolve a service before its router, a router before its client and an editor before its browser scenario. Include neighbouring tests for every new component, helper, service, tool and route. Run `python scripts/dump_openapi.py` from the root for every API change and commit `docs/api/openapi.json` with that change.
3. For each verification block run commands separately from the root in Git Bash with the corresponding isolated environment active. Use the backend environment for `scripts/test.sh`, the MCP environment for `python -m pytest`. Frontend test paths are relative to frontend. If a browser case is listed, write it with this task and run it on the assembled candidate after translation and manual checks in T30. Do not start a full suite. Require exit 0, intended assertions executed, no unexplained skips or console errors.
4. Request independent read-only review of the task against the relevant specification and tests. Fix findings, repeat affected checks, then let the main session stage reviewed paths only. Run `git diff --cached --check` and from backend `ruff format . && ruff check .` before each commit. Inspect formatting changes and include only intended edits. T29 owns the merge commit. T30 follows its final review sequence.

## Task index and file ownership

Read the [feature map](../../../.claude/rules/feature-map.md#3-where-to-look) and its matching rules for every affected row. The register counts each incoming file once under the primary task. Shared files also appear in later tasks. T10 and T30 are fork-specific gates. The integration baseline remains the reference even if Git resolves some paths automatically.

| Task | Deliverable | Incoming paths | Initially conflicting |
| --- | --- | ---: | ---: |
| T01 | Preserve the fork dependency corrections | 6 | 2 |
| T02 | Version the AREA store and bring in the notation catalogue | 4 | 0 |
| T03 | Expose two mapping contracts in one atomic edit | 3 | 1 |
| T04 | Edit mappings, stakeholder roles and palette | 24 | 13 |
| T05 | Resolve record-level Dependencies in three modes | 29 | 14 |
| T06 | Create and reopen exactly one drawing | 34 | 8 |
| T07 | Install approval policy and lifecycle scoring | 22 | 3 |
| T08 | Retain and restore Draw.io revisions | 13 | 0 |
| T09 | Add PPM references on tasks and work packages | 30 | 2 |
| T10 | Protect Viewer and the assignment matrix | 2 | 2 |
| T11 | Enforce approval actions on each surface | 22 | 3 |
| T12 | Preserve extension contracts and test original packages | 7 | 4 |
| T13 | Transfer settings, policies, mappings and user roles | 11 | 7 |
| T14 | Deliver diagram tools on both MCP profiles | 3 | 2 |
| T15 | Unify width persistence and contrast | 129 | 6 |
| T16 | Limit the PPM risk chooser to permitted columns | 7 | 2 |
| T17 | Preview files without enabling uploads | 30 | 0 |
| T18 | Gate the four MCP file tools | 11 | 0 |
| T19 | Extend the dashboard catalogue and renderer | 38 | 3 |
| T20 | Plot cost-aware bubbles | 5 | 0 |
| T21 | Count visible daily updates | 5 | 0 |
| T22 | Map locations without double counting headcount | 11 | 0 |
| T23 | Block denied workbook references before submission | 6 | 0 |
| T24 | Refresh quality once for real formula changes | 4 | 4 |
| T25 | Render the right BPMN links in each revision | 9 | 0 |
| T26 | Duplicate SoAW with separate content and history | 8 | 1 |
| T27 | Preserve marketplace entitlements | 10 | 0 |
| T28 | Package deployable assets with safe defaults | 11 | 2 |
| T29 | Reconcile upstream history and fork guidance | 384 | 127 |
| T30 | Verify the full integration candidate and prepare one PR | 0 | 0 |
| **Total** | **Pinned upstream range** | **878** | **206** |

### T01 · Preserve the fork dependency corrections

**SPEC** · 12.1, 6.1, 7.4

**Files**

- Inspect and adapt in AREA · `frontend/package.json`, `frontend/package-lock.json`
- Reuse from upstream · `frontend/src/lib/filePreview.ts`, `frontend/src/components/charts/worldMap.ts`
- Targeted tests · `frontend/src/lib/filePreview.test.ts`, `frontend/src/components/charts/worldMap.test.tsx`

**Interfaces** · Install only the frontend prerequisites for the incoming viewers and maps. Reuse the fork root and nested overrides. Import the file-type decision helper and world data module with their upstream tests.

- [ ] Record `test_lock_keeps_fork_patches` as a lockfile inspection against the fork. Expected assertion

    `assert vite == '7.3.8' and semver_root == '6.3.2' and len(nested_semver) == 6 and set(nested_semver) == {'7.8.6'}`

- [ ] Run the focused checks first and record the baseline.
- [ ] Keep npm lockfileVersion 3.
- [ ] Add pdfjs-dist ^6.5.438, topojson-client ^3.1.0, world-atlas ^2.0.2 and dev @types/topojson-client ^3.1.5.
- [ ] Keep vite ^7.3.8, resolved 7.3.8.
- [ ] Start from the fork lock and update it with npm install --package-lock-only --ignore-scripts in frontend.
- [ ] Compare all existing semver paths to `e93c13b2c` before `npm ci`.
- [ ] Reject unrelated changes, do not take the upstream lock wholesale.
- [ ] Run these checks and the related cases in the additional paths.

```bash
(cd frontend && npm run test:run -- src/lib/filePreview.test.ts src/components/charts/worldMap.test.tsx)
```

- [ ] Complete the independent review and commit T01 after fixes and rechecks.

### T02 · Version the AREA store and bring in the notation catalogue

**SPEC** · 1.2, keys and recovery

**Files**

- Inspect and adapt in AREA · `backend/app/models/enterprise_object.py`, `backend/app/models/archimate_viewpoint.py`, `backend/app/models/diagram.py`, `backend/app/models/relation_type.py`, `backend/app/models/__init__.py`, `backend/app/services/archimate/enterprise_object_seed.py`, `backend/app/services/archimate/ldv_mapping.py`, `backend/app/schemas/archimate_version.py`, `backend/app/api/v1/archimate.py`, `backend/app/services/seed.py`, `backend/app/services/archimate/permissions.py`, `backend/app/api/v1/diagrams.py`, `backend/app/services/archimate/sync_save.py`
- Create · `backend/app/services/archimate/drawio4.py`, `backend/app/models/archimate_relation_mapping.py`, `backend/alembic/versions/226_archimate_mapping.py`
- Targeted tests · `backend/tests/services/test_archimate_version_migration.py`, `backend/tests/services/test_enterprise_object_seed.py`, `backend/tests/api/test_archimate_catalogue_version.py`, `backend/tests/services/test_archimate_sync_migration.py`, `backend/tests/services/test_alembic_226_versioned_mappings.py`, `backend/tests/api/test_archimate_diagram_permissions.py`, `backend/tests/api/test_archimate_viewpoint_picker_api.py`, `backend/tests/api/test_archimate_viewpoint_examples_api.py`, `backend/tests/services/test_archimate_sync_save.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/alembic/versions/` · `186_archimate_mapping.py`
  - `backend/app/services/` · `archimate.py`
  - `backend/tests/services/` · `test_alembic_186_archimate_mapping.py`, `test_archimate.py`

**Interfaces** · Produce one UUID-based store. Port 186 into 226_archimate_mapping.py and expose upstream validators in backend/app/services/archimate/drawio4.py. Keep the native package. New backend/app/models/archimate_relation_mapping.py owns ArchimateRelationMapping keyed by (relation_type_id, archimate_version).

- [ ] Add or extend `test_versioned_scope` in the relevant test file. Expected assertion

    `assert ids_before == ids_after_32 and cross_version_fk_rejected and duplicate_null_default_rejected and cleared_32 is None and seed_again_changes == 0`

- [ ] Run the focused checks first and record the baseline.
- [ ] Implement SPEC 510–530 in order.
- [ ] Expand nullable version keys, backfill 3.2 and relation tuples, check duplicate null scopes and orphans, install NULLS NOT DISTINCT and versioned foreign keys, switch every existing native query, join, seeder and writer to 3.2 before removing global key uniqueness.
- [ ] Populate 4.0 from pinned defaults after the switch.
- [ ] No live dual reads. Route existing native consumers through 3.2 before exposing any new settings. Include `backend/app/api/v1/metamodel.py` and the modules `card_type_mapping.py`, `viewpoint_seed.py`, `ldv_creation.py`, `sync_preview.py`, `sync_apply.py` and `filtered_view.py` in `backend/app/services/archimate/`.
- [ ] Scope every catalogue lookup by version and key. Join both columns across associations, including tab overrides, examples and fallback suggestions. Studio uses only 3.2. Draw.io ArchiMate uses only 4.0. Keep Standard independent of either mapping. Never fall back across profiles or introduce native 4.0 viewpoints.
- [ ] In `permissions.py` derive `viewpoint_tabs` from native rows only. In `diagrams.py` scope `list_viewpoints_for_tab`, `suggested_cards_for_viewpoint_tab` and `get_viewpoint_tab_example` to 3.2 throughout. In `sync_save.py` check a visible native viewpoint in `require_creation_viewpoint` and retain the stored-profile and permission checks on native edits.
- [ ] Use synthetic same-key records with different layers, visibility and card mappings. Verify a Technology-only grant cannot authorize a Business-only 3.2 viewpoint through a 4.0 match. Assert `native_tabs == {"business"} and denied_save.status_code == 403`. Confirm a permitted 3.2 edit still succeeds and denied writes leave XML and links unchanged.
- [ ] Exercise the picker with and without a tab override. Return only native suggestions and examples. A hidden or absent 3.2 viewpoint must still fail creation with 404 even with a matching visible synthetic 4.0 row. Verify `suggestions_after_4_edit == suggestions_before` and that the 4.0 lookup uses its own mapping when both keys exist. Use test-only collision fixtures, never seed a 4.0 viewpoint in the product.
- [ ] Build the native synchronization snapshot from version-filtered rows, never retained legacy columns. Assert `digest_after_4_edit == original_digest`. Changing the 3.2 mapping must cause the outstanding native apply to conflict. Exclude other-profile rows in preview and commit.
- [ ] Fix the filtered native verb for Access in filtered_view.py. A dormant inverse flag remains visible in raw MCP data, but cannot select reverse_label for native Access. Check this in both filtered-view suites and the T05 rendered view.
- [ ] Preserve UUIDs, cleared defaults, local subtype keys, native XML, viewpoint links and disabled modules.

**Migration acceptance · four checks**

Use separate disposable PostgreSQL schemas with synthetic data. Run through the current Alembic head (226 at T02, then the integrated head in T30). Use the pre-sync models at `9bf36cd4c` (224) and `e93c13b2c` (225) as fixture references. Keep the legacy schema definitions self-contained in the test fixtures so CI needs no Git history. Verify the starting revision and actual tables, columns and constraints before each upgrade. Revision 001 assumes existing tables. Never build a legacy fixture by stamping a newer schema with an older revision.

Update all three cases in `backend/tests/services/test_archimate_version_migration.py`, including the revision cycle and nested-profile export. Run any standalone 225 downgrade only on an isolated 225 schema. Replace the restart test's manual downgrade and stamp. Use reflected SQLAlchemy tables for legacy inserts and snapshots, then the current models after upgrade. Keep revisions through 225 unchanged.

- [ ] **Clean install.** Start the application on an empty test schema through `_migrate_and_seed`. Verify the fresh create-and-stamp path, current revision, versioned constraints and independent 3.2 and 4.0 defaults. Compare eligible built-ins with both upgrade paths. Never assume a fresh install ran the migration bodies.
- [ ] **Upgrade from 224.** Start without `diagrams.archimate_version`. Seed native, Draw.io and private diagrams with linked cards, a legacy nested profile and synthetic XML. Exercise the real chain including 225. Only native diagrams gain 3.2. Verify non-native versions stay null and original IDs, links, XML, metadata and export behaviour survive.
- [ ] **Upgrade from 225.** Start with the native-only version constraint and no 226 structures. Seed explicit and cleared preferences, historical subtype keys, viewpoints, CRUD and a dormant inverse. Run normal startup. For both upgrades compare pre-existing rows by UUID and original values against the migrated 3.2 projection, including diagram content digests and associations. Check new 4.0 rows separately against the expected defaults. Fail on missing or changed originals, duplicates or broken references.
- [ ] **Restart after each path.** Snapshot the complete resulting catalogues, mappings for both profiles, viewpoints, diagrams and links in stable key order. Dispose the connection pool, reopen the same schema and run startup again. Assert `snapshot_after_restart == snapshot_after_first_start` and an unchanged head. No duplicate defaults, regenerated IDs or reinstated cleared preferences. Repeat these four checks at T30 with the final migration chain.

- [ ] Verify rollback before reopening.
- [ ] Adapt test_alembic_186_archimate_mapping.py under the new number. In the 226 upgrade fixture assert `(relationship, inverse) == ("triggering", True)` for a previously unmapped 4.0 self-relation ending in Successor, including a custom type. Exclude extension-owned types, relations and stamped subtypes. Verify non-self keys and overridden or deliberately cleared entries are unchanged on repeat.
- [ ] Verify the isolated PostgreSQL engine accepts the fork’s existing NULLS NOT DISTINCT constraints from 159 and 222.
- [ ] Do not rely on the chart comment alone.
- [ ] Fail preflight on an incompatible engine.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_archimate_version_migration.py tests/services/test_enterprise_object_seed.py tests/api/test_archimate_catalogue_version.py tests/services/test_archimate_sync_migration.py tests/services/test_alembic_226_versioned_mappings.py tests/services/test_archimate_filtered_view.py tests/api/test_archimate_filtered_view.py tests/api/test_archimate_sync_concurrency.py tests/services/test_archimate_sync_apply.py tests/services/test_archimate_sync_preview.py tests/api/test_archimate_diagram_permissions.py tests/api/test_archimate_viewpoint_picker_api.py tests/api/test_archimate_viewpoint_examples_api.py tests/services/test_archimate_sync_save.py
```

- [ ] Complete the independent review and commit T02 after fixes and rechecks.

### T03 · Expose two mapping contracts in one atomic edit

**SPEC** · 1.3, 1.4.9

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/metamodel.py`, `backend/app/models/card_type.py`, `backend/app/services/extensions/contribution_guard.py`, `backend/app/services/archimate/ldv_mapping.py`
- Targeted tests · `backend/tests/api/test_metamodel.py`, `backend/tests/api/test_archimate_contract.py`, `backend/tests/services/test_archimate_ldv_mapping.py`, `backend/tests/services/test_extension_contribution_guard.py`, `backend/tests/api/test_mapping_profiles.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/app/models/` · `relation_type.py`

**Interfaces** · Consume T02. Keep archimate_shape_choice, archimate_type, archimate_reversed, archimate_access. Add archimate_element to types and subtype entries, archimate_relationship, archimate_inverse and archimate_access_mode to relations. Reuse validate_element(value, *, where) and validate_relationship(value) from drawio4. For each edited scope use the original returned field values, not the new values. The proposed expected_mappings object keys are type, `subtype:<key>` or relation, nested under '3.2' or '4.0'. Omit unchanged scopes. Compare explicit nulls and reject malformed partial expectations.

- [ ] Add or extend `test_stale_second_profile` in the relevant test file. Expected assertion

    `assert response.status_code == 409 and after == concurrent_snapshot and audit_delta == 0`

- [ ] Run the focused checks first and record the baseline.
- [ ] Reuse the current type and relation edit endpoints. Extend `backend/app/schemas/metamodel_type.py` with the supplied-field, mapping and precondition schemas. Confirm the full request survives validation and regenerate the API definition.
- [ ] Compare expected_default_mapping_id and a new expected_mappings object keyed by edited profile and stable scope with original nullable fields, plus expected_fields for edited parent values, only on the integrated edit.
- [ ] Keep legacy single-profile callers working. Reject missing original-value checks in a combined edit, but preserve legacy single-profile preconditions. Test a conflict on each side and a concurrent explicit clear.
- [ ] Serialize all writers on the same parent row.
- [ ] Validate ownership, both drafts and audit in one transaction.
- [ ] Explicit null clears one scope, omission preserves.
- [ ] Accept Access, Read, Write, ReadWrite or crud for 4.0 access.
- [ ] Default to Access on entry, retain on omission, clear on exit.
- [ ] Keep native require_version rejecting 4.0. In `backend/app/api/v1/metamodel.py` apply the T02 Successor exception when Supports Lineage first creates the relation type only. Cover initial creation, unhide, repeated enable, clear and legacy import in `test_metamodel.py` and T13. Do not infer this mapping from arbitrary form edits.
- [ ] Share the 3.2 shape preference across Card Types and Card Mapping. Resolve exact subtype first. Only absent scope falls through to type. Ambiguity or ineligibility must stay visible. A sole eligible shape resolves automatically and clearing a preference preserves its associations. For 4.0 clear a subtype override to inherit its type.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_metamodel.py tests/api/test_archimate_contract.py tests/services/test_archimate_ldv_mapping.py tests/services/test_extension_contribution_guard.py tests/api/test_mapping_profiles.py
```

- [ ] Complete the independent review and commit T03 after fixes and rechecks.

### T04 · Edit mappings, stakeholder roles and palette

**SPEC** · 1.4.1–2, 1.4.9–10

**Visual references** · [Profile selector](../specs/2026-12-14-archimate-versions-design-assets/index.html), [mapping controls](../specs/2026-12-15-upstream-sync-design-assets/archimate-mapping.html), [stakeholder prompt](../specs/2026-12-15-upstream-sync-design-assets/area-controls.html#roles), [palette](../specs/2026-12-15-upstream-sync-design-assets/area-controls.html#palette).

**Files**

- Inspect and adapt in AREA · `frontend/src/features/admin/MetamodelAdmin.tsx`, `frontend/src/features/admin/metamodel/TypeDetailDrawer.tsx`, `frontend/src/features/admin/metamodel/StakeholderRolePanel.tsx`, `frontend/src/features/admin/metamodel/RelationTypesPanel.tsx`, `frontend/src/features/admin/metamodel/PalettePresetDialog.tsx`, `frontend/src/features/admin/metamodel/ArchimateElementPicker.tsx`, `frontend/src/components/ArchimateElementIcon.tsx`, `frontend/src/lib/archimate.ts`
- Create · `frontend/src/features/archimate/drawio4/catalogue.ts`
- Reuse from upstream · `frontend/src/features/reports/archimateSvg.ts`
- Targeted tests · `frontend/src/features/admin/metamodel/TypeDetailDrawer.test.tsx`, `frontend/src/features/admin/metamodel/RelationTypesPanel.test.tsx`, `frontend/src/features/admin/metamodel/PalettePresetDialog.test.tsx`, `frontend/src/features/admin/metamodel/ArchimateElementPicker.test.tsx`, `frontend/e2e/archimate-metamodel-shapes.spec.ts`, `frontend/src/features/reports/archimateSvg.test.ts`, `frontend/src/lib/archimateNodeShapes.test.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/components/` · `ArchimateElementIcon.test.tsx`
  - `frontend/src/features/admin/` · `MetamodelAdmin.test.tsx`
  - `frontend/src/features/admin/metamodel/` · `PalettePresetDialog.mutation.test.tsx`, `RelationTypesPanel.mutation.test.tsx`
  - `frontend/src/lib/` · `archimate.structure.test.ts`, `archimate.test.ts`, `archimateIcons.test.ts`, `archimateIcons.ts`, `archimateNodeShapes.ts`
  - `frontend/src/theme/` · `archimateTokens.test.ts`

**Interfaces** · Bind T03 through one profile selector per form. Keep native components and isolate upstream controls and catalogue under frontend/src/features/archimate/drawio4/. Keep shared colour helpers in lib/archimate.ts. Use the same profile when resolving the preview and building the request. Bring in `archimateSvg.ts` with the generated shape definitions. Verify `MARKER_PATH_COMMANDS` and `markerOverhang` in the same task as their first consumer, `archimateNodeShapes.test.ts`.

- [ ] Add or extend `test_mixed_role_save` in the relevant test file. Expected assertion

    `expect([callsAfterSwitch, callsAfterRole, callsAfterRetry]).toEqual([[], ['role'], ['role','type','type']])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Retain drafts on profile switch and on failure. Start at 3.2 when available. Require admin.metamodel. Focus the first invalid profile on failure. Show the 3.2 Access inverse switch disabled and off without changing a dormant stored value.
- [ ] Ask about each outstanding role before any header write.
- [ ] Save role only, discard only that draft or cancel.
- [ ] Require another Save to submit type and both drafts.
- [ ] Include invalid role and conflict after role success.
- [ ] Derive palette by type only, never by subtype.
- [ ] Changing source writes nothing.
- [ ] Show unresolved count, optional shades and explicit restore.
- [ ] PATCH color with expected_color independently.
- [ ] Keep other successes after 409 type_color_changed.
- [ ] Refresh before retry.
- [ ] Keep the existing native picker and icon at their AREA paths. Port the incoming components to `frontend/src/features/archimate/drawio4/ArchimateElementPicker.tsx` and `frontend/src/features/archimate/drawio4/ArchimateElementIcon.tsx` with their tests. Port the 4.0 catalogue and fill tokens without shadowing the native renderer or replacing the shared colour constants.
- [ ] Label simulated CRUD separately, keep Assignment distinct from Access and never infer ownership. In `archimate-metamodel-shapes.spec.ts` exercise both profile drafts, invalid role, cancellation, separate save and palette conflict.
- [ ] Run these checks and the related cases in the additional paths.

```bash
(cd frontend && npm run test:run -- src/features/admin/metamodel/TypeDetailDrawer.test.tsx src/features/admin/metamodel/RelationTypesPanel.test.tsx src/features/admin/metamodel/PalettePresetDialog.test.tsx src/features/admin/metamodel/ArchimateElementPicker.test.tsx src/features/reports/archimateSvg.test.ts src/lib/archimateNodeShapes.test.ts)
```

- [ ] Complete the independent review and commit T04 after fixes and rechecks.

### T05 · Resolve record-level Dependencies in three modes

**SPEC** · 1.4.3–4, direction tables

**Visual references** · [Dependency modes](../specs/2026-12-15-upstream-sync-design-assets/archimate-mapping.html).

**Files**

- Inspect and adapt in AREA · `frontend/src/features/reports/DependencyReport.tsx`, `frontend/src/features/reports/LayeredDependencyView.tsx`, `frontend/src/features/reports/LdvNotationSelect.tsx`, `frontend/src/features/reports/LdvArchimateMarkers.tsx`, `frontend/src/features/reports/ArchimateNodeShape.tsx`, `frontend/src/features/reports/ldvArchimateEdges.ts`, `frontend/src/features/reports/ldvViewModel.ts`, `frontend/src/features/reports/ldvDisplaySettings.ts`, `frontend/src/features/archimate/mapping/resolveMapping.ts`
- Reuse from upstream · `frontend/src/features/diagrams/notation.ts`
- Targeted tests · `frontend/src/features/reports/LayeredDependencyView.test.tsx`, `frontend/src/features/reports/ldvArchimateEdges.test.ts`, `frontend/src/features/reports/LdvArchimateMarkers.test.tsx`, `frontend/src/features/reports/LdvNode.test.tsx`, `frontend/e2e/dependency-view.spec.ts`, `frontend/src/features/archimate/engine/connectionStyle.test.ts`, `frontend/src/features/archimate/engine/ArchimateRenderer.test.ts`, `frontend/src/features/archimate/mapping/resolveMapping.test.ts`, `frontend/src/features/archimate/mapping/resolveLdvShape.test.ts`, `frontend/e2e/archimate-editor.spec.ts`, `frontend/src/features/diagrams/notation.test.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/features/reports/` · `ArchimateNodeShape.test.tsx`, `LdvEdge.test.tsx`, `LdvLineStyleSelect.test.tsx`, `LdvLineStyleSelect.tsx`, `LdvNotationSelect.test.tsx`, `layeredDependencyLayout.ts`, `ldvDiagramExport.test.ts`, `ldvDiagramExport.ts`, `ldvDisplaySettings.test.ts`, `ldvEdgeGeometry.test.ts`, `ldvEdgeGeometry.ts`, `ldvLineStyle.test.ts`, `ldvLineStyle.ts`, `ldvViewModel.test.ts`

**Interfaces** · Use T03–04. Reuse T04's SVG helpers. Wire the upstream `notation.ts` helpers to T04's 4.0 catalogue and the fork's `DiagramNotation` before importing `relationArchimate` and `ArchimateRelationTypeInput` in `ldvArchimateEdges.ts`. Persist `standard`, `archimate-3.2` or `archimate-4.0` in `tea.ldv.notation.v1:<userId>` for both entry points. Treat legacy personal archimate as 3.2. Ignore global notation, use Standard on missing or unknown values.

- [ ] Add or extend `test_access_incoming` in the relevant test file. Expected assertion

    `expect([read32,write32,both32,generic32,reversedRead40]).toEqual(['source','target','both','none','target'])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Keep one filtered graph. On mapping discovery failure retain the preference, offer Retry and disable only creation with the unavailable mapping. A legacy drawing containing `data.notation=archimate` means 4.0, independently of the user's old personal preference.
- [ ] Standard groups by pair and type.
- [ ] Each detailed ArchiMate view draws each visible saved ID.
- [ ] Resolve subtype then type within the profile, retain Standard fallback and reason.
- [ ] In 3.2 ignore dormant Access inverse.
- [ ] In 4.0 invert once before marker choice.
- [ ] Derive crud from read and any of create/update/delete, including neither and both.
- [ ] Apply explicit Flow precedence, preserve inventory orientation on incoming traversal and explain endpoints.
- [ ] Exercise both entry points and account switch.
- [ ] For explicit Flow, forward, reverse or bidirectional wins over inversion.
- [ ] Keep the upstream directed Association separate from arrowless Association.
- [ ] Freeze viewport, bends and dragged positions when switching modes. Verify one Standard summary versus two distinct record IDs on both hosts, including opposite and hidden records.
- [ ] Correct `connectionStyle(type, opts): ConnectionStyle` in `frontend/src/features/archimate/engine/connectionStyle.ts`. Preserve the dotted line. In native 3.2 set sourceMarker only for Read, targetMarker only for Write, both for ReadWrite and neither for explicit Access. Use arrow-open. In `ArchimateRenderer.ts` render legacy XML missing accessType as Write without inserting an attribute, changing endpoint IDs or saving. Keep the Draw.io marker code separate.
- [ ] Replace the inverted native assertions in the engine tests below. For Read assert `expect([style.sourceMarker, style.targetMarker]).toEqual(['arrow-open', null])`. Compare rendered arrowheads for all four modes and omitted accessType on reopen. Check all 16 CRUD combinations per profile on card and report, incoming traversal, dormant inverse flags and fixed mode precedence. Repeat across export and reopen in T06. Preserve the canonical native verb on filtered views and raw inverse on the T14 MCP response.
- [ ] Preserve access-filtered records off screen.
- [ ] Run these checks and the related cases in the additional paths.

```bash
(cd frontend && npm run test:run -- src/features/reports/LayeredDependencyView.test.tsx src/features/reports/ldvArchimateEdges.test.ts src/features/reports/LdvArchimateMarkers.test.tsx src/features/reports/LdvNode.test.tsx src/features/archimate/engine/connectionStyle.test.ts src/features/archimate/engine/ArchimateRenderer.test.ts src/features/archimate/mapping/resolveMapping.test.ts src/features/archimate/mapping/resolveLdvShape.test.ts src/features/diagrams/notation.test.ts)
```

- [ ] Complete the independent review and commit T05 after fixes and rechecks.

### T06 · Create and reopen exactly one drawing

**SPEC** · 1.4.5–6, §§3–4

**Visual references** · [Studio creation](../specs/2026-12-09-archimate-dependency-view-design-assets/mockups.html), [native Sync](../specs/2026-12-11-archimate-native-sync-design-assets/mockup.html).

**Files**

- Inspect and adapt in AREA · `frontend/src/features/diagrams/CreateDiagramDialog.tsx`, `frontend/src/features/diagrams/DiagramEditor.tsx`, `frontend/src/features/diagrams/DiagramViewer.tsx`, `frontend/src/features/diagrams/DiagramsPage.tsx`, `frontend/src/features/diagrams/drawio-shapes.ts`, `frontend/src/features/diagrams/staleCheck.ts`, `frontend/src/features/diagrams/expandChildren.ts`, `frontend/src/features/reports/ldvDiagramExport.ts`, `backend/app/api/v1/diagrams.py`, `backend/app/schemas/diagrams.py`
- Reuse from upstream · `frontend/src/features/diagrams/editorOwnedWrite.ts`, `frontend/src/features/diagrams/pageSideTables.ts`
- Targeted tests · `backend/tests/api/test_diagrams_archimate_kind.py`, `backend/tests/api/test_archimate_ldv_creation.py`, `backend/tests/services/test_archimate_ldv_creation.py`, `backend/tests/api/test_archimate_sync.py`, `frontend/src/features/diagrams/CreateDiagramDialog.test.tsx`, `frontend/src/features/reports/ldvDiagramExport.test.ts`, `frontend/e2e/diagram-archimate.spec.ts`, `frontend/e2e/archimate-sync.spec.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/tests/api/` · `test_diagrams.py`
  - `frontend/e2e/` · `diagram-pages.spec.ts`
  - `frontend/scripts/` · `gen-archimate-icons.mjs`
  - `frontend/src/features/diagrams/` · `DiagramEditor.notation.test.tsx`, `DiagramEditor.notationLines.test.tsx`, `DiagramEditor.ownedWrites.test.tsx`, `DiagramEditor.pages.test.tsx`, `DiagramViewer.test.tsx`, `ExpandMenu.tsx`, `PublicDiagramPage.test.tsx`, `archimateEnds.parity.test.ts`, `drawio-shapes.archimateLines.test.ts`, `drawio-shapes.graph.test.ts`, `drawio-shapes.mutation.test.ts`, `drawio-shapes.test.ts`, `expandChildren.test.ts`, `groupMemory.test.ts`, `groupMemory.ts`, `pageSideTables.test.ts`, `editorOwnedWrite.test.ts`, `viewerSrc.test.ts`, `viewerSrc.ts`

**Interfaces** · Use the notation helpers integrated in T05 and the existing `DiagramNotation` for the Draw.io editor. Preserve onCreateDiagram, native viewpoint selection and kind checks. Draw.io stores data.notation separately from diagrams.archimate_version. Keep the upstream library pinned to 32.7.10.

- [ ] Add or extend `test_no_conversion` in the relevant test file. Expected assertion

    `expect([created.length, studioFromAggregate, inventoryWrites, savedEdgeAfterRemap]).toEqual([1,false,0,originalEdge])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Detailed 3.2 asks for Standard or 4.0 on Draw.io export.
- [ ] Detailed 4.0 recomputes 3.2 for Studio.
- [ ] Confirm aggregated group export to Draw.io and disable Studio there.
- [ ] Keep pending IDs, cardSubtype, pages, labels, original edge relation and unsynced opacity.
- [ ] No automatic redraw or inventory mutation.
- [ ] Preserve stale submission checks and native Sync. Open a managed drawing if it exists. Otherwise use the supplied callback once, with no second create on callback failure. Export proposals as freeforms and aggregate edges as counts. Keep both toolbar actions and the Studio viewpoint review.
- [ ] Test explicit reapplication, confirmation, cancellation and Undo across appearance and notation. Verify the next save uses the restored notation. For a failed callback assert one invocation and zero fallback requests. For an existing managed drawing assert zero create requests. A failed linked-card lookup aborts the redraw. Preserve hidden or manual shapes without disclosing data, show skipped lines, leave pending lines half opaque and never start Sync.
- [ ] Test reopening after mappings change, switching notation both ways, restricted menus and public rendering.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_diagrams_archimate_kind.py tests/api/test_archimate_ldv_creation.py tests/services/test_archimate_ldv_creation.py tests/api/test_archimate_sync.py
(cd frontend && npm run test:run -- src/features/diagrams/CreateDiagramDialog.test.tsx src/features/reports/ldvDiagramExport.test.ts src/features/diagrams/pageSideTables.test.ts src/features/diagrams/editorOwnedWrite.test.ts src/features/diagrams/DiagramEditor.ownedWrites.test.tsx)
```

- [ ] Complete the independent review and commit T06 after fixes and rechecks.

### T07 · Install approval policy and lifecycle scoring

**SPEC** · 2.4, approval readiness

**Files**

- Inspect and adapt in AREA · `backend/app/models/card_type.py`, `backend/app/services/card_completeness.py`, `backend/app/services/lifecycle.py`, `backend/app/services/relation_lifecycle_sweep.py`, `backend/app/services/data_quality.py`, `backend/app/main.py`, `frontend/src/features/admin/metamodel/DataQualityPanel.tsx`, `backend/app/api/v1/metamodel.py`
- Create · `backend/alembic/versions/227_card_type_approval_policy.py`
- Reuse from upstream · `backend/app/services/approval_gate.py`
- Targeted tests · `backend/tests/services/test_approval_gate.py`, `backend/tests/api/test_approval_policy.py`, `backend/tests/services/test_dq_rescore_once.py`, `backend/tests/services/test_relation_lifecycle_sweep.py`, `backend/tests/api/test_relation_lifecycle_readers.py`, `backend/tests/services/test_relation_lifecycle_readers.py`, `frontend/src/features/admin/metamodel/DataQualityPanel.test.tsx`, `backend/tests/services/test_alembic_227_card_type_approval_policy.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/alembic/versions/` · `187_card_type_approval_policy.py`
  - `backend/app/api/v1/` · `relations.py`
  - `backend/tests/api/` · `test_relations.py`
  - `backend/tests/services/` · `test_alembic_187_card_type_approval_policy.py`, `test_lifecycle.py`, `test_relation_lifecycle_guard.py`
  - `frontend/src/features/cards/sections/` · `DataQualityBreakdownContent.test.tsx`, `DataQualityBreakdownContent.tsx`, `RelationsSection.lifecycle.test.tsx`

**Interfaces** · Port 187 as 227_card_type_approval_policy.py after 226. Keep approval_requires_fields=false and approval_min_data_quality=null or 1..100. Reuse evaluate(policy, missing, breakdown, fields_schema=None) -> ApprovalBlockers and async approval_blockers(db, card, ...) on the canonical AREA score.

- [ ] Add or extend `test_quality_boundaries` in the relevant test file. Expected assertion

    `assert scores_at_70 == [True,False] and before_eol == [True,True,False] and at_eol == [True,True,True] and restart_updates == 0`

- [ ] Run the focused checks first and record the baseline.
- [ ] Use existing exclusions, mandatory tags and relations.
- [ ] Both optional gates off by default.
- [ ] With either on, empty applicable required fields block even at zero weight.
- [ ] Skip only score threshold when total weight is zero.
- [ ] Half-up rounding.
- [ ] Planned and active links count.
- [ ] Ended links count only from the card end date inclusive.
- [ ] Evaluate each endpoint separately on UTC day changes.
- [ ] Keep active-only formula and reporting semantics.
- [ ] Extend daily sweep and use dataQualityCanonicalRescoreDoneV9 once after V8. Inject a scoring failure and assert V9 is absent. Restart, require exactly one successful rescore and marker, then zero additional updates on another restart.
- [ ] Adapt the upstream policy migration test and verify restart idempotence.
- [ ] Test 69.5 and 69.4 at 70.
- [ ] Keep the existing sweep catch-up, non-archived selection, PPM preservation and no user-edit events. Include a card reaching its own end of life with no relation change and test both directions at UTC midnight.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_approval_gate.py tests/api/test_approval_policy.py tests/services/test_dq_rescore_once.py tests/services/test_relation_lifecycle_sweep.py tests/api/test_relation_lifecycle_readers.py tests/services/test_relation_lifecycle_readers.py tests/services/test_alembic_227_card_type_approval_policy.py
(cd frontend && npm run test:run -- src/features/admin/metamodel/DataQualityPanel.test.tsx)
```

- [ ] Complete the independent review and commit T07 after fixes and rechecks.

### T08 · Retain and restore Draw.io revisions

**SPEC** · 1.4.7

**Visual references** · [History and restore](../specs/2026-12-15-upstream-sync-design-assets/archimate-mapping.html).

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/diagrams.py`, `frontend/src/features/diagrams/DiagramEditor.tsx`
- Create · `backend/alembic/versions/228_diagram_versions.py`
- Reuse from upstream · `backend/app/models/diagram_version.py`, `backend/app/services/diagram_versions.py`, `frontend/src/features/diagrams/DiagramVersionsDialog.tsx`, `frontend/src/features/diagrams/diagramDraft.ts`
- Targeted tests · `backend/tests/api/test_diagram_versions.py`, `backend/tests/services/test_diagram_versions.py`, `frontend/src/features/diagrams/DiagramVersionsDialog.test.tsx`, `frontend/e2e/diagram-versions.spec.ts`, `frontend/e2e/diagram-draft.spec.ts`, `frontend/e2e/diagram-pages.spec.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/alembic/versions/` · `188_diagram_versions.py`
  - `backend/app/models/` · `__init__.py`
  - `frontend/src/features/diagrams/` · `diagramDraft.test.ts`, `DiagramEditor.versions.test.tsx`

**Interfaces** · Port 188 as 228_diagram_versions.py after 227. Reuse upstream list, detail and restore routes below /diagrams/{diagram_id}/versions. Require diagrams.manage, a matching parent and kind drawio on every operation. Return 404 for private boRelationship.

- [ ] Add or extend `test_restore_twenty` in the relevant test file. Expected assertion

    `assert len(history) == 20 and newest.version_no > prior.version_no and explicit_links == original_links and inventory_delta == 0`

- [ ] Run the focused checks first and record the baseline.
- [ ] Preserve baseline and unchanged XML behaviour.
- [ ] Keep the last 20, monotonic numbering and source on restore.
- [ ] Preview read-only.
- [ ] Restore as a new revision atomically.
- [ ] Rebuild card_refs only.
- [ ] Keep diagram_cards, ACLs and inventory.
- [ ] Stop stale autosaves and drop draft only on success.
- [ ] Recheck pending, removed and hidden links separately before explicit Sync.
- [ ] Test wrong kind, wrong parent, identical XML and interrupted restore.
- [ ] Snapshot outgoing non-empty XML with prior time and unknown author if not represented, including when settings changed separately.
- [ ] Unchanged XML edits add no revision.
- [ ] Retain all pages and notation, keep history instance-local.
- [ ] Verify revision 21 evicts the oldest entry, restore cancellation leaves unsaved edits alone and a late autosave cannot overwrite the restored version.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_diagram_versions.py tests/services/test_diagram_versions.py
(cd frontend && npm run test:run -- src/features/diagrams/DiagramVersionsDialog.test.tsx src/features/diagrams/DiagramEditor.versions.test.tsx src/features/diagrams/diagramDraft.test.ts)
```

- [ ] Complete the independent review and commit T08 after fixes and rechecks.

### T09 · Add PPM references on tasks and work packages

**SPEC** · 5.1

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/ppm.py`, `backend/app/schemas/ppm.py`, `backend/app/models/ppm_task.py`, `backend/app/models/ppm_wbs.py`, `frontend/src/features/ppm/PpmGanttTab.tsx`, `frontend/src/features/ppm/PpmWbsDialog.tsx`, `frontend/src/features/ppm/PpmTaskDialog.tsx`, `mcp-server/turbo_ea_mcp/ppm.py`, `mcp-server/turbo_ea_mcp/server.py`
- Create · `backend/alembic/versions/229_ppm_external_reference.py`
- Reuse from upstream · `backend/app/services/ppm_external_ref.py`, `frontend/src/features/ppm/ExternalRefFields.tsx`, `frontend/src/features/ppm/ExternalRefLink.tsx`
- Targeted tests · `backend/tests/services/test_ppm_external_ref.py`, `backend/tests/api/test_ppm.py`, `backend/tests/api/test_web_portals_ppm.py`, `frontend/src/features/ppm/externalRef.test.ts`, `mcp-server/tests/test_ppm_helpers.py`, `mcp-server/tests/test_ppm_tools.py`, `frontend/e2e/ppm-gantt.spec.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/alembic/versions/` · `189_ppm_external_reference.py`
  - `backend/app/services/` · `seed_demo_ppm.py`
  - `frontend/src/features/ppm/` · `ExternalRefFields.test.tsx`, `ExternalRefLink.test.tsx`, `PpmGanttTab.test.tsx`, `PpmTaskCard.test.tsx`, `PpmTaskCard.tsx`, `PpmTaskDialog.test.tsx`, `PpmWbsDialog.test.tsx`, `externalRef.ts`, `ppmGanttModel.test.ts`, `ppmGanttModel.ts`

**Interfaces** · Port 189 as 229_ppm_external_reference.py after 228. Add nullable external_url and external_ref to ppm_wbs and ppm_tasks. Reuse merge_external_reference(data, current_url, current_ref) -> None. Return fields on authorized internal reads only.

- [ ] Add or extend `test_ppm_pair` in the relevant test file. Expected assertion

    `assert omitted == old_pair and cleared == (None,None) and label_only_rejected and 'external_url' not in portal_item`

- [ ] Run the focused checks first and record the baseline.
- [ ] Preserve ppm.view and ppm.manage before write lookup and initiative-specific edit checks.
- [ ] URL must be HTTP(S), up to 2048 characters.
- [ ] Label is single-line text up to 200.
- [ ] Preserve omissions, clear label when URL is removed and reject an orphan label.
- [ ] Keep distinct REST, Gantt and MCP milestone rules.
- [ ] Pass the pair through get_ppm_plan, save_ppm_work_packages and save_ppm_tasks including preview.
- [ ] Test new-tab link, icon-only, removal, link serialization (full transfer in T13), rollback and exclusion from portals.
- [ ] Never expose links in public responses.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_ppm_external_ref.py tests/api/test_ppm.py tests/api/test_web_portals_ppm.py
(cd mcp-server && python -m pytest tests/test_ppm_helpers.py tests/test_ppm_tools.py)
(cd frontend && npm run test:run -- src/features/ppm/externalRef.test.ts)
```

- [ ] Complete the independent review and commit T09 after fixes and rechecks.

### T10 · Protect Viewer and the assignment matrix

**SPEC** · 2.1–3, approval identifiers

**Files**

- Inspect and adapt in AREA · `backend/app/core/permissions.py`, `backend/app/services/permission_service.py`, `backend/app/api/v1/auth.py`, `backend/app/api/v1/roles.py`, `backend/app/api/v1/users.py`, `backend/app/services/seed.py`, `frontend/src/features/admin/RolesAdmin.tsx`, `backend/app/models/user.py`, `frontend/src/features/admin/UsersAdmin.tsx`, `frontend/src/features/admin/users/defaultRole.ts`, `backend/app/services/migration/apply.py`
- Create · `backend/alembic/versions/230_approval_defaults.py`
- Targeted tests · `backend/tests/core/test_permissions.py`, `backend/tests/api/test_roles.py`, `backend/tests/services/test_permission_service.py`, `backend/tests/services/test_seed.py`, `backend/tests/services/test_alembic_206_required_stakeholder_roles.py`, `backend/tests/services/test_alembic_230_approval_defaults.py`, `frontend/src/features/admin/RolesAdmin.test.tsx`, `backend/tests/api/test_auth.py`, `backend/tests/api/test_users.py`, `backend/tests/api/test_auth_helpers.py`, `backend/tests/api/test_auth_sso_callback.py`, `backend/tests/api/test_auth_proxy.py`, `frontend/src/features/admin/users/defaultRole.test.ts`, `frontend/src/features/admin/UsersAdmin.test.tsx`, `backend/tests/services/test_migration_apply_exact.py`, `backend/tests/services/test_migration_stage_and_apply.py`

**Interfaces** · After T09, make viewer a protected system key. Use 230 after 229 for the one-time upgrade of known untouched role templates. Add async approval_actions(db: AsyncSession, user: User, card: Card) -> frozenset[str] in permission_service.py. Return a subset of approve, reject, reset. Check read scope first, then grants. Reuse per-request permission context.

- [ ] Add or extend `test_process_designer_only` in the relevant test file. Expected assertion

    `assert designer_actions == set() and responsible_actions == {'approve','reject','reset'} and organization_actions == {'approve'}`

- [ ] Run the focused checks first and record the baseline.
- [ ] Use the entire SPEC matrix at lines 79–149.
- [ ] Preserve local overrides, assignments, deliberate defaults and archived Viewer.
- [ ] Update default registration, user creation and the RolesAdmin controls as specified below.
- [ ] No blanket Member, BPM Admin or Process Owner approval.
- [ ] Split technicalApplicationOwner, technicalComponentOwner and processDesign defaults into independent maps.
- [ ] PM must be assigned to that Initiative.
- [ ] Use businessProduct for Service.
- [ ] Admin retains all actions.
- [ ] Responsible has only approve on Organization.
- [ ] Test positive and negative scopes and repeat upgrade. Verify legacy imports when T13 lands.
- [ ] Do not edit 206.
- [ ] Deny archive and delete, preserve the bootstrap Admin.
- [ ] Use exact untouched template equality after normalization, never is_system alone.
- [ ] Report ambiguous overrides and preserve prior decisions.
- [ ] Add the Business Owner definition for BusinessContext using stable keys.
- [ ] Check a renamed businessProduct and ITComponent.service separately.
- [ ] On reassignment from Initiative A to B approval follows it.
- [ ] Process Owner and Business Application Owner alone never qualify.

**Role selection for new accounts**

- [ ] Keep the first administrator bootstrap and existing account assignments intact. In `_default_role_key(db)`, use an active administrator-configured default, then the active system key `viewer`. Preserve a deliberate active default, including Member. Never synthesize Member, reactivate an archived role or infer a role from a label. Remove the implicit Member default on `User.role`. Require creation paths to resolve a valid role before insertion.
- [ ] For `POST /users`, validate an explicitly supplied role against current active roles and the caller's delegation rights. Reject an unknown, archived or unauthorized selection without creating a user or substituting another role. For omitted or null input use the server default. Separate the optional lookup of a configured default for delegated invitations from mandatory fallback resolution. A valid authorized explicit choice must still work without Viewer.
- [ ] In `backend/app/services/permission_service.py` share the active default lookup as `async def active_default_role_key(db: AsyncSession) -> str | None` between the API helper and LeanIX. Return the active configured default, then active Viewer, otherwise None. Keep failure reporting in each caller. In `_apply_user_pass` resolve the role for new accounts before insertion and pass it explicitly. Keep local authentication, inactive status, existing users and their identity links intact. Report an unresolved new user through the existing import error path without inserting or linking that account. Keep Workspace Transfer under T13.
- [ ] In `test_migration_apply_exact.py` and `test_migration_stage_and_apply.py` replace the implicit Member expectations. Seed active Viewer with no configured default and assert `(created.role, created.is_active, created.auth_provider) == ("viewer", False, "local")`. Also test an intentional active default and no eligible role. Confirm that skipped users keep their assignments and a failed creation leaves no identity mapping.
- [ ] In ordinary registration and first-time SSO or proxy provisioning, resolve valid invitations and trusted role mappings under the existing precedence and trust rules before requiring a fallback. Preserve absent-claim behaviour for existing users. If an implicit assignment is required and neither default nor Viewer is active, report the configuration problem before persisting an account or consuming an invitation. Keep T13's import-specific rules separate.
- [ ] In `defaultRoleKey(roles): string | null`, return the active configured default, active Viewer or null. Remove the hard-coded Member initial value from the create form. In `UsersAdmin`, distinguish loading, failure and a successful empty result. On failure clear stale choices, show an error and Retry, and prevent submission until a successful reload. Track a deliberate selection separately. Omit the role from the request for automatic selection so the backend resolves it at submission. Without a fallback allow only an explicit valid choice.
- [ ] Replace the old implicit Member assertions in the helper, registration and user-creation tests. Parameterize omitted and null roles, configured active default, archived default with active Viewer, Viewer missing or archived without another default, and explicit active Member. Assert `roles_for_default_viewer_and_explicit_choice == ["architect", "viewer", "member"]` across the three successful cases. Check rejected requests leave the user count unchanged. Verify first-user Admin, existing users, a valid invitation and trusted SSO and proxy mappings when Viewer is unavailable.
- [ ] In Vitest cover default selection, no eligible fallback and a failed roles request after a prior successful load. Assert `expect(createRequests).toHaveLength(0)` until Retry succeeds. Then verify the automatic request omits role and a deliberate selection sends exactly the selected key. Test a role archived between display and submit, denied delegation and no implicit grant on error.

- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/core/test_permissions.py tests/api/test_roles.py tests/services/test_permission_service.py tests/services/test_seed.py tests/services/test_alembic_206_required_stakeholder_roles.py tests/services/test_alembic_230_approval_defaults.py tests/api/test_auth.py tests/api/test_users.py tests/api/test_auth_helpers.py tests/api/test_auth_sso_callback.py tests/api/test_auth_proxy.py tests/services/test_migration_apply_exact.py tests/services/test_migration_stage_and_apply.py
(cd frontend && npm run test:run -- src/features/admin/RolesAdmin.test.tsx src/features/admin/users/defaultRole.test.ts src/features/admin/UsersAdmin.test.tsx)
```

- [ ] Complete the independent review and commit T10 after fixes and rechecks.

### T11 · Enforce approval actions on each surface

**SPEC** · 2.3, bulk creation

**Visual references** · [Organization](../specs/2026-12-15-upstream-sync-design-assets/area-controls.html#organization), [Inventory](../specs/2026-12-15-upstream-sync-design-assets/area-controls.html#inventory).

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/cards.py`, `backend/app/services/card_write_service.py`, `backend/app/services/card_approval.py`, `backend/app/services/organization_chart.py`, `backend/app/schemas/card.py`, `frontend/src/components/ApprovalStatusBadge.tsx`, `frontend/src/features/cards/CardDetail.tsx`, `frontend/src/features/inventory/InventoryPage.tsx`, `mcp-server/turbo_ea_mcp/server.py`
- Targeted tests · `backend/tests/api/test_approval_mandatory.py`, `backend/tests/api/test_cards_bulk_create.py`, `backend/tests/services/test_card_write_service.py`, `frontend/src/components/ApprovalStatusBadge.test.tsx`, `frontend/src/features/inventory/InventoryPage.test.tsx`, `mcp-server/tests/test_write_tools_v2.py`, `frontend/e2e/approval-actions.spec.ts`, `mcp-server/tests/test_lifecycle_maintained.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/features/cards/` · `CardDetail.approvalReadiness.test.tsx`, `CardDetail.branches.test.tsx`, `CardDetail.fixes.test.tsx`, `CardDetail.mutation.test.tsx`, `CardDetailContent.relationLifecycles.test.tsx`, `CardDetailContent.tsx`, `approvalReasons.test.tsx`, `approvalReasons.ts`
  - `frontend/src/features/cards/sections/` · `HierarchySection.mutation.test.tsx`, `HierarchySection.tsx`, `RelationsSection.tsx`
  - `frontend/src/lib/` · `approvalBlock.test.ts`, `approvalBlock.ts`

**Interfaces** · Use T07 readiness separately from T10 actions. Add approval_actions: string[] on readable card responses used by detail and mass edit. Pass it to the badge instead of an all-actions canChange. Recheck each write. Use resolve_created_status(requested, has_permission, blockers) -> (status, reason) for REST and MCP bulk creation.

- [ ] Add or extend `test_bulk_order` in the relevant test file. Expected assertion

    `assert by_id(forward) == by_id(reverse) and (approved,skipped,revoked) == (6,3,1) and designer_response.status_code == 403 and before == after`

- [ ] Run the focused checks first and record the baseline.
- [ ] Cache role-wide decisions per type and subtype, not assignments across cards.
- [ ] Denied create writes nothing.
- [ ] Denied non-draft status falls back to DRAFT with approval_blocked and approval_downgraded.
- [ ] Only APPROVED needs readiness.
- [ ] Preserve authorized REJECTED and BROKEN, omit a manual Break action.
- [ ] Keep Excel semantics.
- [ ] Show eligible counts and per-row results.
- [ ] After acquiring the write lock re-read permissions, current assignments and subtype. Revoke a grant between preview and commit on a quality-ready card. Verify HTTP 403, unchanged status and no success notification. Also test a non-admin Organization custom grant that attempts to widen the exception.
- [ ] Check authorized and unauthorized REJECTED and BROKEN on incomplete cards in REST and MCP. In create_cards_bulk compare per-row downgrades and reasons. In transition_card_lifecycle check approval_refused, distinguish gate_checked=false from a successful gate and test a separate readiness failure.
- [ ] Update transition_card_lifecycle guidance, tool responses and backend tests, including a quality-ready Process Designer denial with unchanged status.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_approval_mandatory.py tests/api/test_cards_bulk_create.py tests/services/test_card_write_service.py
(cd mcp-server && python -m pytest tests/test_write_tools_v2.py tests/test_lifecycle_maintained.py)
(cd frontend && npm run test:run -- src/components/ApprovalStatusBadge.test.tsx src/features/inventory/InventoryPage.test.tsx)
```

- [ ] Complete the independent review and commit T11 after fixes and rechecks.

### T12 · Preserve extension contracts and test original packages

**SPEC** · 4.1

**Files**

- Inspect and adapt in AREA · `backend/app/services/extensions/sdk.py`, `backend/app/services/extensions/data_service.py`, `backend/app/services/extensions/contribution_guard.py`, `frontend/src/lib/extensionHost.tsx`, `backend/app/api/v1/extensions.py`
- Targeted tests · `backend/tests/services/test_extension_sdk.py`, `backend/tests/services/test_extension_sdk_bridges.py`, `backend/tests/services/test_extension_card_write_bridge.py`, `backend/tests/services/test_extension_native_reauthorization.py`, `frontend/src/lib/extensionHost.test.tsx`, `mcp-server/tests/test_extension_tools.py`

**Interfaces** · Prepare backend SDK 1.23 and keep UI host 1.19 advertised until T15. Expose backend 1.23 only once the server surface and compatibility checks pass. Merge AREA exports extension_context, ExtensionRequestContext, ExtensionBridgeError, CardRef, CoreQueryGateway, ApplicationCandidate, ResolvedCard. Keep existing import paths, major-version checks, plugin-owned data and host checks from T03 and T11. Retain backend import locations, add width helpers only when T15 lands.

- [ ] Add or extend `test_extension_compatibility` in the relevant test file. Expected assertion

    `assert sdk_version == '1.23' and all(imported_names) and hidden_ids.isdisjoint(candidate_ids) and rollback_events == []`

- [ ] Run the focused checks first and record the baseline.
- [ ] Preserve caller identity, subtype filtering, auditing, rollback and notification after commit.
- [ ] Load unchanged What-if 0.12.53, Organization 0.29.0, SWOT 1.0.0 in that order on synthetic instances with supported prerequisites.
- [ ] Open AS-IS and scenario diagrams, exercise descendant visibility, resolve permitted candidates and check persistence and refusals on reload.
- [ ] Record missing packages as unverified.
- [ ] Block release on incompatibility.
- [ ] No migration or disabling extensions.
- [ ] Defer host width helper exports and their UI acceptance to T15. Re-run the three package checks there.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_extension_sdk.py tests/services/test_extension_sdk_bridges.py tests/services/test_extension_card_write_bridge.py tests/services/test_extension_native_reauthorization.py
(cd mcp-server && python -m pytest tests/test_extension_tools.py)
(cd frontend && npm run test:run -- src/lib/extensionHost.test.tsx)
```

- [ ] Complete the independent review and commit T12 after fixes and rechecks.

### T13 · Transfer settings, policies, mappings and user roles

**SPEC** · 3.1–2, 1.4.11, 5.1

**Files**

- Inspect and adapt in AREA · `backend/app/services/workspace_io/applier.py`, `backend/app/services/workspace_io/exporter.py`, `backend/app/services/workspace_io/secrets.py`, `frontend/src/features/admin/WorkspaceTransferAdmin.tsx`, `backend/app/api/v1/ops.py`, `backend/app/services/workspace_io/entities.py`, `backend/app/services/workspace_io/remap.py`
- Targeted tests · `backend/tests/services/test_workspace_applier_exact.py`, `backend/tests/services/test_workspace_io_roundtrip.py`, `backend/tests/services/test_workspace_io_unit.py`, `backend/tests/services/test_workspace_missing_extensions.py`, `frontend/src/features/admin/WorkspaceTransferAdmin.test.tsx`, `backend/tests/services/test_extension_secrets.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/tests/api/` · `test_settings.py`

**Interfaces** · Consume T02–03, T07–12. Keep preview/apply and full/selective policy identical where supported. Use clean_policy_row for approval settings. Retain the current relation matching contract. Round-trip PPM links and use the exact SPEC mapping import matrix.

- [ ] Add or extend `test_viewer_fallback` in the relevant test file. Expected assertion

    `assert created_roles == ['member'] and missing_user_blocked and viewer_state in ('missing', 'archived') and destination_markers == original_markers and preview_writes == 0`

- [ ] Run the focused checks first and record the baseline.
- [ ] Exclude every dataQualityCanonicalRescoreDone marker on import and both exports.
- [ ] Keep connection data and secrets local.
- [ ] Preserve destination 3.2 mappings and local mapped subtype definitions, distinguish missing columns from explicit 4.0 clears.
- [ ] Retain active destination default.
- [ ] Normalize legacy templates without overwriting local grants.
- [ ] New users inactive.
- [ ] Keep explicitly requested active roles, else active Viewer only.
- [ ] If unavailable, block that account and continue.
- [ ] Parameterize missing and archived Viewer separately. Recheck at apply after changing availability since preview. Preserve active requested roles, report unresolved dependent assignments and retry after recovery without duplicate users. Ignore incoming archive and system flags.
- [ ] Report sorted distinct missing_extensions for absent or removed installations only.
- [ ] Keep selective import behaviour.
- [ ] Exercise preview with no writes, complete and selective rescoring and re-import.
- [ ] A blank policy switch preserves, a blank threshold clears, an invalid value is reported and skipped individually.
- [ ] Preserve 4.0 explicit blank semantics and keep instance-local native choices.
- [ ] Recompute derived fields and quality on all non-archived cards on full import (Organization for Admin only).
- [ ] Use §3.1 triggers on selective import.
- [ ] Show the extension link only for authorized users.
- [ ] Preserve type element, subtype override, relation, inverse and mode on 4.0 round trip.
- [ ] A blank Access mode means generic Access.
- [ ] Keep the destination’s viewpoint preferences.
- [ ] Recheck preview with marker absent, true and false.
- [ ] On selective import refresh all for cards, tags, relations, calculations or costs, only affected cards for stakeholder-only and none for settings alone.
- [ ] Missing 4.0 columns preserve existing destination values, new custom types get no inferred mapping.
- [ ] Blank inverse preserves, false disables.
- [ ] Clearing relationship clears mode and inverse.
- [ ] Skip invalid mappings as a unit with warning.
- [ ] Retain the destination’s mapped Legacy subtype when the source supplies only SaaS and Microservice.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_workspace_applier_exact.py tests/services/test_workspace_io_roundtrip.py tests/services/test_workspace_io_unit.py tests/services/test_workspace_missing_extensions.py tests/services/test_extension_secrets.py
(cd frontend && npm run test:run -- src/features/admin/WorkspaceTransferAdmin.test.tsx)
```

- [ ] Complete the independent review and commit T13 after fixes and rechecks.

### T14 · Deliver diagram tools on both MCP profiles

**SPEC** · 1.4.8, MCP inventory

**Files**

- Inspect and adapt in AREA · `mcp-server/turbo_ea_mcp/server.py`, `mcp-server/turbo_ea_mcp/api_client.py`, `backend/app/api/v1/diagrams.py`, `backend/app/api/v1/archimate.py`
- Targeted tests · `mcp-server/tests/test_archimate_tools.py`, `mcp-server/tests/test_write_tools_dryrun_align.py`, `mcp-server/tests/test_write_tools_v2.py`, `backend/tests/api/test_archimate_api.py`, `backend/tests/api/test_diagrams.py`

**Interfaces** · T03, T06 and T08 supply authorized REST. Keep get_archimate_mapping() 3.2-only with reversed and access. Use list_card_types(), get_relation_types(type_key='') and matching resources for 4.0. Add optional notation to create_diagram, default Standard on omitted legacy calls. Route explicit 4.0 to Draw.io and 3.2 to create_archimate_diagram with exchange_xml and viewpoint_key. Append notation after all existing arguments, with only standard and archimate accepted. Reject wrong-editor XML even if no format marker exists. Keep the native format archimate-exchange-3.1.

- [ ] Add or extend `test_one_editor` in the relevant test file. Expected assertion

    `assert writes_after_preview == 0 and selected_tools == ['create_archimate_diagram'] and wrong_editor_calls == 0 and read_count_per_update == 1`

- [ ] Run the focused checks first and record the baseline.
- [ ] Apply the decision table and recovery sequence in SPEC 653–693. Test schema discovery and text fallback on both hosts, cancellation, unsupported old servers and each supported destination. Pass `notation` as `standard` or `archimate` for Draw.io. An omitted argument preserves legacy Standard. No additional confirmation token for a single diagram.
- [ ] Ask before generating XML when ambiguous.
- [ ] Never generate two diagrams.
- [ ] Restrict listing by kind.
- [ ] Check current kind once before each update including name-only.
- [ ] Refuse filtered native edits, keep expected_digest after Sync.
- [ ] Metadata PATCH omits data. Update TestUpdateDiagramKeepsItsSettings in `mcp-server/tests/test_write_tools_v2.py` to expect one authorized read even on rename. Test standalone validation when Studio is off and a commit refused after a valid preview.
- [ ] Preserve Draw.io data keys except xml and card_refs on XML replacement.
- [ ] Preview dry_run=True, validate native XML without granting write permission, stop on backend_ignored_dry_run.
- [ ] Confirm and submit once.
- [ ] Reconcile uncertain commits by ID and history.
- [ ] No automatic retry. Implement the entire MCP acceptance matrix at SPEC 822–826. Verify a legacy server without 4.0, text fallback, authorized catalogue reads with Studio off, denial at commit after viewpoint revocation, archimate_access_mode in the 4.0 relation tool and resource, type inheritance in both type surfaces, unchanged 3.2 response and no new revision after dry run.
- [ ] Verify the resource URIs turbo-ea://types and turbo-ea://relation-types, list_diagrams default drawio versus archimate and all, get_diagram, get_archimate_mapping and list_viewpoints.
- [ ] Preserve batch_id, kept_data_keys and get_change_history recovery.
- [ ] The MCP server owns XML format detection before previews and commits.
- [ ] Reject native XML passed as Draw.io without a format marker.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_archimate_api.py tests/api/test_diagrams.py
(cd mcp-server && python -m pytest tests/test_archimate_tools.py tests/test_write_tools_dryrun_align.py tests/test_write_tools_v2.py)
```

- [ ] Complete the independent review and commit T14 after fixes and rechecks.

### T15 · Unify width persistence and contrast

**SPEC** · 8.4, 9

**Files**

- Inspect and adapt in AREA · `frontend/src/components/grid/useColumnFreeze.ts`, `frontend/src/features/inventory/InventoryPage.tsx`, `frontend/src/features/inventory/InventoryFilterSidebar.tsx`, `frontend/src/features/ea-delivery/AdrGrid.tsx`, `frontend/src/features/admin/UsersAdmin.tsx`, `frontend/src/features/grc/risk/RiskFilterSidebar.tsx`, `frontend/src/theme/tokens.ts`, `frontend/src/lib/extensionHost.tsx`, `frontend/UI_GUIDELINES.md`, `frontend/src/theme/index.ts`, `frontend/src/features/reports/heatScale.ts`, `frontend/src/features/diagrams/DiagramsPage.tsx`
- Reuse from upstream · `frontend/src/components/grid/columnWidths.ts`, `frontend/src/components/grid/useColumnWidths.ts`, `frontend/src/components/grid/TruncatedText.tsx`, `frontend/src/components/grid/ColumnsResetMenu.tsx`, `frontend/src/hooks/useReadableColor.ts`
- Targeted tests · `frontend/src/components/grid/columnWidths.test.ts`, `frontend/src/components/grid/useColumnWidths.test.tsx`, `frontend/src/features/inventory/InventoryWidthPersistence.test.tsx`, `frontend/src/features/ea-delivery/AdrGrid.test.tsx`, `frontend/src/hooks/useReadableColor.test.tsx`, `frontend/src/features/grc/risk/RiskFilterSidebar.test.tsx`, `frontend/e2e/grid-hover-title.spec.ts`, `frontend/src/features/ea-delivery/initiatives/InitiativeWorkspace.test.tsx`, `frontend/src/components/grid/useColumnWidths.sourceScan.test.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/components/` · `AiSuggestPanel.tsx`, `CardLogoAvatar.test.tsx`, `CardLogoAvatar.tsx`, `EolLinkSection.tsx`, `IconPicker.test.tsx`, `IconPicker.tsx`, `OriginChip.test.tsx`, `OriginChip.tsx`, `SearchDialog.tsx`
  - `frontend/src/components/filters/` · `stateChipSx.test.ts`, `stateChipSx.ts`
  - `frontend/src/components/grid/` · `ColumnsResetMenu.test.tsx`, `TruncatedText.test.tsx`, `cellHoverTitle.test.ts`, `cellHoverTitle.ts`, `freezeHeaderTemplate.integration.test.tsx`, `truncatedTitle.ts`, `useColumnFreeze.test.tsx`, `useColumnOrder.ts`, `useColumnWidths.integration.test.tsx`, `useColumnWidths.sourceScan.test.ts`
  - `frontend/src/features/admin/` · `AuditLogChangesTab.test.tsx`, `AuditLogChangesTab.tsx`, `AuditLogFilterSidebar.test.tsx`, `AuditLogFilterSidebar.tsx`, `AuthAdmin.tsx`, `CardLayoutEditor.tsx`, `CustomEolFilterSidebar.test.tsx`, `CustomEolFilterSidebar.tsx`, `CustomEolProductsGrid.test.tsx`, `CustomEolProductsGrid.tsx`, `SecurityLogAdmin.test.tsx`, `SecurityLogAdmin.tsx`, `SecurityLogEntryDrawer.test.tsx`, `SecurityLogEntryDrawer.tsx`, `SecurityLogFilterSidebar.test.tsx`, `SecurityLogFilterSidebar.tsx`, `UsersAdmin.test.tsx`, `UsersFilterSidebar.test.tsx`, `UsersFilterSidebar.tsx`, `WebPortalsAdmin.tsx`, `customEolGridModel.test.ts`, `customEolGridModel.ts`, `securityLogDetails.test.ts`, `securityLogDetails.ts`
  - `frontend/src/features/admin/users/` · `BulkRoleDialog.tsx`
  - `frontend/src/features/cards/sections/` · `DescriptionSection.tsx`, `HistoryTab.tsx`
  - `frontend/src/features/ea-delivery/` · `ADRPreview.test.tsx`, `ADRPreview.tsx`, `AdrFilterSidebar.test.tsx`, `AdrFilterSidebar.tsx`, `AdrGrid.branches.test.tsx`, `AdrGrid.mutation.test.tsx`, `adrGridPrefs.ts`
  - `frontend/src/features/ea-delivery/collab/` · `VersionChangesPane.test.tsx`, `VersionChangesPane.tsx`
  - `frontend/src/features/ea-delivery/initiatives/` · `InitiativeTreeSidebar.test.tsx`, `InitiativeTreeSidebar.tsx`, `InitiativesTab.test.tsx`
  - `frontend/src/features/grc/compliance/` · `ComplianceFilterSidebar.test.tsx`, `ComplianceFilterSidebar.tsx`, `ComplianceGrid.test.tsx`, `ComplianceGrid.tsx`
  - `frontend/src/features/grc/governance/` · `DecisionsPanel.test.tsx`, `DecisionsPanel.tsx`, `PrinciplesPanel.tsx`
  - `frontend/src/features/grc/risk/` · `RiskRegisterPage.test.tsx`, `RiskRegisterPage.tsx`
  - `frontend/src/features/inventory/` · `InventoryFilterSidebar.test.tsx`, `InventoryPage.test.tsx`, `InventoryPage.workflows.test.tsx`, `InventoryQueryMatches.test.tsx`, `relationColumns.test.ts`, `relationColumns.ts`
  - `frontend/src/features/reports/` · `CapabilityMapReport.fixes.test.tsx`, `CapabilityMapReport.part1.mutation.test.tsx`, `CapabilityMapReport.part2.mutation.test.tsx`, `CapabilityMapReport.tsx`, `EaDeliveryReport.test.tsx`, `EaDeliveryReport.tsx`, `EolReport.mutation.test.tsx`, `EolReport.tsx`, `PortfolioReport.test.tsx`, `PortfolioReport.tsx`, `ProcessMapReport.mutation.test.tsx`, `ProcessMapReport.tsx`, `SavedReportsPage.tsx`, `heatScale.test.ts`, `portfolioHelpers.test.ts`, `portfolioHelpers.ts`
  - `frontend/src/features/surveys/` · `SurveyRespond.test.tsx`, `SurveyRespond.tsx`
  - `frontend/src/features/turbolens/` · `TurboLensArchitect.tsx`, `TurboLensDuplicates.tsx`
  - `frontend/src/` · `globals.d.ts`
  - `frontend/src/lib/` · `color.test.ts`, `color.ts`, `extensionSavedReport.test.tsx`, `linkify.test.ts`, `linkify.ts`
  - `frontend/src/test/` · `mxGraphFake.ts`, `setup.ts`
  - `frontend/src/theme/` · `buildTheme.test.ts`
  - `frontend/src/types/` · `index.ts`
  - `frontend/` · `vite.config.ts`

**Interfaces** · Keep upstream columnWidths helpers and useColumnWidths. Snapshot carries sorting only after legacy width migration. Reuse AREA bookmark layout, role filtering and stable IDs. Document the width rule in the existing guidelines with approval.

- [ ] Wire useColumnWidths into `frontend/src/features/ppm/PpmRiskGrid.tsx` and `frontend/src/features/admin/ResourcesAdmin.tsx` here for the all-grid source scan. T16 adds the permission-aware counts and T17 the file previews. Never exclude grids from the scan.
- [ ] Apply the contrast changes in `frontend/src/features/ea-delivery/initiatives/InitiativeWorkspace.tsx` and verify `frontend/src/features/ea-delivery/initiatives/InitiativeWorkspace.test.tsx` here and again in T26.
- [ ] Add or extend `test_width_after_rebuild` in the relevant test file. Expected assertion

    `expect([afterSort.width,afterReopen.width,resizeWrites,hiddenEmailRendered]).toEqual([216,216,0,false])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Handle drag completion, partial resets, frozen columns, saved views and removed columns.
- [ ] Keep explicit widths separate from layout, avoid server writes on drag.
- [ ] Apply the complete §9 table including risk, resources, audit, user, diagram and collaboration views.
- [ ] Preserve withheld emails, read-only menus, extension rendering and sort through rebuilds.
- [ ] Check hover only for clipped content, keyboard access, both themes and frozen/scrollable header alignment.
- [ ] Expose ColumnsResetMenu, useColumnWidths, TruncatedText and titleWhenTruncated through the T12 host following upstream loadAgGrid(). Test the helpers, recheck all three unchanged packages and only then advertise UI 1.47. If any check fails, keep 1.19 and fix the compatibility issue first.
- [ ] Preserve renderCardMenu guard on filtered native diagrams.
- [ ] A saved Owner width of 180 overrides local 300 without affecting Reference 250.
- [ ] For turboea_inventory only persist completed manual widths, ignore auto sizing, retain pending view preferences on reset of visibility alone.
- [ ] Run these checks and the related cases in the additional paths.

```bash
(cd frontend && npm run test:run -- src/components/grid/columnWidths.test.ts src/components/grid/useColumnWidths.test.tsx src/features/inventory/InventoryWidthPersistence.test.tsx src/features/ea-delivery/AdrGrid.test.tsx src/hooks/useReadableColor.test.tsx src/features/grc/risk/RiskFilterSidebar.test.tsx src/lib/extensionHost.test.tsx src/components/grid/useColumnWidths.sourceScan.test.ts src/features/ea-delivery/initiatives/InitiativeWorkspace.test.tsx)
```

- [ ] Complete the independent review and commit T15 after fixes and rechecks.

### T16 · Limit the PPM risk chooser to permitted columns

**SPEC** · 5.2

**Files**

- Inspect and adapt in AREA · `frontend/src/features/ppm/PpmRiskGrid.tsx`, `frontend/src/features/ppm/PpmRiskFilterSidebar.tsx`, `frontend/src/features/ppm/ppmRiskModel.ts`, `frontend/src/features/ppm/PpmRiskTab.tsx`
- Targeted tests · `frontend/src/features/ppm/PpmRiskGrid.test.tsx`, `frontend/src/features/ppm/PpmRiskFilterSidebar.test.tsx`, `frontend/src/features/ppm/ppmRiskModel.test.ts`, `frontend/e2e/ppm-risk-access.spec.ts`, `frontend/src/features/ppm/PpmRiskGrid.persistence.test.tsx`, `frontend/src/features/ppm/PpmRiskTab.test.tsx`

**Interfaces** · Use T15 and pass readOnly from the current initiative canEdit. Retain turboea.ppmRisks.prefs.

- [ ] Add or extend `test_risk_columns` in the relevant test file. Expected assertion

    `expect([reader.visible,reader.total,editor.visible,editor.total]).toEqual([5,7,6,8])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Remove Actions and mutating controls for readers before applying stored layout.
- [ ] Use the same permitted columns for visible count, Select all and defaults.
- [ ] Switching initiatives cannot discard preferences.
- [ ] Keep export, editing checks and saved widths.
- [ ] Verify old settings containing Actions cannot expose it.
- [ ] Run these checks and the related cases in the additional paths.

```bash
(cd frontend && npm run test:run -- src/features/ppm/PpmRiskGrid.test.tsx src/features/ppm/PpmRiskFilterSidebar.test.tsx src/features/ppm/ppmRiskModel.test.ts src/features/ppm/PpmRiskGrid.persistence.test.tsx src/features/ppm/PpmRiskTab.test.tsx)
```

- [ ] Complete the independent review and commit T16 after fixes and rechecks.

### T17 · Preview files without enabling uploads

**SPEC** · 6.1

**Files**

- Inspect and adapt in AREA · `frontend/src/features/cards/sections/ResourcesTab.tsx`, `frontend/src/features/admin/ResourcesAdmin.tsx`, `frontend/src/features/ea-delivery/DecisionFilesSection.tsx`
- Reuse from upstream · `frontend/src/components/filePreview/FilePreviewDialog.tsx`, `frontend/src/lib/fileDownload.ts`, `frontend/src/lib/filePreview.ts`, `frontend/src/components/filePreview/sheetData.ts`
- Targeted tests · `frontend/src/components/filePreview/FilePreviewDialog.test.tsx`, `frontend/src/lib/filePreview.test.ts`, `frontend/src/components/filePreview/sheetData.test.ts`, `frontend/src/components/filePreview/pdfZoom.test.ts`, `frontend/e2e/file-preview.spec.ts`, `backend/tests/api/test_file_attachments.py`, `backend/tests/api/test_adr_files.py`, `backend/tests/api/test_document_images.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/components/filePreview/` · `ImagePreview.test.tsx`, `ImagePreview.tsx`, `PdfPreview.test.tsx`, `PdfPreview.tsx`, `PreviewLoading.tsx`, `PreviewUnavailable.tsx`, `SheetPreview.test.tsx`, `SheetPreview.tsx`, `TextPreview.test.tsx`, `TextPreview.tsx`, `delimitedText.test.ts`, `delimitedText.ts`, `pdfZoom.ts`, `pdfjs.test.ts`, `pdfjs.ts`
  - `frontend/src/features/admin/` · `ResourcesAdmin.page.test.tsx`, `ResourcesFilterSidebar.test.tsx`, `ResourcesFilterSidebar.tsx`
  - `frontend/src/features/cards/sections/` · `ResourcesTab.test.tsx`
  - `frontend/src/features/ea-delivery/` · `DecisionFilesSection.test.tsx`
  - `frontend/src/lib/` · `fileDownload.test.ts`

**Interfaces** · Reuse T01 dependencies, stored MIME and authorized download routes. Keep all three entry points and independent download. Only supported MIME types from §6.1 get Preview.

- [ ] Add or extend `test_preview_revoked` in the relevant test file. Expected assertion

    `expect([requestsOnReopen,visiblePriorBytes,uploadEnabled]).toEqual([1,false,false])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Render text inertly and SVG as image.
- [ ] Use local PDF worker and spreadsheet helpers.
- [ ] Enforce 1 MiB text, 8 MiB delimited decoding, 1000 rows and 100 columns with visible truncation.
- [ ] DOCX and PPTX remain download-only.
- [ ] Test disabled uploads, unreadable content, fast switching, closing, revocation between opens and removal.
- [ ] Revoke stale URLs and ignore obsolete responses.
- [ ] Include keyboard dismissal. Use isolated synthetic fixtures with uploads on and off without changing deployment settings. backend-dev verifies the three authenticated routes for T17–18 with matching, mismatched and revoked access. Re-run the same backend cases after T18 alongside mcp-dev’s HTTP client tests.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_file_attachments.py tests/api/test_adr_files.py tests/api/test_document_images.py
(cd frontend && npm run test:run -- src/components/filePreview/FilePreviewDialog.test.tsx src/lib/filePreview.test.ts src/components/filePreview/sheetData.test.ts src/components/filePreview/pdfZoom.test.ts)
```

- [ ] Complete the independent review and commit T17 after fixes and rechecks.

### T18 · Gate the four MCP file tools

**SPEC** · 6.2, 12.2

**Files**

- Inspect and adapt in AREA · `mcp-server/turbo_ea_mcp/config.py`, `mcp-server/turbo_ea_mcp/server.py`, `mcp-server/turbo_ea_mcp/api_client.py`, `mcp-server/pyproject.toml`
- Reuse from upstream · `mcp-server/turbo_ea_mcp/file_text.py`, `mcp-server/turbo_ea_mcp/file_text_worker.py`
- Targeted tests · `mcp-server/tests/test_file_tools.py`, `mcp-server/tests/test_file_text.py`, `mcp-server/tests/test_file_text_worker.py`, `mcp-server/tests/test_api_client_http.py`, `mcp-server/tests/test_config.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `mcp-server/tests/` · `file_samples.py`

**Interfaces** · Reuse current routes as the caller. Expose get_card_files(card_id), read_card_file(card_id, file_id, offset=0, max_chars=20000), read_adr_file(adr_id, file_id, offset=0, max_chars=20000), get_document_image(document_type,image_id). Keep get_card_documents for links. Use MCP_FILE_CONTENT_ENABLED=false on absence. Keep the four registrations discoverable.

- [ ] Add or extend `test_disabled_content` in the relevant test file. Expected assertion

    `assert summary['error'] == 'file_reading_disabled' and byte_requests == 0 and authorized_metadata and builtin_count == 94`

- [ ] Run the focused checks first and record the baseline.
- [ ] Return file_reading_disabled before fetching bytes for the three content tools when off.
- [ ] Check authentication, card, subtype, documents.view, adr.view or soaw.view on every window as appropriate.
- [ ] Deny mismatches, missing files and revoked access.
- [ ] Preserve next_offset, 20000 default characters, 50000 cap, 3145728 image bytes and 512 MiB worker.
- [ ] Keep metadata and existing text routes independent. Cover `get_card_documents`, `get_adr` and `list_soaws` hints with both switch values. Use the existing authenticated API client and test metadata responses for authorized and inaccessible resources.
- [ ] Cover damaged DOCX, notes, unsupported images and scanned PDF without OCR.
- [ ] Recount built-ins after T09, T11, T12 and T14.
- [ ] Simulate revocation after offset zero and assert that the second fetch returns no bytes and preserves no cached data.
- [ ] Run these checks and the related cases in the additional paths.

```bash
(cd mcp-server && python -m pytest tests/test_file_tools.py tests/test_file_text.py tests/test_file_text_worker.py tests/test_api_client_http.py tests/test_config.py)
```

- [ ] Complete the independent review and commit T18 after fixes and rechecks.

### T19 · Extend the dashboard catalogue and renderer

**SPEC** · 7.1

**Files**

- Inspect and adapt in AREA · `backend/app/services/dashboard_defaults.py`, `backend/app/services/dashboard_query.py`, `backend/app/services/dashboard_service.py`, `frontend/src/components/charts/EChart.tsx`, `frontend/src/features/dashboard/charts/buildOption.ts`, `frontend/src/features/dashboard/widgets/chartConfig.ts`, `frontend/src/features/dashboard/customize/WidgetConfigDialog.tsx`, `frontend/src/features/dashboard/customize/widgetConfigModel.ts`
- Targeted tests · `backend/tests/services/test_dashboard_defaults.py`, `backend/tests/services/test_dashboard_service.py`, `frontend/src/components/charts/EChart.test.tsx`, `frontend/src/features/dashboard/charts/buildOption.test.ts`, `frontend/src/features/dashboard/widgets/ChartWidget.test.tsx`, `frontend/src/features/dashboard/customize/WidgetConfigDialog.test.tsx`, `frontend/src/features/dashboard/RecentActivity.test.tsx`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `backend/app/api/v1/` · `dashboards.py`
  - `backend/tests/api/` · `test_dashboards.py`
  - `frontend/src/features/dashboard/charts/` · `dimensions.test.ts`, `dimensions.ts`, `renderGuard.test.ts`
  - `frontend/src/features/dashboard/customize/` · `catalogue.test.ts`, `catalogue.ts`, `widgetConfigModel.test.ts`
  - `frontend/src/features/dashboard/customize/sections/` · `FiltersSection.test.tsx`, `LeaderboardSection.test.tsx`, `PresentationSection.test.tsx`, `PresentationSection.tsx`, `QuerySection.test.tsx`, `QuerySection.tsx`, `SankeySection.test.tsx`, `SourceForm.test.tsx`
  - `frontend/src/features/dashboard/` · `formatActivityEvent.test.ts`, `formatActivityEvent.ts`, `queryProblems.test.ts`, `queryProblems.ts`
  - `frontend/src/features/dashboard/widgets/` · `ChartWidget.tsx`, `chartConfig.test.ts`
  - `frontend/src/features/turbolens/` · `TurboLensDashboard.tsx`

**Interfaces** · Use T01. Reuse existing query results for radar, stacked_bar and area. Keep stacked_column, all existing IDs, role restrictions, settings, timeModel and insert-only seeds.

- [ ] Add or extend `test_dashboard_upgrade` in the relevant test file. Expected assertion

    `expect([afterUpgrade,smallRadar.kind,series.length]).toEqual([savedLayout,'bar',6])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Register components once. Include RadarChart, RadarComponent and TitleComponent only where not already registered.
- [ ] Enforce the §7.1 dimension matrix, small radar fallback and six polygon limit.
- [ ] Keep labels and drill-through, saved widget rendering, zero values and empty/error states.
- [ ] Verify unchanged serialized dashboard after upgrade for each of the ten existing kinds. Seed the quality leaderboard, quality radar and Application TIME donut only for new or explicitly reset Overview. Omit the donut when Application or timeModel is unavailable. Skip unresolved queries.
- [ ] Complete the sixteen kinds through T20–22.
- [ ] Cover Recent Activity links to authorized diagrams from T08.
- [ ] No radar drill. Until T20–22 land, expose only chart kinds with registered renderers and working endpoints. Keep each later widget’s catalogue, query validation and renderer changes together.
- [ ] Horizontal stacks require two dimensions, preserve vertical stacks.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_dashboard_defaults.py tests/services/test_dashboard_service.py
(cd frontend && npm run test:run -- src/components/charts/EChart.test.tsx src/features/dashboard/charts/buildOption.test.ts src/features/dashboard/widgets/ChartWidget.test.tsx src/features/dashboard/customize/WidgetConfigDialog.test.tsx src/features/dashboard/RecentActivity.test.tsx)
```

- [ ] Complete the independent review and commit T19 after fixes and rechecks.

### T20 · Plot cost-aware bubbles

**SPEC** · 7.2

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/dashboards.py`, `frontend/src/features/dashboard/charts/buildOption.ts`
- Reuse from upstream · `backend/app/services/dashboard_points.py`, `frontend/src/features/dashboard/customize/sections/BubbleSection.tsx`
- Targeted tests · `backend/tests/services/test_dashboard_points.py`, `backend/tests/api/test_dashboards_points.py`, `frontend/src/features/dashboard/customize/sections/BubbleSection.test.tsx`, `frontend/src/features/dashboard/charts/buildOption.test.ts`

**Interfaces** · GET /dashboards/points consumes T19 query fields. Reuse run_points and keep_top(points, top). Require reports.ea_dashboard and costs.view for cost on X, Y or size.

- [ ] Add or extend `test_points_visibility` in the relevant test file. Expected assertion

    `assert visible_ids == [zero_axis_id] and hidden_id not in results and forbidden_cost_statuses == [403,403,403]`

- [ ] Run the focused checks first and record the baseline.
- [ ] Apply AREA visibility to cards and both ends of active relations.
- [ ] Use AREA fiscal eligibility and stored Initiative values, no second PPM slicing.
- [ ] Keep zero axes, drop missing axes.
- [ ] Respect global cost rights even for stakeholder grants.
- [ ] Sort size descending with null last, X descending then ID, limit 1–500 with default 100.
- [ ] Verify click-through. Expect a response with dimension_2, points, labels and total, plus folded counts when truncated. Keep the upstream points schema while applying the fork cost filters.
- [ ] Use minimum diameter for missing size without a fabricated tooltip value. Keep labels restricted to the displayed subset, report total before truncation and test costBudget and costActual against the existing AREA dashboard.
- [ ] Keep percentage axes at 0–100.
- [ ] Check portfolio costs.view first, then AREA bulk cost access once for candidates before label generation, totals, ranking and top truncation even for size alone.
- [ ] Test hidden high-cost record and zero-cost Initiative.
- [ ] Use metric_field for X, y for Y and group_by_2 for colour.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_dashboard_points.py tests/api/test_dashboards_points.py
(cd frontend && npm run test:run -- src/features/dashboard/customize/sections/BubbleSection.test.tsx src/features/dashboard/charts/buildOption.test.ts)
```

- [ ] Complete the independent review and commit T20 after fixes and rechecks.

### T21 · Count visible daily updates

**SPEC** · 7.3

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/dashboards.py`, `frontend/src/components/charts/EChart.tsx`
- Reuse from upstream · `backend/app/services/dashboard_calendar.py`, `frontend/src/features/dashboard/customize/sections/CalendarSection.tsx`
- Targeted tests · `backend/tests/services/test_dashboard_calendar.py`, `backend/tests/api/test_dashboards_calendar.py`, `frontend/src/features/dashboard/customize/sections/CalendarSection.test.tsx`

**Interfaces** · GET /dashboards/calendar uses run_calendar, CalendarComponent and 92 UTC days by default including today. Preserve the existing monthly EOL chart.

- [ ] Add or extend `test_calendar_distinct` in the relevant test file. Expected assertion

    `assert [monday,tuesday,period_total] == [1,2,2] and len(default_rows) == 92`

- [ ] Run the focused checks first and record the baseline.
- [ ] Use only the seven §7.3 event prefixes.
- [ ] Include readable archived cards.
- [ ] Apply the same current module, stakeholder, subtype and related-card restrictions to daily and overall distinct counts.
- [ ] Include missing days as zeros, start weeks Monday and check UTC rollover across two viewer zones.
- [ ] Exercise events card., card_logo., relation., tag., stakeholder., document. and file. with archived visible cards and a hidden related endpoint.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_dashboard_calendar.py tests/api/test_dashboards_calendar.py
(cd frontend && npm run test:run -- src/features/dashboard/customize/sections/CalendarSection.test.tsx)
```

- [ ] Complete the independent review and commit T21 after fixes and rechecks.

### T22 · Map locations without double counting headcount

**SPEC** · 7.4

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/dashboards.py`, `frontend/src/features/dashboard/widgets/ChartWidget.tsx`
- Reuse from upstream · `backend/app/services/dashboard_places.py`, `backend/app/services/geo_gazetteer.py`, `backend/app/services/data/gazetteer.tsv.gz`, `frontend/src/features/dashboard/customize/sections/MapSection.tsx`, `frontend/src/components/charts/worldMap.ts`
- Inspect and adapt in AREA · `backend/app/services/dashboard_service.py`, `backend/app/services/card_read_scope.py`, `backend/app/api/v1/cards.py`, `frontend/src/features/dashboard/Dashboard.tsx`
- Targeted tests · `backend/tests/api/test_dashboards.py`, `frontend/src/features/dashboard/Dashboard.test.tsx`, `backend/tests/api/test_dashboards_places.py`, `backend/tests/services/test_dashboard_places.py`, `backend/tests/services/test_geo_gazetteer.py`, `frontend/src/features/dashboard/charts/buildMap.test.ts`, `frontend/src/features/dashboard/widgets/ChartWidget.map.test.tsx`, `frontend/src/features/dashboard/customize/sections/MapSection.test.tsx`, `frontend/e2e/dashboard-sync.spec.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/scripts/` · `gen-gazetteer.mjs`

**Interfaces** · GET /dashboards/places uses run_places, local Gazetteer and T01 world map. Return only permitted paths and samples. Use T19 widget persistence.

- [ ] Add or extend `test_incomplete_tree` in the relevant test file. Expected assertion

    `assert totals_for_complete_partial_empty_children == [100,60,100] and hidden_ancestor not in response_paths`

- [ ] Run the focused checks first and record the baseline.
- [ ] Apply reports.ea_dashboard and bulk AREA module, subtype, inherited and active-card checks before resolving any branch. For cost size apply both T20 checks and fiscal rules before selecting descendants, samples, markers or totals.
- [ ] In dashboard serialization for every reader including managers, omit unreadable saved branches. Return a per-widget availability marker outside persisted configuration. Show the map unavailable, without a fallback request. Reject ambiguous paths. Never leak a hidden ancestor through picker, response, tooltip or error.
- [ ] On full widget PATCH match the prior entry by dashboard and stable widget ID, recheck actual permissions, retain the previous server-side branch when unavailable and reject unauthorized filter replacement. Ignore client availability flags. Reject ambiguous widget identity. Never persist a redacted projection over a saved filter.
- [ ] Test an unauthorized dashboard manager loading the widget, moving another widget and saving the entire layout. Assert `private_path not in manager_response and unfiltered_requests == 0 and authorized_reopen_filter == original_filter`. Repeat with revocation between GET and PATCH.
- [ ] Resolve ambiguous and unmatched places as §7.4 specifies.
- [ ] Count mode includes every eligible placed card.
- [ ] Numeric mode excludes any parent with a placed numeric descendant across all locations.
- [ ] Zero counts as numeric.
- [ ] No residual allocation.
- [ ] E2E covers reopening all six new widget types without overwriting existing layouts.
- [ ] Use first city, separate missing from unresolved, show lower precision for countries, reject unknown cities paired only with short codes.
- [ ] Single-card dots alone can open a card.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_dashboards.py tests/api/test_dashboards_places.py tests/services/test_dashboard_places.py tests/services/test_geo_gazetteer.py
(cd frontend && npm run test:run -- src/features/dashboard/Dashboard.test.tsx src/features/dashboard/charts/buildMap.test.ts src/features/dashboard/widgets/ChartWidget.map.test.tsx src/features/dashboard/customize/sections/MapSection.test.tsx)
```

- [ ] Complete the independent review and commit T22 after fixes and rechecks.

### T23 · Block denied workbook references before submission

**SPEC** · 8.1

**Files**

- Inspect and adapt in AREA · `frontend/src/features/inventory/importReferenceCards.ts`, `frontend/src/features/inventory/excelImport.ts`, `frontend/src/features/inventory/ImportDialog.tsx`, `backend/app/api/v1/cards.py`
- Targeted tests · `frontend/src/features/inventory/importReferenceCards.test.ts`, `frontend/src/features/inventory/excelImport.validate.test.ts`, `frontend/src/features/inventory/ImportDialog.test.tsx`, `backend/tests/api/test_cards_bulk_read_scope.py`, `frontend/e2e/inventory-transfer.spec.ts`

**Interfaces** · Keep AREA #131 reference loading and #136 stakeholder handling. Propagate withheld_ids from every lookup to workbook validation. Retain the API distinction between withheld and absent.

- [ ] Add or extend `test_withheld_parent` in the relevant test file. Expected assertion

    `expect([validRowsSent,invalidRowsSent,errors[0].column,containsHiddenName]).toEqual([0,0,'parent_id',false])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Resolve all pages outside grid filters, explicit archived IDs and ancestor chains.
- [ ] Fail on lookup failure.
- [ ] Block the entire workbook on explicit denied id or parent_id regardless of parent_path.
- [ ] Return only generic sheet, row and column information.
- [ ] Keep cross-instance warning and confirmation on genuinely unmatched IDs.
- [ ] Retain stakeholder columns omitted or partly unresolved and clear genuine blanks. Preserve cross-instance confirmation for missing IDs and the distinction between unreturned hidden types and explicit denials.
- [ ] Exercise the original Excel status path independently from T11.
- [ ] Include T13 transfer alerts in isolated browser coverage.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_cards_bulk_read_scope.py
(cd frontend && npm run test:run -- src/features/inventory/importReferenceCards.test.ts src/features/inventory/excelImport.validate.test.ts src/features/inventory/ImportDialog.test.tsx)
```

- [ ] Complete the independent review and commit T23 after fixes and rechecks.

### T24 · Refresh quality once for real formula changes

**SPEC** · 8.2–3

**Files**

- Inspect and adapt in AREA · `backend/app/services/calculation_engine.py`, `backend/app/api/v1/calculations.py`, `backend/app/services/data_quality.py`, `frontend/src/features/admin/calculationRunReport.ts`, `frontend/src/features/admin/CalculationsAdmin.tsx`
- Targeted tests · `backend/tests/services/test_calculation_engine.py`, `backend/tests/services/test_calculation_run_tally.py`, `backend/tests/services/test_calculation_fill.py`, `backend/tests/api/test_calculations.py`, `frontend/src/features/admin/CalculationsAdmin.test.tsx`, `frontend/e2e/calculations-fill-when-empty.spec.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/features/admin/` · `CalculationsAdmin.page.test.tsx`

**Interfaces** · Pass a set of changed card IDs from manual ordinary evaluations with wrote=true to the existing targeted score refresh in T07. Keep the report and audit schema unchanged.

- [ ] Add or extend `test_manual_changes` in the relevant test file. Expected assertion

    `assert rescored == {changed_id} and after_score == 80 and no_op_approval == prior_approval and copied_fill_count == 1`

- [ ] Run the focused checks first and record the baseline.
- [ ] Deduplicate IDs, flush formula writes, then score before commit in the same transaction. Assert rollback of both values and scores on error. Test zero, explicit clear, multiple writes on one card and empty set.
- [ ] No score update for equal, failed, inaccessible or untouched results.
- [ ] Preserve fill changes and score a filled card again only if later changed.
- [ ] Keep dates and approvals on maintenance alone.
- [ ] Use the exact two English empty-run messages in §8.2 and distinguish fill-only success, partial errors and failed request in UI and copied report.
- [ ] Verify a ten-field 70 to 80 case with no other weights.
- [ ] Use the literal strings “No active cards were available to you for this calculation.” and “No formula ran on the available cards. Check whether rules are active and whether any target fields need filling.”
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_calculation_engine.py tests/services/test_calculation_run_tally.py tests/services/test_calculation_fill.py tests/api/test_calculations.py
(cd frontend && npm run test:run -- src/features/admin/CalculationsAdmin.test.tsx)
```

- [ ] Complete the independent review and commit T24 after fixes and rechecks.

### T25 · Render the right BPMN links in each revision

**SPEC** · 10.1

**Files**

- Inspect and adapt in AREA · `frontend/src/features/bpm/BpmnViewer.tsx`, `frontend/src/features/bpm/ProcessFlowTab.tsx`, `frontend/src/features/bpm/ProcessNavigator.tsx`, `frontend/src/features/bpm/linkDots.ts`
- Targeted tests · `frontend/src/features/bpm/linkDots.test.ts`, `frontend/src/features/bpm/ProcessFlowTab.test.tsx`, `frontend/src/features/bpm/ProcessNavigator.test.tsx`, `frontend/e2e/process-revisions.spec.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/features/bpm/` · `ProcessFlowTab.branches.test.tsx`, `ProcessFlowTab.mutation.test.tsx`, `ProcessNavigator.branches.test.tsx`, `ProcessNavigator.fixes.test.tsx`

**Interfaces** · Consume the fork process and revision permissions, reuse upstream #1531 indicators in embedded view, full screen and print.

- [ ] Add or extend `test_flow_revision` in the relevant test file. Expected assertion

    `expect([draftIds,archivedIds,staleIds]).toEqual([[draftId],[],[]])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Follow §10.1 for published versus selected draft.
- [ ] Clear on revision change, loading and error.
- [ ] Suppress dots for withdrawn or archived revisions and unauthorized targets.
- [ ] Keep lanes, original navigation, print dimensions and process.flow.actions.
- [ ] Test switching revisions while first response is pending.
- [ ] Run these checks and the related cases in the additional paths.

```bash
(cd frontend && npm run test:run -- src/features/bpm/linkDots.test.ts src/features/bpm/ProcessFlowTab.test.tsx src/features/bpm/ProcessNavigator.test.tsx)
```

- [ ] Complete the independent review and commit T25 after fixes and rechecks.

### T26 · Duplicate SoAW with separate content and history

**SPEC** · 10.2

**Files**

- Inspect and adapt in AREA · `backend/app/api/v1/soaw.py`, `backend/app/services/soaw_service.py`, `frontend/src/features/ea-delivery/initiatives/DeliverableSection.tsx`, `frontend/src/features/ea-delivery/initiatives/InitiativeWorkspace.tsx`
- Targeted tests · `backend/tests/api/test_soaw.py`, `backend/tests/services/test_soaw_service.py`, `frontend/src/features/ea-delivery/initiatives/DeliverableSection.test.tsx`, `frontend/e2e/ea-delivery-copy.spec.ts`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/features/ea-delivery/` · `SoAWEditor.tsx`, `SoAWPreview.tsx`

**Interfaces** · POST /soaw/{soaw_id}/duplicate returns 201 and a new draft. Use the AREA editor route. Preserve initiative access and check soaw.manage before lookup.

- [ ] Add or extend `test_independent_copy` in the relevant test file. Expected assertion

    `assert response.status_code == 201 and copy.revision_number == 1 and len(copy.name) <= 500 and copy.name.endswith(' (copy)') and original == snapshot`

- [ ] Run the focused checks first and record the baseline.
- [ ] Reuse collaboration picture copy, independent sections and document information.
- [ ] Truncate to fit the 500-character limit including suffix ' (copy)'.
- [ ] Revision 1, new actor, no prior reviews, parent or signatures.
- [ ] Preserve mounted menu anchor.
- [ ] Test invalid ID, any source status, missing pictures, denied user and editing the copy without changing the source.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_soaw.py tests/services/test_soaw_service.py
(cd frontend && npm run test:run -- src/features/ea-delivery/initiatives/DeliverableSection.test.tsx src/features/ea-delivery/initiatives/InitiativeWorkspace.test.tsx)
```

- [ ] Complete the independent review and commit T26 after fixes and rechecks.

### T27 · Preserve marketplace entitlements

**SPEC** · 11

**Files**

- Inspect and adapt in AREA · `frontend/src/features/admin/extensions/StoreTile.tsx`, `frontend/src/features/admin/extensions/storeActionRules.ts`, `frontend/src/features/admin/extensions/licenseErrors.ts`, `frontend/src/features/admin/ExtensionsAdmin.tsx`, `backend/app/api/v1/extensions.py`
- Targeted tests · `frontend/src/features/admin/extensions/StoreTile.test.tsx`, `frontend/src/features/admin/extensions/storeActionRules.test.ts`, `frontend/src/features/admin/extensions/licenseErrors.test.ts`, `frontend/src/features/admin/ExtensionsAdmin.test.tsx`, `backend/tests/api/test_extensions_api.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `frontend/src/features/admin/` · `ExtensionsAdmin.purchase.test.tsx`

**Interfaces** · Retain AREA manifest and T12 host. Apply upstream #1492 and #1493 action rules and admin.manage_extensions to claims.

- [ ] Add or extend `test_claim_cancel` in the relevant test file. Expected assertion

    `expect([claimRetryCount,installCount,licenseAfterCancel]).toEqual([0,0,initialLicense])`

- [ ] Run the focused checks first and record the baseline.
- [ ] Preserve #180 in `backend/app/config.py`. Keep `EXTENSION_STORE_URL` fixed to the empty string in code with no environment override. Keep `DEFAULT_LANGUAGE_CATALOGUE_URL` empty. Only the community language catalogue accepts an environment override via `LANGUAGE_CATALOGUE_URL`. With both URLs empty, verify no remote Store checks, announcements or community catalogue requests. Keep installed extensions and local languages working. Leave the consulting notice out of Extensions Admin.
- [ ] Exercise the following Store scenarios only with a mocked endpoint set in the test fixture. Cover trial, directly issued term, expired, grace, automatic renewal, cancellation at term, perpetual, service-only and pending claims.
- [ ] Show lost entitlements before retry.
- [ ] Cancel preserves licence.
- [ ] A successful claim alone resumes pending installation.
- [ ] Simulate duplicate clicks and refusals.
- [ ] Mock purchases only, no business cost or licence changes.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/api/test_extensions_api.py
(cd frontend && npm run test:run -- src/features/admin/extensions/StoreTile.test.tsx src/features/admin/extensions/storeActionRules.test.ts src/features/admin/extensions/licenseErrors.test.ts src/features/admin/ExtensionsAdmin.test.tsx src/features/admin/ExtensionsAdmin.purchase.test.tsx)
```

- [ ] Complete the independent review and commit T27 after fixes and rechecks.

### T28 · Package deployable assets with safe defaults

**SPEC** · 12.1–2

**Files**

- Inspect and adapt in AREA · `Dockerfile`, `.dockerignore`, `THIRD-PARTY-NOTICES.md`, `backend/pyproject.toml`, `docker-compose.yml`, `.env.example`, `charts/turbo-ea/values.yaml`, `charts/turbo-ea/values.schema.json`, `charts/turbo-ea/templates/mcp-deployment.yaml`
- Targeted tests · `backend/tests/services/test_third_party_notices_packaging.py`, `backend/tests/services/test_publish_image_matrix.py`, `mcp-server/tests/test_config.py`, `backend/tests/services/test_sync_packaging.py`, `backend/tests/core/test_package_data_completeness.py`

**Interfaces** · T02, T18 and T22. Keep alpine/git:v2.56.1, nginx:1.30.9-alpine twice, opentelemetry-api>=1.44.0,<1.46 once. Preserve all AREA pack, JSON and viewpoint example files with city data/*.gz. Include notices in both application images.

- [ ] Add or extend `test_deployment_defaults` in the relevant test file. Expected assertion

    `assert flags == [False,False,True] and helm_limit == '768Mi' and helm_request == '128Mi' and compose_limit == '768M'`

- [ ] Run the focused checks first and record the baseline.
- [ ] Reconcile the comment in `backend/tests/services/test_publish_image_matrix.py`. Keep the fork registry and the nginx minimum versions shared by #178 and upstream (1.30.9 stable, 1.31.11 mainline). Verify both frontend and edge stages use `nginx:1.30.9-alpine`.
- [ ] Verify wheel and isolated image contents.
- [ ] Keep MCP_FILE_CONTENT_ENABLED false in server, Compose, examples, schema, chart and template.
- [ ] Test absent, false, true and MCP off.
- [ ] Limit 768M in Compose and 768Mi in Helm with 128Mi request.
- [ ] Preserve overrides, external PostgreSQL, one replica and promotion of only the verified image digest.
- [ ] Keep #180 fork references in chart metadata, image names, deployment instructions and Cosign identity. Preserve the fork user agents for the extension Store and MCP logo fetcher.
- [ ] Use synthetic values and render only, never deploy.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_third_party_notices_packaging.py tests/services/test_publish_image_matrix.py tests/services/test_sync_packaging.py tests/core/test_package_data_completeness.py
(cd mcp-server && python -m pytest tests/test_config.py)
```

- [ ] Complete the independent review and commit T28 after fixes and rechecks.

### T29 · Reconcile upstream history and fork guidance

**SPEC** · 12.3–4, all topics

**Files**

- Inspect and adapt in AREA · `AGENTS.md`, `CLAUDE.md`, `CONTRIBUTING.md`, `README.md`, `dev/ARCHITECTURE.md`, `scripts/screenshots/pages.ts`, `docs/admin/mcp.md`, `docs/api/openapi.json`, `backend/app/services/event_cost_scrub.py`, `backend/app/services/rollback_service.py`, `backend/app/services/document_event_scope.py`, `backend/app/services/email_backends/runtime.py`, `backend/app/models/__init__.py`, `frontend/src/types/index.ts`, `frontend/src/test/setup.ts`
- Targeted tests · `backend/tests/services/test_event_cost_scrub.py`, `backend/tests/services/test_rollback_service.py`, `backend/tests/services/test_document_event_scope.py`, `backend/tests/services/test_publish_before_commit.py`, `backend/tests/services/test_card_read_scope_guard.py`, `backend/tests/services/test_route_auth_guard.py`, `backend/tests/services/test_agent_instructions_budget.py`, `backend/tests/services/test_rollback_planning.py`, `backend/tests/api/test_document_event_feeds.py`
- Other incoming paths to reconcile, with obsolete paths as source material only
  - `.claude/rules/` · `bpm.md`, `dashboards.md`, `deploy.md`, `diagrams.md`, `extensions-sdk-bridges.md`, `extensions-ui.md`, `frontend-grids.md`, `frontend-patterns.md`, `mcp-server.md`, `ppm.md`, `relations.md`, `uploads.md`, `workspace-transfer.md`
  - `.github/DISCUSSION_TEMPLATE/` · `general.yml`, `ideas.yml`, `q-a.yml`
  - `.github/ISSUE_TEMPLATE/` · `config.yml`
  - `CHANGELOG.md`, `VERSION`
  - `backend/tests/` · `conftest.py`
- Include every path under `docs/`, `frontend/src/i18n/locales/`, `.trail/learnings/` in the pinned incoming diff. Use canonical English content, translation rules and the owner decision process for learnings.

**Interfaces** · Reconcile the remaining paths against the pinned automatic merge, then record the actual two-parent merge as described below. Keep the fork contribution process. Reconcile protected guidance only on exact approval. Use the conflict register below.

- [ ] Check `test_merge_evidence` in the matching listed suite or acceptance record. Expected assertion

    `assert unclassified_paths == [] and unresolved_paths == [] and upstream_is_ancestor and agents_bytes == claude_bytes`

- [ ] Preserve AREA rollback, notifications after commit, event visibility, cost redaction, email settings, marketplace and host rules.
- [ ] Check remaining clean upstream changes against the same per-feature tests.
- [ ] Verify authorization before and after each integration.
- [ ] Keep AREA docs and screenshots alongside the incoming history and chart flows.
- [ ] Review the final tree against both parents and the original automatic result.
- [ ] Include test_agent_instructions_budget and byte comparison of AGENTS.md with CLAUDE.md.
- [ ] Complete the T29 merge procedure below before the ancestry assertion.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_event_cost_scrub.py tests/services/test_rollback_service.py tests/services/test_document_event_scope.py tests/services/test_publish_before_commit.py tests/services/test_card_read_scope_guard.py tests/services/test_route_auth_guard.py tests/services/test_agent_instructions_budget.py tests/services/test_rollback_planning.py tests/api/test_document_event_feeds.py
```

- [ ] Have the resolutions reviewed before the merge commit and verify ancestry after it.

### T30 · Verify the full integration candidate and prepare one PR

**SPEC** · 12.4, acceptance

**Files**

- Inspect and adapt in AREA · `VERSION`, `CHANGELOG.md`, `docs/api/openapi.json`, `scripts/screenshots/pages.ts`
- Targeted tests · `backend/tests/services/test_permission_keys_guard.py`, `backend/tests/services/test_mutation_pragmas_guard.py`, `backend/tests/services/test_api_conventions_guard.py`, `backend/tests/services/test_release_workflow_guards.py`

**Interfaces** · Run the final sequence below on T29. Target 2.248.0 from the 2.247.0 fork baseline. Recheck the version before the bump if main advances. Keep existing release entries, trace incoming PRs and bump only VERSION once for this feature release.

- [ ] Check `test_release_candidate` in the matching listed suite or acceptance record. Expected assertion

    `assert changed_routes_missing_from_openapi == [] and missing_locales == [] and failing_targeted_suites == []`

- [ ] Do the final isolated acceptance, include evidence from each task and all four mockup states, align approved fixes and version notes, then use the project review and publication sequence.
- [ ] No live release, tagging or automatic PR merge.
- [ ] Follow the T30 sequence below. Do not publish from this task.
- [ ] Run these checks and the related cases in the additional paths.

```bash
./scripts/test.sh --serial tests/services/test_permission_keys_guard.py tests/services/test_mutation_pragmas_guard.py tests/services/test_api_conventions_guard.py tests/services/test_release_workflow_guards.py
```

- [ ] Record each gate and the final commit reviewed. Stop for publication authorization.

## Merge discipline and final evidence

### Details for T28 · packaging evidence

- [ ] From backend build the wheel with `python -m pip wheel . --no-deps -w dist` in the isolated build environment. Inspect it with `python -m zipfile -l <wheel-path>` using the wheel just built. Check the compressed gazetteer, existing packs, native JSON and viewpoint XML. Install the wheel in a separate clean environment and load both the gazetteer and a shipped viewpoint example outside the source directory.
- [ ] Use `values=(--set publicUrl=https://area.example.invalid --set postgresql.host=db.example.invalid --set existingSecret=synthetic-db)` then `helm lint charts/turbo-ea "${values[@]}"` and `helm template area-sync charts/turbo-ea "${values[@]}" --set mcp.enabled=true`. Render the §12.2 matrix with MCP disabled, enabled without content, explicit false and opt-in. Assert the exact flags and resources from T28 in the generated deployment. Check the isolated Compose configuration with synthetic inputs only, without an owner environment file. Test the notices in both application images built on the isolated stack. No publish, deployment or interaction with live data.

### Details for T29 · real merge, including changes Git would accept silently

- [ ] Compare the integration branch with the original automatic merge and upstream inventory. Carry all compatible upstream deltas, including clean test files, resources and supporting helpers. Use the incoming path register and the approved decisions in the SPEC. Keep AREA-first protections including event timing, filtered diagrams, cost and licensing restrictions, protected authentication and ignored local workflow files. Verify the 28 incoming PRs against SPEC lines 43–56.
- [ ] Request the precise protected edits for `.claude/rules/card-read-scope.md` (Organization exception) and `.claude/rules/feature-map.md` (recounted MCP tools). Reconcile `dev/ARCHITECTURE.md` tool count and native language with implemented registrations and native 3.2. Keep the XML format identifier distinct.
- [ ] Under the protected-file procedure, correct the `users` row in `dev/ARCHITECTURE.md` (currently line 232). Name the column `users.role` and its target `roles.key`. Migration 022 attempts to add `fk_users_role_key`, while `backend/app/models/user.py` maps the column as a string without declaring that foreign key. Document the distinction without assuming the constraint exists on every installation. This documentation task changes neither the schema nor the ORM.
- [ ] Inspect changes to both assistant files, each affected rule, architecture, existing learnings and contributor instructions before merging. Obtain exact protected-line approvals before applying proposed changes. Preserve existing approval evidence for the two previously agreed rule passages. Keep the project's templates and omit upstream-only community intake changes (#1496, #1498). Do not introduce contradictory guidance from upstream notes. Keep the reviewer, role, hook and worktree configuration of the fork.
- [ ] From a clean, reviewed task HEAD run `git merge --no-ff --no-commit "$incoming"` on the sync branch. Resolve each outstanding file explicitly. Review automatic additions too. Exclude original incoming migrations 186–189 and their obsolete test paths, keeping their adapted replacements and AREA's historical migrations. Resolve the incoming Python module collision in favour of T02's package and T04's separate rendering catalogue. Review shared manifests and lockfile against T01. Preserve first-parent changes in every ported slice, including settings and translations. Check each conflict in the index. Do not retain conflict-marker blobs from the simulation.
- [ ] Resolve the two additional #180 conflicts explicitly. Keep the fork contribution process in `CONTRIBUTING.md` and private security reporting to `TommasoChi/turbo-ea` in `.github/ISSUE_TEMPLATE/config.yml`. Retain upstream attribution in the fork README. Keep the fork rules, translated manual notes and screenshot instructions consistent with the fork defaults in T27 and T28.
- [ ] Compare the staged merge with the deletions from `git diff --name-only --diff-filter=D 634061750 e93c13b2c`. Keep all 153 paths absent. Inspect new files under removed directories too. Exclude `marketing-site/`, `business case/`, `.devcontainer/`, the Devcontainer Check job, `docs/extensions/` and its commercial screenshots, funding and integration-tester templates. Resolve any modify/delete conflict there by retaining the deletion. Keep `MARKETING_PAGES` empty and omit the published upstream manual URL, external discussion links and demo instructions.
- [ ] Preserve the fork release API and fallback links in `update_check.py`, the menu link to `TommasoChi/turbo-ea/blob/main/docs/index.md` and the fork OpenAPI download. Keep the Sponsor button, dialog, hook, admin toggle, `/api/v1/settings/sponsor-button-enabled` route and `sponsor_button_enabled` bootstrap field removed. Preserve `securityLog.settings.sponsor-button-enabled` in the locales for historical audit entries.
- [ ] Run `git ls-files -u` (empty), `git diff --cached --check` (clean) and `git diff --cached --stat`. Compare each final path with the three inputs. Keep the fork base VERSION until the one product bump in T30. Retain the fork changelog and trace upstream features without importing upstream numbering. Re-run changed tests, then commit the merge through the main session. Confirm two parents with `git show -s --format=%P HEAD`, then `git merge-base --is-ancestor "$incoming" HEAD`. A squash of the entire sync would discard ancestry. Preserve the merge when the owner later integrates the PR.
- [ ] Compare `git diff "$before" HEAD` for regression coverage and `git diff "$auto_tree" HEAD` for the sync code review, where `auto_tree` is the first line of the original simulation. This second comparison includes fork resolutions and later fixes. Keep the original baseline even if the final merge has fewer unmerged files. Confirm the lockfile versions and all current SDK exports again. Verify `git diff e93c13b2c HEAD -- backend/alembic/versions` contains only the new revisions.

### Details for T30 · acceptance and handoff

- [ ] Recheck main, integration drift, agents and skill links. Follow project rules for changed routes, English canonical files, i18n and manual screenshots. Run `python scripts/dump_openapi.py` and verify a second generation has no further diff. Inspect the 94 built-in tools independently of extension registrations. Exercise the installed MCP SDK with synthetic caller contexts, schemas, refusal cases, offsets and confirmations, with no external model call. Document transport or extension checks that could not be exercised.
- [ ] Run /translate first. Have docs-keeper run `./scripts/docs/docker-docs.sh capture` for affected images and `./scripts/docs/docker-docs.sh all` for the manual before the final test pass. Keep `100_value_chain`, `99c_diagram_version_history` and `13d_dependencies_archimate` with 4.0 selected, plus separate native 3.2 coverage. Verify ten locales, screenshots, anchors, notices, README, architecture and table guidance.
- [ ] Compare the final frontend dependency overrides and lockfile against `e93c13b2c` for #176 and #177. Repeat the T28 image matrix test for #178 and check the backend files changed by #179 against `git show fc9a269c2`, including dashboard queries, dashboard services and workspace imports.
- [ ] Verify #180 again on the final tree. Check every deleted path against the tracked file list, review new paths under the excluded directories and confirm the T27–T29 defaults and links. Verify the Sponsor control and API are absent from the UI, bootstrap and generated OpenAPI while historical audit labels still render. Verify the Store ignores environment overrides. Simulate it only in test fixtures. Mock network responses for the fork release check and the language catalogue configured through `LANGUAGE_CATALOGUE_URL`. Run these focused suites sequentially.

```bash
./scripts/test.sh --serial tests/services/test_update_check.py tests/services/test_extension_store_check.py tests/api/test_custom_locales_catalogue.py tests/api/test_settings.py tests/services/test_ci_workflow_verdicts.py
(cd frontend && npm run test:run -- src/api/bootstrap.test.ts src/layouts/AppLayout.branches.test.tsx src/features/admin/SettingsAdmin.test.tsx src/features/admin/ExtensionsAdmin.test.tsx)
(cd mcp-server && python -m pytest tests/test_logo_fetch_rules.py)
```

- [ ] Run affected test paths from each task plus affected guards, one suite at a time. Include backend `python -m mypy app/` with the CI dev dependencies. In mcp-server run `ruff format --check .`, `ruff check .`, `vulture` and the selected pytest files. In frontend use `npm run lint`, `npm run lint:biome`, `npm run knip`, `npm run build` and the selected Vitest files. Investigate local hook warnings even if CI is green. No disabled guards, broad test skips or local full suite.
- [ ] Verify the PPM risk total, Build cost legend selection and report menus using the real renderer. Include both light and dark themes with 4.5:1 normal text and 3:1 large text and meaningful graphics in T15. Run the following isolated browser cases only. Include previous, proposed, successful and error states from the [four new views](../specs/2026-12-15-upstream-sync-design-assets/area-controls.html) and the linked ArchiMate references. Verify 1600 × 1000 and 390 × 844, both themes, RTL, focus, clipping, redaction, changes of account and failed requests. For unchanged upstream interfaces show actual screenshots without adding mockups. Obtain explicit owner acceptance of the rendered result or an explicit waiver before simplification.
```bash
./scripts/e2e/docker-e2e.sh all e2e/archimate-metamodel-shapes.spec.ts e2e/archimate-editor.spec.ts e2e/dependency-view.spec.ts e2e/diagram-archimate.spec.ts e2e/archimate-sync.spec.ts e2e/diagram-versions.spec.ts e2e/diagram-draft.spec.ts e2e/diagram-pages.spec.ts e2e/ppm-gantt.spec.ts e2e/approval-actions.spec.ts e2e/grid-hover-title.spec.ts e2e/ppm-risk-access.spec.ts e2e/file-preview.spec.ts e2e/dashboard-sync.spec.ts e2e/inventory-transfer.spec.ts e2e/calculations-fill-when-empty.spec.ts e2e/process-revisions.spec.ts e2e/ea-delivery-copy.spec.ts e2e/initiative-card-page.spec.ts e2e/ppm-overview.spec.ts e2e/ppm-plan-budget.spec.ts e2e/pml-financials.spec.ts e2e/ppm-build-cost.spec.ts
```

- [ ] Project rules flag changes to routes, models and permissions for a separate pre-PR security gate. No VAPT execution is part of this plan. The owner previously excluded this run. Keep the gate recorded as outstanding. Stop before the review chain until the owner resolves that requirement. If later changes trigger it again, pause before final security review and resolve the renewed requirement.
- [ ] Prepare the fork version and changelog, ask about learnings one at a time and use local Trail only on approval. Run fresh code-simplifier, affected checks, independent code-reviewer with one branch-wide ponytail-review, guidance-reviewer and final independent security-reviewer in that order. Re-run only affected checks after fixes, including changed visual states. Recheck project gates when permissions or routes change. A new commit or diff invalidates the security receipt. Respect the two required checks on the final scope and the 30-minute window. Never claim a review that did not run.
- [ ] Deliver the evidence and any limitations. Only after explicit publication authorization use the fork PR template, mutation status pending CI, justified new suppressions in the Test Plan and CI results in chat. Do not merge the PR, deploy or tag.

## Feature map coverage

The table repeats the 156 approved relationships. Each named task owns the change or regression check in that row.

| Feature | Related feature | What changes, or why nothing | Task |
| --- | --- | --- | --- |
| 1 Cards & inventory | 4 Relations | Check required relations at approval. Mapping choices do not create inventory edges during bulk writes. Keep relation column preferences across ID migration and drop obsolete query-step widths. | T07, T11, T24 |
| 1 Cards & inventory | 10 Costs | Preserve hidden costs and existing cost history. Approval grants no cost access. Inventory layouts and hover text must respect cost visibility and edit rights. | T07, T11, T24 |
| 1 Cards & inventory | 27 Calculations | Preserve the existing calculation triggers during writes. | T07, T11, T24 |
| 1 Cards & inventory | 8 Data quality & flags | Use the same score and required fields shown on the card. | T07, T11, T24 |
| 1 Cards & inventory | 6 Org chart & cones | Keep visibility, inherited grants and the Organization restriction. Preserve withheld IDs when resolving explicit Excel references. | T10, T11 |
| 1 Cards & inventory | 17 Data Modeller | Approval leaves business-object links intact. | T11 |
| 1 Cards & inventory | 12 PPM / Initiatives | Keep restrictions on timeline-managed dates. | T09, T11 |
| 1 Cards & inventory | 29 Notifications | A blocked approval sends no successful approval notification. | T11, T29 |
| 1 Cards & inventory | 42 Extensions | Preserve extension-managed phases and contributed fields. | T11, T12 |
| 1 Cards & inventory | 9 Global search | Approval policy does not change search ranking. | T11 |
| 1 Cards & inventory | 35 Audit & history | Keep status events and existing rollback checks. | T11, T29 |
| 5 Stakeholders | 8 Data quality & flags | Use the current score after stakeholders change. | T07, T11 |
| 5 Stakeholders | 6 Org chart & cones | Keep assignment and inheritance checks scoped to the card. | T10, T11 |
| 5 Stakeholders | 33 Users & auth | Resolve default approval against the actual role and card. Keep the two Technical Owner defaults and Process Design independent. Process Design alone grants no approval. Protect the Viewer system role. Use only active roles for new accounts, report unavailable fallbacks and prevent legacy grant reinstatement during transfer. Preserve cost and licence permissions. Unresolved users must not clear existing stakeholder assignments during import. | T10, T11, T13 |
| 6 Org chart & cones | 34 Settings | Keep cone settings independent of approval defaults. | T10, T11 |
| 7 Tags | 6 Org chart & cones | Approval gives no additional rights to tag an organization. | T10 |
| 28 Surveys & Todos | 5 Stakeholders | Approval roles do not change survey targeting or create approval tasks. | T10 |
| 32 Web portals | 5 Stakeholders | Keep portal stakeholder filters independent of approval. | T10 |
| 32 Web portals | 33 Users & auth | Preserve portal sign-in and explicit identity mapping. | T10 |
| 33 Users & auth | 40 Custom locales | Defaulting to Viewer leaves language validation intact. | T10, T29 |
| 6 Org chart & cones | 1 Cards & inventory | Recheck visibility after a cone change, including the map subtree and its visible ancestors. | T10, T11 |
| 7 Tags | 8 Data quality & flags | Keep tag scoring separate from mandatory group checks. | T07 |
| 8 Data quality & flags | 5 Stakeholders | Required stakeholder slots affect the score independently of approval authority. | T07 |
| 9 Global search | 1 Cards & inventory | Opening a search result grants no approval authority. | T11 |
| 12 PPM / Initiatives | 1 Cards & inventory | Initiative updates retain the existing write path. The PM approval grant follows the initiative's `itProjectManager` assignment, independently of portfolio management. | T11 |
| 15 Catalogues & principles | 1 Cards & inventory | Catalogue selection keeps its own creation path and defaults. | T11 |
| 17 Data Modeller | 1 Cards & inventory | Existing card writes remain subject to the same status rules. | T11 |
| 25 TurboLens & Compliance | 1 Cards & inventory | Creating an Initiative does not grant approval. | T11 |
| 26 EOL | 8 Data quality & flags | Keep EOL flag definitions. Rescore a card when it reaches its own end of life under section 2.4. | T07 |
| 27 Calculations | 8 Data quality & flags | Preserve fill rescoring. Rescore only cards changed by ordinary formulas in the second pass of a manual run. The banner reports formula outcomes only. | T24 |
| 27 Calculations | 10 Costs | Keep existing access to cost totals and derived-field protections. | T24 |
| 27 Calculations | 35 Audit & history | Keep fill events, mutation batches and audit counts unchanged. | T24 |
| 28 Surveys & Todos | 1 Cards & inventory | Preserve survey writes without introducing an approval assignment. | T11 |
| 28 Surveys & Todos | 8 Data quality & flags | Survey targeting still uses the stale flag. | T11 |
| 30 Live updates | 1 Cards & inventory | Keep refresh events for committed status changes. | T11, T29 |
| 33 Users & auth | 8 Data quality & flags | Include rescoring after stakeholder deactivation. | T07, T10 |
| 41 AI & ServiceNow | 1 Cards & inventory | Preserve the existing ServiceNow lifecycle write path. | T11, T12 |
| 42 Extensions | 1 Cards & inventory | Preserve bridge permissions and card event delivery. | T11, T12 |
| 2 Card page | 13 BPM | Keep BPMN notation, revision-specific dots and the published extension slot. | T25 |
| 2 Card page | 12 PPM / Initiatives | Initiative financial and timeline panels stay independent. | T09 |
| 2 Card page | 23 ADR & SoAW | Existing decision links must open the correct editor. | T26 |
| 2 Card page | 24 Risk Register | The risk tab does not render this graph. | T15 |
| 2 Card page | 25 TurboLens & Compliance | No changes to finding or approval actions. | T15 |
| 2 Card page | 21 Reports | Embed the same display profiles and creation journeys as Dependencies, retaining the card context. | T05, T06 |
| 2 Card page | 10 Costs | No changes to cost history or access. | T05 |
| 2 Card page | 11 Licensing | The licensing section keeps its independent visibility check. | T05 |
| 2 Card page | 26 EOL | Product tracking remains independent of notation. | T05 |
| 2 Card page | 8 Data quality & flags | A display preference cannot rescore a card. | T05 |
| 2 Card page | 27 Calculations | Calculated values stay read-only. | T24 |
| 2 Card page | 30 Live updates | A refresh must not silently change a selected profile or reuse a stale creation preview. | T05, T06, T17 |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Resources and history preserve diagram kind. Under section 6.1, Resources previews supported files and retains download for every authorized file. Other tabs and stored relation attributes keep their existing behavior. | T05, T06, T17 |
| 2 Card page | 42 Extensions | Keep extension slots and embedded contexts intact. | T12 |
| 3 Metamodel admin | 16 ArchiMate | Separate 3.2 Enterprise Object preferences from the 4 element selector. Preserve existing alternatives. | T03, T04 |
| 3 Metamodel admin | 8 Data quality & flags | Keep the existing rescore policy for real metamodel edits. Merely switching profile has no write effect. | T07 |
| 3 Metamodel admin | 21 Reports | Keep fields marked `hideInFilters` out of the default filters in Portfolio, Flexible Portfolio, Capability Map and Lifecycle. Keep them available through Add filter. | T03, T04 |
| 3 Metamodel admin | 12 PPM / Initiatives | Mapping edits do not modify linked timeline fields. | T03, T04 |
| 3 Metamodel admin | 32 Web portals | No change to the portal filter allowlist. | T03, T04 |
| 3 Metamodel admin | 10 Costs | Changing a visual preference leaves all cost fields untouched. | T03, T04 |
| 3 Metamodel admin | 15 Catalogues & principles | Principles and regulations have separate editors. | T03, T04 |
| 3 Metamodel admin | 5 Stakeholders | Reuse or add the Business Owner definition for Business Context. Keep it separate from Business Application Owner. Limit this grant to `BusinessContext.customerJourney` and `BusinessContext.businessProduct` (Service in AREA). | T10 |
| 3 Metamodel admin | 6 Org chart & cones | Preserve cone restrictions in both visualizations. | T05 |
| 3 Metamodel admin | 42 Extensions | Preserve extension-owned types, stamps and fields on edits and initialization. | T03, T12 |
| 4 Relations | 27 Calculations | Existing calculation triggers remain tied to inventory writes. | T24 |
| 4 Relations | 8 Data quality & flags | Sync-created relations use the existing rescore path. | T06, T07 |
| 4 Relations | 10 Costs | Enforce cost permissions on writes and redact restricted attributes in previews, saved snapshots and activity. | T05, T06 |
| 4 Relations | 17 Data Modeller | Keep Data Modeller ownership and attribute rules when linking. | T05, T06 |
| 4 Relations | 1 Cards & inventory | Changing notation never changes lifecycle dates or scheduled writes. Calendar counts require both relation endpoints to be visible. | T05, T06 |
| 8 Data quality & flags | 3 Metamodel admin | Keep type weights unchanged. | T07 |
| 10 Costs | 2 Card page | Running Costs reloads its figures when the card side panel closes. | T15 |
| 10 Costs | 36 Workspace transfer | The cost importer continues to use bundle size limits. | T13 |
| 10 Costs | 4 Relations | Provider links and candidates remain keyed to inventory relations. | T05, T06 |
| 12 PPM / Initiatives | 4 Relations | A reversed marker never swaps the endpoints of a PPM reference. | T05, T06 |
| 12 PPM / Initiatives | 2 Card page | Reuse the card dependency view where present in initiatives. | T05 |
| 12 PPM / Initiatives | 21 Reports | The link adds no PPM report filters or report layout changes. | T09 |
| 12 PPM / Initiatives | 10 Costs | Keep Build cost filters and per-initiative cost redaction. | T09 |
| 12 PPM / Initiatives | 32 Web portals | Preserve the shared filter evaluator. External URLs are unrelated to card filters. | T09 |
| 12 PPM / Initiatives | 27 Calculations | Link fields are not new formula inputs. Preserve existing refresh behaviour. | T09 |
| 12 PPM / Initiatives | 28 Surveys & Todos | Editing a link does not change the task assignee or create another todo. | T09 |
| 12 PPM / Initiatives | 29 Notifications | A link-only edit is not an assignment and must not send an assignment notification. | T09 |
| 12 PPM / Initiatives | 24 Risk Register | Work item links and initiative grid widths leave the shared risk matrix unchanged. | T09, T16 |
| 12 PPM / Initiatives | 34 Settings | Keep field settings and timeline mappings unchanged. Grid widths stay in browser storage. | T09 |
| 23 ADR & SoAW | 12 PPM / Initiatives | A duplicate keeps the initiative and records the copying user as creator. The source stays unchanged. | T26 |
| 27 Calculations | 12 PPM / Initiatives | Preserve Initiative rollups when a link changes. | T09 |
| 32 Web portals | 12 PPM / Initiatives | Verify that public portfolio responses omit both external fields and their values. | T09 |
| 37 Platform migration | 12 PPM / Initiatives | No changes to timeline mapping in platform imports. | T09 |
| 41 AI & ServiceNow | 12 PPM / Initiatives | External links do not change ServiceNow validation of actual dates. | T09 |
| 13 BPM | 4 Relations | Process links keep inventory direction. | T25 |
| 13 BPM | 3 Metamodel admin | Mappings do not rename BPM relation keys. | T25 |
| 13 BPM | 21 Reports | The process map keeps its own renderer. | T25 |
| 14 Value chain | 21 Reports | No changes to the shared report shell or value-chain export. | T25 |
| 16 ArchiMate | 18 Diagrams | Keep native kind, viewpoint and 3.2 language fixed. Draw.io profile and revision number are separate. | T06, T14 |
| 16 ArchiMate | 3 Metamodel admin | Use the chosen profile for colour preview, with one shared type accent. | T04 |
| 17 Data Modeller | 4 Relations | CRUD mode reads existing relation attributes without changing their schema. | T05 |
| 17 Data Modeller | 16 ArchiMate | Preserve shared shortcuts and downloads. | T06, T08 |
| 18 Diagrams | 16 ArchiMate | Dispatch by diagram kind first. Never send a native model through Draw.io restore. | T06, T08 |
| 18 Diagrams | 32 Web portals | Public viewers see only the permitted current drawing. Never expose the revision browser. | T06, T08 |
| 21 Reports | 11 Licensing | No changes to the licensing router. | T05, T15 |
| 21 Reports | 26 EOL | Retain EOL report calculations and filters. Check figure and countdown contrast in both themes. | T05, T15 |
| 21 Reports | 14 Value chain | No changes to value-chain endpoints. | T05, T15 |
| 21 Reports | 22 Dashboards | Keep existing KPI snapshots and the restrictions on trend history. | T19 |
| 21 Reports | 32 Web portals | Reuse existing report and portal filters. Never add write controls to public views. | T05 |
| 21 Reports | 23 ADR & SoAW | Keep EA Delivery links and dialog permissions. | T26 |
| 21 Reports | 18 Diagrams | Export detailed or aggregated Draw.io drawings with the chosen profile and existing layout. | T06 |
| 21 Reports | 16 ArchiMate | Create Studio 3.2 from the detailed inventory records after review and authorization. | T06 |
| 21 Reports | 8 Data quality & flags | Changing notation does not affect quality bands. | T05 |
| 22 Dashboards | 8 Data quality & flags | Use existing data quality scores for the radar and bubble axes, subject to visibility. Keep the End of Life chart separate from update counts. | T19, T21 |
| 22 Dashboards | 10 Costs | Preserve fiscal measures and cost visibility. Check each cost axis and bubble size before ranking. Apply the same access checks before geographic aggregation. Calendar counts include no amounts. | T20 |
| 22 Dashboards | 1 Cards & inventory | Preserve saved queries, chart kinds and layout. Apply card scope to bubble labels, relation counts, drill-through, daily and whole-period calendar counts, and all map results, including unmatched location samples. | T19, T22 |
| 23 ADR & SoAW | 18 Diagrams | Open linked diagrams by kind and with current permissions. | T06, T26 |
| 23 ADR & SoAW | 28 Surveys & Todos | Neither preview nor duplication copies or creates signature requests or signer tasks. | T17, T26 |
| 23 ADR & SoAW | 29 Notifications | Neither preview nor duplication emits signature, comment or mention notifications. | T17, T26 |
| 25 TurboLens & Compliance | 23 ADR & SoAW | Keep the existing draft creation flow and decision access rules. | T17, T26 |
| 46 Demo data | 23 ADR & SoAW | Use synthetic attachments for isolated checks. Leave collaboration seeding unchanged. | T17 |
| 25 TurboLens & Compliance | 4 Relations | Architect commits keep the existing relation keys. | T05, T06 |
| 25 TurboLens & Compliance | 3 Metamodel admin | Compliance settings are outside this mapping. | T05, T06 |
| 25 TurboLens & Compliance | 21 Reports | Keep existing graph host behavior and permissions. Do not enable Studio creation there. | T05, T06 |
| 27 Calculations | 4 Relations | Mapping changes never change effective dates. | T03, T24 |
| 30 Live updates | 43 MCP server | Session revalidation remains mandatory on MCP updates. File reads use the caller's current session on every request. | T14, T18 |
| 36 Workspace transfer | 16 ArchiMate | Preserve local 3.2 mappings and defaults, retain mapped subtypes under 1.4.11, validate the native version and preserve destination revision checks. | T13 |
| 36 Workspace transfer | 18 Diagrams | Transfer the current Draw.io drawing and `data.notation`. Keep `archimate_version` null for Draw.io. Revision history and numbering stay local. | T13 |
| 40 Custom locales | 3 Metamodel admin | Translate the controls. Preserve customized type and relation labels. | T04, T29 |
| 11 Licensing | 42 Extensions | Leave the existing licensing migration and grants intact. | T12, T17 |
| 29 Notifications | 42 Extensions | Preserve declared types, delivery channels and recipient checks. | T12, T17 |
| 31 Documents & resources | 42 Extensions | Keep extension resources isolated from core routes, including preview downloads. | T12, T17 |
| 34 Settings | 42 Extensions | Keep store reachability and announcements independent of transfer warnings. Preserve existing purchase eligibility and confirmation for entitlement loss. | T27 |
| 41 AI & ServiceNow | 42 Extensions | Respect lifecycle phases maintained by extensions. | T12 |
| 42 Extensions | 36 Workspace transfer | Warn on full transfers only. Preserve selective content-pack installation. | T13 |
| 42 Extensions | 23 ADR & SoAW | Keep the decisions bridge and draft permissions. | T12 |
| 42 Extensions | 24 Risk Register | Keep the risks bridge and its existing authorization. | T12 |
| 42 Extensions | 28 Surveys & Todos | Preserve survey and todo operations and event subscriptions. | T12 |
| 42 Extensions | 18 Diagrams | Preserve embedded Draw.io metadata and the diagram gateway permissions. | T12 |
| 42 Extensions | 16 ArchiMate | Keep stored-version validation for native artifacts. | T12 |
| 42 Extensions | 43 MCP server | Keep the AREA MCP manifest and entitlement checks. Preserve diagram authorization and exclude extension-owned resources from core file tools. | T12, T14, T27 |
| 10 Costs | 32 Web portals | Colour and layout changes leave shared cost filters intact. | T15 |
| 13 BPM | 28 Surveys & Todos | Process colours leave approver tasks unchanged. | T15, T25 |
| 13 BPM | 29 Notifications | Preserve flow approval notifications. | T15, T25 |
| 13 BPM | 10 Costs | Keep permitted cost values and thresholds on process maps. | T15 |
| 14 Value chain | 13 BPM | Preserve top-level process selection and access. | T15 |
| 24 Risk Register | 25 TurboLens & Compliance | Keep promotion and status feedback between findings and risks. | T15 |
| 24 Risk Register | 28 Surveys & Todos | Grid preferences do not change mitigation tasks. | T15 |
| 24 Risk Register | 29 Notifications | Resizing sends no assignment or status event. | T15 |
| 25 TurboLens & Compliance | 15 Catalogues & principles | Contrast changes preserve the active principles shown. | T15 |
| 25 TurboLens & Compliance | 41 AI features | Preserve provider choice and analysis inputs. | T15 |
| 25 TurboLens & Compliance | 29 Notifications | Keep scan completion events unchanged. | T15 |
| 26 EOL | 32 Web portals | Keep the portal filter evaluator for EOL reports. | T15 |
| 26 EOL | 35 Audit & history | Audit product edits as before. Width changes stay local. | T15 |
| 32 Web portals | 13 BPM | Check public process map contrast with the existing visibility rules. | T15 |
| 32 Web portals | 10 Costs | Portal text and tooltips must omit restricted costs. | T15 |
| 34 Settings | 41 AI features | Styling the suggestion panel leaves provider settings untouched. | T15 |
| 40 Custom locales | 41 AI features | Keep the existing translation provider flow. | T15 |
| 41 AI & ServiceNow | 10 Costs | UI changes leave cost synchronization and recomputation intact. | T15 |
| 46 Demo data | 25 TurboLens & Compliance | Use synthetic fixtures without changing the scanner or seed logic. | T15, T30 |
| 46 Demo data | 13 BPM | Reuse demo processes without modifying the parser. | T15, T30 |
| 30 Live updates | 44 Deploy | Retain a single backend instance for in-process event delivery. | T28 |
| 34 Settings | 10 Costs | MCP settings do not change the fiscal-year start or recompute costs. | T18, T28 |
| 34 Settings | 29 Notifications | Leave mail configuration and test sends unchanged. | T13, T28 |

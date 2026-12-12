# Workspace Transfer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Transfer workspace content while keeping connections, personal choices and access decisions local to each environment.

**Architecture:** Admin and Ops share `build_bundle`. The workspace services filter settings in both directions, restrict the SQLAlchemy selection and create private copies. Full and selective preview and apply use the same path.

**Tech Stack:** Python, SQLAlchemy, PostgreSQL, openpyxl, pytest, React, TypeScript, Vitest, Playwright and MkDocs.

**Spec:** [Workspace transfer across environments](../specs/2026-12-11-workspace-transfer-local-data-design.md)

**Mockups:** The spec records the owner's decision to use the existing screen as the reference.

**Transfer diagram:** [Data that moves and data that stays local](../specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels).

## Global Constraints

- Read the spec and `.claude/rules/` files `workspace-transfer.md`, `feature-map.md` (36 and 45), `api-contracts.md`, `card-read-scope.md`, `docs.md`, `frontend-patterns.md`, `i18n-locales.md`, `testing-ci.md`, `vapt.md` and `spec-and-plan-review.md`. Preserve the existing card scope, ZIP size checks, module-specific import protections and content-pack allowlist.
- ZIP version `1`. No new route, schema, permission, migration or cleanup. Preserve the Ops signature, audit and admin permission checks. Never change an existing local grant or publish imported content.
- Start after plan approval. Inventory the working tree and the saved backend draft. Align with the fork's main before backend edits, including the Ruff fix in PR #150. Recover only applicable hunks after a failing test. The draft's recipient import and any copy promising it are obsolete. Leave unrelated work untouched.
- `backend-dev` owns Tasks 1–3. Paths there are relative to `backend/app/services/workspace_io/` and tests to `backend/tests/services/` unless specified. In Git Bash from the root run each named backend set with `./scripts/test.sh --serial tests/services/<file>.py`, using `tests/api/` for API files. Use an isolated Linux test environment for the round-trip suite's `time.tzset` case. Run one set at a time on an isolated database.
- The main session owns Git. At each commit run `ruff format .` then `ruff check .` in `backend/`, run `trail check` at root and resolve or explain matches. Stage only that task's files.

## Review Focus

1. A legacy mail or AI setting could replace the live connection even after preview. Keep runtime and persistent values unchanged (Task 1).
2. An encrypted string can hide directly in a list. Remove it without losing adjacent values (Task 1).
3. An old shares-only selection can grant a stranger access. Ignore all such sheets without consulting recipients (Task 2).
4. A second import can expose a locally edited report or enable OData. Preserve access and content without warnings (Task 3).
5. A duplicate ID can hide a private row and case-insensitive email matching can select the wrong owner. Refuse ambiguous new items in either order (Task 3).

---

### Task 1 — Preserve connections and operational state

**Files** · `bundle.py`, `secrets.py`, `exporter.py`, `applier.py`, `../email_backends/runtime.py` (stale transfer description only). Tests in `test_workspace_io_unit.py`, `test_workspace_applier_exact.py`, `test_workspace_io_roundtrip.py` and `test_extension_secrets.py`.

**Interface** · Adapt `portable_general_settings(general_settings: dict[str, Any] | None) -> dict[str, Any]` and its fixtures from upstream `cb17624b7`. Keep audit redaction constants.

- [ ] Port the upstream regression cases. Replace the old SSO role-map round-trip expectation. Add `test_nested_credentials` asserting `_scrub_encrypted([1, ["enc:x", 2]]) == [1, [2]]` and that the input is unchanged. For fresh and configured targets test old, edited and mixed settings in preview and apply. Include a real ZIP with invalid UTF-8 overflow in the excluded mail row beside a valid currency update. Assert `runtime_calls == []`, no email row in export, unchanged local keys and one result per selected row.
- [ ] Run the four files. Confirm the old exporter emits email settings or the list test retains ciphertext.
- [ ] Replace transfer uses of `strip_secrets` including `_workspace_general_settings` and `_apply_settings`. In `bundle.py` extract `needs_overflow(sheet: str, row: dict[str, Any], key: str) -> bool`. Call it in `parse_bundle` after ZIP validation and before asset access. Skip overflow resolution for `Settings` rows keyed `email_settings` before decoding. Keep the row for counting and skip parsing it in both settings readers. Preserve ZIP guards, asset streaming and bundle lifetime. Filter SSO, MCP, self-registration, sweep and notice keys, extension secrets and encrypted values. Preserve only `enabledTypes` and `portfolioInsightsEnabled` within AI. Merge those keys without erasing connection values. Preserve branding, organization visibility restrictions and PML special handling.
- [ ] Repeat the set plus `test_workspace_io_pml_settings.py`. Require green and confirm no runtime mail writes. Commit `fix: keep instance connections out of workspace transfers`.

### Task 2 — Exclude personal records and sharing lists

**Files** · `bundle.py`, `sections.py`, `exporter.py`, `entities.py`, `applier.py`. Adapt `test_workspace_io_unit.py`, `test_workspace_io_card_favorites.py`, `test_workspace_applier_cards_exact.py`, `test_workspace_applier_exact.py`, `test_workspace_io_roundtrip.py`. Create `test_workspace_io_local_state.py`.

**Interface** · Keep `build_bundle(db: AsyncSession, *, include_archived: bool = False) -> bytes` and `apply_selected(db, bundle, user, *, sheets: set[str], dry_run: bool) -> ApplyResult`. Use `SectionResult.skip("instance_local")` for each selected excluded row, including legacy sheets absent from the active registry.

- [ ] Write `test_local_sheets_never_travel` for both archive options. Assert `{"CardFavorites", "DiagramFavorites", "BookmarkShares", "SavedReportShares"}.isdisjoint(bundle.sheets)` and the same for manifest counts. In `test_workspace_io_unit.py` assert that neither favorite section is registered and that only `DocumentComments` and `DocumentHistory` carry `created_at`. Keep the timestamp checks for other sections. Preserve diagram groups, membership, card links, BO exclusions and owners. Replace the old grant expectation with `test_legacy_shares_only`. For full and selected preview and apply include unknown emails and malformed edit cells. Assert `after_grants == before_grants`, zero conflicts from shares and no resolver call on shares-only selection.
- [ ] Run the named files. Confirm the old exporter still emits favorites and the old importer processes shares.
- [ ] Remove favorite registrations, their special filters, share export and `_apply_bookmark_shares` including its resolver trigger. Extend `needs_overflow` to skip all cells in those four sheets and test an invalid overflow asset in a legacy sharing row alongside a valid item. Count ignored legacy sheets only when present and selected, in a stable order. Keep the two diagram association sheets. Update order assertions to cover every active section plus exact legacy results.
- [ ] Repeat the set and `test_extension_content_pack.py`. Require green with unchanged content-pack permissions. Commit `fix: exclude favorites and access lists from transfers`.

### Task 3 — Copy eligible content privately

**Files** · `bundle.py`, `sections.py`, `entities.py`, `applier.py`, `test_workspace_io_local_state.py`, `test_workspace_io_id_remap.py`, `test_workspace_io_roundtrip.py`, `backend/tests/api/test_workspace_transfer_jobs.py`, `backend/tests/api/test_ops.py`.

**Interface** · Use the existing `EntitySection.export_where` for `Bookmarks` and `SavedReports`. Add workbook-only `workspace_content` to those headers and rows. Its only accepted marked form is boolean true with `visibility="private"`. A row with no marker column requires legacy `public` or `shared` visibility. Skip a present but empty, non-boolean or inconsistent marker as `instance_local`. Define `portable_content_row(row: dict[str, Any]) -> bool` in `bundle.py` for both sheets. Never pass the marker to the ORM.

- [ ] Test `test_new_copy_is_private` and `test_existing_access_is_local` for both models, public and shared sources, fresh and edited destinations. Assert `copy.visibility == "private"`, no shares, and `(view.is_default, view.odata_enabled) == (False, False)` on creation. Check actual workbook rows, manifest counts, private asset absence, card and tag remapping into a wiped inventory, mapped owner and inactive user provisioning. Repeat with old and edited ZIPs, full and selective preview and apply. Verify existing private, different-owner, public and shared rows retain local state and grants, with no access conflict or warning. Test stale references with equal portable content (`healed == 1`) and with just title, description or columns edited (`healed == 0`).
- [ ] Test `test_ambiguous_source` with duplicate IDs in both orders, missing and ambiguous owner emails, malformed markers and absent visibility. Assert two conflicts per duplicate pair, one conflict per new item with no unique owner, and one `instance_local` skip for each malformed marker or unknown visibility. Import without selecting `Users` and assert no missing account is created. Check both row orders and success for unrelated valid items. Verify no preview persistence. Exercise preview and apply with real ZIPs from bytes and paths with invalid UTF-8 overflow in a private report beside a valid large shared view. The excluded private payload stays unread and the eligible view retains its entire query. Keep existing failures for invalid eligible payloads and oversized ZIP members. Extend both API export tests to compare filtered content for equivalent options, retain signed Ops audit coverage and check export-only and import-only users receive 403 for the opposite operation.
- [ ] Run those five files. Expect an unfiltered private source or copied public visibility before the fix.
- [ ] Filter in SQL before asset collection. In `needs_overflow` skip ineligible report and view payloads using the raw marker and visibility, retaining ID and row counts. Never dereference overflow for access flags. Check eligibility again on in-memory bundles. Emit only sanitized copies with the marker, private visibility and false view flags. Check duplicate UUIDs per sheet before filtering. Ignore private unmarked or malformed rows before parsing their payload. On import force local defaults regardless of incoming flags. Resolve report and view owners uniquely from the user mapping after user import, detecting case collisions before collapsing keys. Leave all other entity mappings unchanged.
- [ ] On matching IDs skip private or different-owner rows before any repair. Before `heal_row`, require the same mapped owner and equality of all portable content fields against the decoded original, including title, description, columns and query where applicable. Exclude IDs, timestamps, access flags and owner from content comparison. Skip repair when fields are missing or content was edited. Preserve locally edited rows, grants and flags. Do not query or write share tables. Re-run the five files plus `test_workspace_io_id_bearing_columns.py` and `test_workspace_applier_remap_exact.py`. Require green and commit `fix: import reports and inventory views as private copies`.

### Task 4 — Explain limits and verify the release

**Files** · `backend/app/api/v1/{ops,workspace}.py` (descriptions), `docs/api/openapi.json`, `frontend/src/features/admin/WorkspaceTransferAdmin.tsx` and its `.test.tsx`, `frontend/src/i18n/locales/en/admin.json`, `frontend/e2e/workspace-transfer.spec.ts` (new), `docs/admin/{workspace-transfer,operations,ops-api}.md`, transfer screenshots, `VERSION` and `CHANGELOG.md`.

**Interface** · Keep the existing report shape. Render `workspaceTransfer.report.reason.instance_local` from `skip_reasons`.

- [ ] Have `frontend-dev` add a Vitest case for exclusions before download and apply, private copies, local OData and the expanded localized skip reason. Run `npm run test:run -- src/features/admin/WorkspaceTransferAdmin.test.tsx` in `frontend/` and confirm the missing explanation. Align English keys and fallbacks with the spec. Verify the same test passes.
- [ ] Document both ZIPs, the difference between excluded and existing rows, and full recovery via database and `backend_data` backup. Have `backend-dev` correct the export endpoint descriptions, especially `ops_export`. Regenerate with `python scripts/dump_openapi.py` from the root using the backend venv. Check that the generated descriptions explain the backup limitation, that paths and response shapes are unchanged and that a second run produces the same file. Correct prior draft copy about recipients. Apply one patch version relative to the updated fork and a dated changelog entry. Run `/translate` for all nine other locales. Have `docs-keeper` run `./scripts/docs/docker-docs.sh capture --only 58` then `./scripts/docs/docker-docs.sh all`. Require 10 screenshots, strict build success and zero reference errors.
- [ ] Repeat the Admin and Ops API tests and affected tests and guards including `test_workspace_io_cost_items.py`, `test_workspace_io_licenses.py`, `test_card_read_scope_guard.py`, `test_agent_instructions_budget.py` and `tests/api/test_workspace_transfer_upload.py`. In the backend venv run `pip install -e ".[dev]" --upgrade --upgrade-strategy eager` then `python -m mypy app/`. Require no failures or type errors.
- [ ] Have `e2e-tester` exercise Admin → Settings → Migration → Workspace Transfer, export, preview and apply on demo data. Assert private copies, retained local permissions and the skip explanation using a controlled legacy fixture. Run `./scripts/e2e/docker-e2e.sh all e2e/workspace-transfer.spec.ts` using only the isolated `tea-e2e-<slug>` project and URL printed by the script. Require a passing run. Commit `fix: explain local data and verify workspace transfer`.
- [ ] Before the PR, align with the fork's main and follow `AGENTS.md` in order. Run simplification, affected retests, independent code and security reviews with fixes and retests. Have a fresh agent verify the final diff against scoped rules, map entries 36 and 45, the diagram, current learning and identical agent instructions. Before opening the PR, replace the draft `.trail/learnings/2026-12-11-keep-instance-settings-and-personal-choices-tom.md` via `trail note --replaces` only upon approval. Include the approved learning and the same diagram as feature 36, verify the active learning excludes recipients and commit it with the change. Obtain explicit approvals for any further protected changes. Report mutation results from CI in chat.

## Feature map coverage

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---| --- |
| 10 Costs | 36 Workspace transfer | Retain the shared ZIP size guard and financial reference rules. | 2, 4 |
| 42 Extensions | 36 Workspace transfer | Selective imports keep the same exclusions. The content-pack allowlist stays unchanged. | 2, 4 |
| 36 Workspace transfer | 36 Platform coverage | Document portable content and local choices in the transfer inventory and diagram. | 4 |
| 36 Workspace transfer | 1 Inventory, 18 Diagrams, 21 Reports | Exclude favorites and private content. Create private copies and preserve local access. Editors and readers stay unchanged. | 2, 3 |
| 36 Workspace transfer | 33 Users, 34 Settings, 41 AI and ServiceNow | Keep connections local and preserve the existing user provisioning policy. Map owners by email. | 1, 3 |
| 36 Workspace transfer | 39 REST API, OpenAPI, OData | Ops exports the same filtered bundle. Preserve local OData publication. Keep the routes and their contracts. | 2, 3, 4 |
| 36 Workspace transfer | 45 User manual | Explain both export paths and backup limits. Refresh the transfer screenshot and its coverage entry. | 4 |

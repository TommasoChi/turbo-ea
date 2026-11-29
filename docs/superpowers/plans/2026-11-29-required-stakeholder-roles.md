# Required Stakeholder Roles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development to implement this plan task by task. Steps use checkbox syntax for tracking.

**Goal:** Let creators fill required stakeholder roles, preserve an eligible holder during ordinary edits, and show missing roles in card quality.

**Architecture:** Put the requirement on the role definition. Check create-only authority before writing assignments, and serialize later writes against the card. Keep the existing shared scoring path and refresh persisted quality through existing write and maintenance paths.

**Tech Stack:** FastAPI, Pydantic, SQLAlchemy, PostgreSQL, Alembic, React, MUI, Vitest and Playwright.

**Spec:** [Required stakeholder roles](../specs/2026-11-28-required-stakeholder-roles-design.md).

## Global constraints

- Work in the existing `feat/steakholder-required` worktree in Codex. Keep existing tooling edits in separate commits on the same branch. Never touch `CLAUDE.md`, `AGENTS.md` or `.claude/rules/`.
- Set up the backend venv and frontend dependencies in this worktree using `SETUP.md`. On Windows run the shell scripts through Git Bash. Use the isolated project test database and browser stack.
- Delegate backend work to `backend-dev`, frontend work to `frontend-dev` and browser specs to `e2e-tester`. Run the red test before implementation. Agents leave Git and GitHub actions to the calling session.
- Organization keeps its effective Admin guard and position-role exemption. Ordinary edits keep card read scope and existing stakeholder authorization. API and integration callers may create without stakeholder assignments.
- Read testing, schema and API, workspace transfer, seed, read scope, audit and frontend rules as each task applies. Use focused tests, whole-backend Ruff before each commit, mypy for backend changes, and mutation testing only in CI.
- Leave `UI_SDK_VERSION` and `SDK_VERSION` as they are. Apply one app version bump and changelog entry to the feature PR. Opening or changing a PR requires the owner's request.

## Review focus

| Case | Expected behavior | Task |
| --- | --- | --- |
| An old workbook updates a role already required on the target | Omitted column preserves the flag. Explicit false clears it. | 1 |
| A create request includes a first holder with management grants and an unauthorized additional holder | The request fails in full. Proposed assignments provide no authority. | 2 |
| Two PostgreSQL sessions try to remove the last two eligible holders | At most one removal commits. | 3 |
| The last holder expires without a card edit | Detail shows the missing role at once. Stored score refreshes in the existing hourly maintenance pass. | 4 |
| A slow role response arrives after the creator switches type | It cannot restore old fields or selections. | 5 |

## Task 1 · Role configuration, defaults and transfer

**Owner:** `backend-dev`.

**Files:** `backend/app/models/stakeholder_role_definition.py`, the next revision after the current Alembic head (`205` at plan time), `backend/app/schemas/stakeholder_role.py`, `backend/app/api/v1/stakeholder_roles.py`, `backend/app/api/v1/stakeholders.py`, `backend/app/services/stakeholder_service.py`, `backend/app/services/seed.py`, `backend/app/core/permissions.py`, `backend/app/services/workspace_io/{schema,applier}.py`. Verify the existing generic config exporter feeds the explicit StakeholderRoles columns.

**Contract:** Store boolean `is_required` with `nullable=False` and a false server default. Expose it on the metamodel create/update/list/read responses and on each type-scoped item of `GET /stakeholder-roles?type_key=`. Any legacy role fallback carries false. Return the existing key, label, color, description and translations without adding permission data to the short listing.

- [ ] Write tests in `test_stakeholder_roles.py`, `test_seed.py`, `test_workspace_io_roundtrip.py` and a new `test_alembic_206_required_stakeholder_roles.py` if `206` remains free. Assert exactly the spec's built-in type and role pairs are enabled by both fresh seed and upgrade. On a populated workspace, assert the upgrade keeps existing permissions, labels and assignments. Assert the three new roles have their own type and the exact copied grant set, including Business Sponsor's `card.view_costs`. Assert a restart preserves a saved false flag and archived definition. Assert legacy matched/new transfer yields preserved/false and both explicit booleans round-trip. Assert a non-Admin metamodel editor without `admin.metamodel` gets 403.
- [ ] Run those test files with `./scripts/test.sh tests/api/test_stakeholder_roles.py tests/services/test_seed.py tests/services/test_workspace_io_roundtrip.py tests/services/test_alembic_206_required_stakeholder_roles.py`, substituting the actual migration test path if numbered differently. Expect failures on the missing flag and new seeds.
- [ ] Add the column and guarded one-time data migration. Reuse the Cost Controller insert-missing seed path and the existing role grant definitions. Seed roles only for the matching built-in types, including existing workspaces. Leave Organization's position flag independent. Reuse the existing role audit format and transfer boolean decoder. Treat a missing legacy column separately from an explicit false cell.
- [ ] Set the required flag in the lightweight role listing from the live table. Wire flag edits and required-role archive/restore into the existing `rescore_card_type` hooks. The scorer starts using the flag in Task 4.
- [ ] Repeat the focused tests and migration upgrade/downgrade guard against the actual head. Expect a clean round-trip and no change outside the exact seeded pairs. Prepare a scoped backend commit.

## Task 2 · Create the card and its first stakeholders

**Owner:** `backend-dev`.

**Files:** `backend/app/schemas/card.py`, `backend/app/api/v1/cards.py`, `backend/app/services/stakeholder_service.py`, `backend/app/api/v1/users.py` and `backend/app/core/user_eligibility.py`. Tests in `backend/tests/api/{test_cards,test_users}.py`.

**Contract:** `CardStakeholderInput(role: str, user_id: UUID)` and optional `CardCreate.stakeholders` with empty default. The create route grants one holder per active required role after its current type, subtype and Organization checks. Optional or additional holders require independent ordinary authority. Exceeding it returns 403 with `stakeholder_assignment_permission_required`. Unknown or archived role, duplicate pair, missing, disabled or expired user, and conflicting Organization inputs return 422. General picker uses `GET /users?eligible_for_stakeholder=true` with lite identities. Preserve the existing Organization candidate filter and effective Admin check. Define a shared SQL predicate `eligible_stakeholder_user(now: datetime) -> ColumnElement[bool]` for an active account with `access_expires_at IS NULL OR access_expires_at > now`. Use one captured UTC instant per operation for candidate selection, validation, the later guard and quality. An account is ineligible at the instant its access expires.

- [ ] Add API tests for a creator without stakeholder management. Assert one Cost Controller and one Business Sponsor succeed in one Initiative create. In a rejected create, have the actor nominate themselves as IT Project Manager, whose grant would allow later stakeholder management, and submit a second distinct Cost Controller or an optional assignment. Assert the structured 403 and zero card, assignment or event rows. Test that an authorized manager can submit these entries. Test 422 separately for an unknown role, archived role, duplicate pair, missing user, disabled user and expired user. Test omitted and empty lists, including an Initiative create with no implicit assignment. Test Organization legacy, identical and conflicting representations. With pinned time test eligible listing and create rejection at `expiry == now`. Check that the filtered list exposes lite identities and cannot widen the Admin-only Organization filter.
- [ ] Add an atomicity test that injects a failure after the card and first assignment have been flushed, while the second is written. Confirm the failure reaches the request transaction and use a fresh database session to assert there are no committed card, assignment or event rows.
- [ ] Run `./scripts/test.sh tests/api/test_cards.py tests/api/test_users.py`. Expect failures on the new contract and candidate filter.
- [ ] Add schema and call the existing create authorization first. Bulk-load live definitions and candidate users. Use `PermissionService.has_app_permission(db, actor, "stakeholders.manage", card_type_key=..., subtype=...)` for ordinary authority before a new card has assignments. At that point the card has no pre-existing direct or inherited stakeholder grant. The create route cannot obtain `card.manage_stakeholders` from any proposed entry. The existing stakeholder endpoints can use that permission on the saved card. Count distinct holders per role after rejecting duplicate pairs. Evaluate every input before card creation, resolving Organization aliases under the current guard. Then create card, assign roles, emit the normal stakeholder events and rescore in the existing transaction. Keep caller-owned commit.
- [ ] Add the picker query flag using the same active and unexpired predicate as assignment validation. Preserve existing default listing behavior.
- [ ] Repeat the focused tests plus `tests/api/test_organization_write_access.py`. Check rollback and no event rows on rejected create. Prepare a scoped backend commit.

## Task 3 · Preserve the last eligible holder and support replacement

**Owner:** `backend-dev`.

**Files:** `backend/app/services/stakeholder_service.py`, `backend/app/api/v1/stakeholders.py`, `backend/app/services/survey_apply.py`, `backend/app/api/v1/surveys.py`, `backend/app/schemas/common.py`, `mcp-server/turbo_ea_mcp/server.py` only if the MCP response drops the new fields. Tests in `backend/tests/api/test_stakeholders.py`, `backend/tests/api/test_surveys_lifecycle_stakeholders.py`, `backend/tests/services/test_survey_apply.py` and `mcp-server/tests/test_write_tools_v2.py`.

**Contracts:** `POST /stakeholders/{stakeholder_id}/replace` with `StakeholderReplaceRequest(user_id: UUID)` keeps the current card and role. Return the resulting stakeholder in the existing response shape. Single-request conflict uses 409 and `required_stakeholder_last_holder`. Bulk preserves its row-result contract, with optional `error_code` and `http_status` fields on a failed row. Eligibility uses the same active and access-expiry predicate as Task 2.

- [ ] Test sole eligible holder deletion and move, removal with another eligible holder, inactive and expired remaining holders including `expiry == now`, retired definition, position-role exemption, self-unsubscribe of a required Observer and survey answer replacement or removal. Test replacing the last holder in one request, a failed replacement preserving the original and a caller without scope getting the existing 403 or 404.
- [ ] For bulk and MCP run a mixed batch with one valid row and one that removes the last eligible holder in preview and apply. Check that both return the same row status, `409` and conflict code for the refused op. Preview leaves every row unchanged. Apply commits only the valid row.
- [ ] Add a two-session PostgreSQL test. Use `test_engine` with fixtures committed before the two writers start and clean up committed rows, following `tests/services/test_organization_cone_activation_revocation.py`. Start with two eligible holders, issue two competing removals through the real write paths, let the first commit and assert the second returns 409 and one eligible holder remains.
- [ ] Run `./scripts/test.sh --serial tests/api/test_stakeholders.py tests/api/test_surveys_lifecycle_stakeholders.py tests/services/test_survey_apply.py` and the affected MCP test file from `mcp-server` with `python -m pytest tests/test_write_tools_v2.py -q`. Expect missing-conflict and missing-replacement failures.
- [ ] Introduce the shared service guard for an existing card. Serialize writes on the card row and reread assignments and current assignment authority under the lock. Include add, update, delete, replace, bulk, self-observe and survey writers that mutate that assignment set. Acquire multi-card locks in sorted ID order before applying rows. When a survey takes pair locks, take them before its ordered card locks. For a role, compare eligible holder IDs before and after the operation. Reject only transitions from at least one eligible holder to none for an active required non-position role. For a survey answer, check its final role set before any stakeholder write. Keep import, user deactivation, archival and rollback paths exempt.
- [ ] Implement replacement as a role-preserving atomic operation. Reuse existing event and rollback conventions for adding the new holder and removing the old one. If the new holder already occupies that role, retain the existing target row and remove the old one. Replacing a holder with themselves is a no-op. Rescore once per operation. Keep current read scope, permissions and Organization Admin checks before reporting details.
- [ ] Propagate the domain conflict to the single API, bulk rows, both survey modes and MCP tool output. Retain existing preview isolation and partial-success behavior for ordinary bulk ops.
- [ ] Rerun the focused tests plus role and mutation-batch rollback tests for the modified replay paths. Verify the two-session test commits exactly one removal. Prepare scoped backend and any MCP commits.

## Task 4 · Score missing required roles and refresh stored quality

**Owner:** `backend-dev`.

**Files:** `backend/app/services/data_quality.py`, `backend/app/schemas/card.py`, `backend/app/api/v1/cards.py`, `backend/app/api/v1/users.py`, `backend/app/main.py`. Tests in `backend/tests/services/{test_data_quality,test_main_loops}.py`, `backend/tests/api/{test_data_quality_breakdown,test_users}.py`.

**Contract:** Extend the existing `load_scoring_context` and `load_scoring_facts` types. Add optional `missing_stakeholder_roles` on the stakeholder factor with entries containing a role key, label and translations used by the role-label resolver. The existing weight is awarded only when every active required role has an eligible direct holder. Keep the former `counts_for_quality` behavior for types without required roles.

- [ ] Test one missing required role with a 20-point stakeholder factor leaves 80 points for a card otherwise complete. Test that inactive, expired and inherited holders cannot fill it, positive coverage for all eligible roles, absence of holder identities, no-required fallback, and one grouped assignment query for a batch. At `expiry == now`, the detail reports the missing role. Test stored score refresh in one explicit maintenance tick with pinned time after expiry. Cover immediate stored rescore for administrator user deactivation and account reactivation, and one-time rebuild after upgrade.
- [ ] In a populated fixture, enable a required flag on an unfilled role, disable it and then fill a required role via an assignment. After each committed edit, verify inventory and report responses match the corresponding detail score before any hourly tick.
- [ ] Run `./scripts/test.sh tests/services/test_data_quality.py tests/services/test_main_loops.py tests/api/test_data_quality_breakdown.py tests/api/test_users.py`. Expect the current one-holder scoring and missing refresh tests to fail.
- [ ] Load active role flags and their labels with the type context. Group direct assignment facts by card and role in the same batched query, recording eligibility for required roles and preserving the existing fallback. Keep the detail route on its existing card read scope and reuse the same scoring function for the stored value. A zero stakeholder weight leaves the numeric score unchanged, while the breakdown can still name the missing role.
- [ ] Reuse `rescore_cards(db, card_ids)` on the cards affected by user activation, deactivation or expiry edits. In `_ops_access_maintenance_once`, use `access_expires_at <= now` for active accounts at the expiry cutoff. Capture the accounts deactivated by that tick, rescore their affected cards before commit, and preserve the existing return tuple. Reuse the existing one-shot quality rescore marker pattern for this schema upgrade. Keep work in bounded batches and preserve caller-owned transactions.
- [ ] Verify stored scores appear in the same inventory and report fields after refresh. The detail uses current eligibility immediately. Time-based expiry reaches the stored score at the next successful hourly maintenance tick. Record this timing in the manual and the Test Plan. Repeat focused tests and prepare a scoped backend commit.

## Task 5 · Metamodel, create, replace and quality UI

**Owner:** `frontend-dev`. Starts once Tasks 1 to 4 publish the contracts above.

**Files:** `frontend/src/types/index.ts`, `frontend/src/features/admin/metamodel/StakeholderRolePanel.tsx`, `frontend/src/components/CreateCardDialog.tsx`, `frontend/src/features/cards/sections/{StakeholdersTab,DataQualityBreakdownContent}.tsx`, the adjacent tests and English locale namespaces used by those components.

- [ ] Extend the existing adjacent tests first. Pin the labelled Required switch only on active rows, a successful PATCH and a failed save that restores the old flag. In CreateCardDialog, assert an eligible creator is preselected only for active required Initiative IT Project Manager. Clearing the preselection stays empty after a rerender and blocks saving. Choosing another eligible person sends that exact `{role, user_id}` pair. Pin type switches and delayed responses, a custom role whose resolved label differs from its key, Retry after role lookup failure, existing Organization nominations and optional absence of a payload for types with no required roles. Test replacement sends one request, leaves the old row on failure, and exposes the typed conflict on a removal. Test that quality names missing roles without displaying user names.
- [ ] Run from `frontend`: `npm run test:run -- src/features/admin/metamodel/StakeholderRolePanel.test.tsx src/components/CreateCardDialog.test.tsx src/features/cards/sections/StakeholdersTab.test.tsx src/features/cards/sections/DataQualityBreakdownContent.test.tsx`. Expect missing switch, dialog, replacement and detail behavior.
- [ ] Pass the column flag through the existing admin role API and local state. Use the shared creation dialog's person picker pattern and the existing stakeholder editor's selection behavior. Fetch roles via `useApiQuery` for the selected type, use the eligible-user endpoint and reset picks on type change. Preselect the Initiative creator only at initialization. Keep explicit manual changes. Block creation in the dialog until required data and selections are ready. Retain the existing Organization nominee field when its role is optional and use a single picker when it is required.
- [ ] Implement the replacement action in the existing stakeholder row edit experience, reusing the shared authorization state and API client. Render missing role labels through the metamodel resolver in the existing quality factor. Add English keys and preserve existing loading, error and accessibility patterns.
- [ ] Repeat the focused tests. Include the other CreateCardDialog tests selected by the frontend related runner, plus TypeScript and relevant Biome checks. Prepare a scoped frontend commit.

## Task 6 · Contracts, documentation and pre-PR verification

**Owners:** calling session for Git and sequencing, `e2e-tester` for browser specs, translator and `docs-keeper` for locale parity and manual checks.

- [ ] Regenerate `docs/api/openapi.json` with `python scripts/dump_openapi.py`. Inspect changes for role endpoints, `POST /cards`, user picker filter, replacement, bulk error fields and quality detail. Explain upgrade effects, selection, replacement and quality behavior in `docs/admin/metamodel.md`, `docs/admin/workspace-transfer.md` and `docs/guide/card-details.md`. Add the app minor version and changelog once.
- [ ] Run `/translate` for changed locale and manual inputs, and run `docs-keeper` checks. Run diff-targeted backend, frontend and applicable MCP tests with the corresponding guards. From the worktree backend venv, refresh dev deps as documented and run `python -m mypy app/` and Ruff.
- [ ] Ask `e2e-tester` for `frontend/e2e/required-stakeholder-roles.spec.ts`. Verify the admin Required switch, a creator choosing all roles with an editable Initiative preselection, a permitted replacement, and quality naming missing roles on an older or imported card. Run only the affected specs using `scripts/e2e/docker-e2e.sh all e2e/required-stakeholder-roles.spec.ts` on the disposable stack. Route product findings to the owning dev agent.
- [ ] Run `code-simplifier`, rerun its touched tests, then independent `code-reviewer` and `security-reviewer` in order with fixes and retests. Run `vapt` for the new authorization and migration on the isolated stack. Review applicable project instructions and proposed learnings with the owner without editing protected files.
- [ ] Record exact test and review scope. Run `trail check` before commits and any approved publication. When the owner requests the PR, fill the template and record both independent security passes for the current diff. Read mutation results and module floors from CI.

## Agent's calls

- A dedicated replacement endpoint preserves the current role-change PATCH contract and makes the one-operation workflow explicit. It keeps the role unchanged and leaves ordinary role editing on the existing endpoint.
- A failed required-role lookup offers Retry and keeps the dialog from saving on incomplete information. Integration callers can still send an empty list.
- The live detail and mutation guard use the expiry predicate at the time of the request. Reuse the existing hourly account maintenance for persisted scores affected solely by time. This gives inventory and reports a bounded refresh without a new scheduler.

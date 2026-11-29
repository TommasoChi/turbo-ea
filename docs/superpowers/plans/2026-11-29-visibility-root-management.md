# Visibility root management implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans. Steps use checkbox syntax for tracking.

**Goal:** Revoke and atomically replace confirmed Organization roots from the existing administration UI.

**Architecture:** Extend the small Organization-cone settings service and schema. Keep the existing inheritance query and stored state model. The UI reuses CardPicker with a root-scoped searchSource.

**Tech Stack:** FastAPI/Pydantic, async SQLAlchemy, React, MUI, Vitest, Pytest, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-29-visibility-root-management-design.md`

## Global constraints

- Only another active Organization already without Parent is an eligible replacement; never rewrite Parent links.
- Effective Admin plus admin.settings and CardReadScope(module); no migration, new dependency, local mutation run or VAPT.
- Primary checkout only, dedicated branch, no worktrees; agents never commit or push.
- English keys first; translation then manual verification before final targeted tests; test runs never overlap.

## Review focus

- A target becomes a child while a dialog is open: reject without revoking the source (backend task).
- A source was revoked by another request: replacement returns 409 without changing the target (backend task).
- Multiple confirmed roots: revoke only the selected root and preserve direct permissions (backend task).
- More than 25 candidate roots: server paging/search still offers the desired root (frontend task).
- Mutation failure or late read: preserve useful error/confirmation state without showing success (frontend task).

## Task 1: Backend contract, atomic service and regression tests

**Owner:** backend-dev. **Files:** `backend/app/schemas/organization_cone_settings.py`, `backend/app/services/organization_cone_settings.py`, `backend/app/api/v1/settings.py`, `backend/tests/api/test_organization_cone_settings.py`; add focused service tests under `backend/tests/services/` if needed.

**Interfaces:** GET adds include_confirmed/search and root.confirmed; PATCH roots/{root_id} accepts confirmed/replacement_root_id and returns 204, exactly as the spec. Existing review_roots gains optional keyword arguments; add `update_root(db, user, root_id, payload)` for validation, locks, writes and persisted events, returning the actual root changes for the settings controller to audit and commit. This follows the existing route audit guard without changing its scope.

- [x] Write API tests first: all-root listing excludes children/orphans/inactive cards; revoke changes connected → unconfirmed_root, repeat produces no event; replace changes exactly two roots when the target is unconfirmed and only the source when the target is already confirmed; invalid/stale targets change neither. Assert 403 for non-Admin/impersonation, 404 for hidden/missing IDs and 422 for malformed/unknown payload fields.
- [x] Cover literal search `%`/`_`, the 200-character limit, filtered total and pagination; a stale source returns 409 with unchanged target/audit. Preserve `updated_by` attribution on each changed root.
- [x] Stop before implementation and give the parent the test paths/names; parent runs and observes the failing tests against the old code.
- [x] Implement schemas, parameterized ORM search, sorted row locking, validation and event/audit writes; preserve legacy generic card confirmation.
- [x] Use `with_for_update(key_share=True)` (FOR NO KEY UPDATE) for root rows. The regression `test_uncommitted_root_review_does_not_block_a_parent_foreign_key_write` must prove a second session can flush a Parent FK while the root-review transaction stays open; observe its failure with the old lock before applying the fix.
- [x] Add assertions that revocation removes descendant-derived grants, leaves direct/unrelated grants and Parent links intact, and reconfirmation restores inheritance on the next request.
- [x] Parent runs the changed test files plus relevant card scope/auth/permission/audit/updated-at guards, then mypy with the CI-aligned environment. No whole suite.

## Task 2: Administration controls and interaction tests

**Owner:** frontend-dev. **Files:** `frontend/src/features/admin/metamodel/OrganizationVisibilityConesControl.tsx`, adjacent `.test.tsx`, `frontend/src/types/index.ts`, `frontend/src/i18n/locales/en/admin.json`.

**Interfaces:** Consume the exact Task 1 HTTP contract; root searchSource maps CardPicker page/page_size/search to root offset/limit/search, include_confirmed=true, mapping roots to `{id,name: name + " (" + id + ")",type:"Organization"}`. Set `pageSize={25}` and pass the source ID through `excludeIds`; verify offset 25. The root PATCH returns no body: never read `.enabled` from its result.

- [x] Write failing interaction tests for confirmed rows and revoke/cancel/replace; parent observes the focused red run before runtime changes.
- [x] Implement confirmation dialogs and root CardPicker. Preserve existing global-switch concurrency guards; invalidate stale reads after mutations, refresh all mounted controls and clamp an empty final page.
- [x] Test server-side picker search/paging, same-name UUID disambiguation, selection excluded self, disabled controls while saving, real 204 undefined responses, errors retaining dialog and no premature success; refresh authoritative state after ambiguous failure/409, including remount, before enabling further actions. Old global enable/disable tests must pass.
- [x] Parent runs only related Vitest files, touched-file ESLint/Biome and frontend TypeScript checking, sequentially after backend tests.

## Task 3: Integrate and independently verify

**Owner:** parent session, with required project agents. **Files:** `VERSION`, `CHANGELOG.md`, generated `docs/api/openapi.json`, relevant English manual page and translation siblings, `frontend/e2e/visibility-cones.spec.ts`.

- [x] Bump VERSION once (minor feature) and add one concise user-facing changelog entry. Regenerate OpenAPI via backend Python and `scripts/dump_openapi.py`.
- [x] Update the existing manual section; run translate agent, then docs-keeper strict manual/image checks before final targeted tests. No screenshots of the owner's instance.
- [x] e2e-tester writes and runs the root-confirm/revoke/change main flow on tea-e2e with explicit spec paths and disposable data; never VAPT. Adapt existing visibility-cones.spec.ts to the new root PATCH and paginate/find its test root rather than assuming the first page, then include it in the selected browser run.
- [ ] Complete formal security review in an effectively read-only session. Simplification, targeted retests, the full branch code review and all six finding fixes are complete; a fresh rules comparison found no rule changes needed. Security stopped at preflight because the child inherited workspace-write permissions; neither security checklist has run.
- [x] Before any commit run backend Ruff format/check and trail check. Before publication sync main, record test evidence and CI-only mutation limitation, and use the exact PR template when PR creation is authorized. Ask about a learning only if a real non-obvious lesson warrants saving; never invent a status note.

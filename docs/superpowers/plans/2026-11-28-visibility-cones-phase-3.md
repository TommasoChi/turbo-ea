# Visibility cones phase 3

**Goal.** Release list visibility and the workspace activation switch together. Start with the mutation follow-up from PR #97 on the same branch.

**Design.** [Visibility cones](../specs/2026-11-27-visibility-cones-design.md), especially R6, R7, R9–R12. Phase 2 shipped in PR #97. Branch from the current `origin/main` after that PR. For this run it points to merge `eec54b27f`.

**Architecture.** PostgreSQL and SQLAlchemy supply one eligibility query for inherited card grants. Card and reference queries keep inherited membership in SQL. Python consumers resolve only their current candidates. FastAPI owns the admin contract. React and MUI expose it in the Organization Stakeholders panel.

## Global constraints

- Keep the phase 2 rules for Organization writes, live position holders, unrestricted depth, orphaned branches, cost and license grants and private provenance. Only an effective built-in Admin approves activation and changes the chart.
- Keep direct assignment data, personal views and independent application permissions. Use existing authorization and audit interfaces. Add no table or cache.
- Run tests against isolated PostgreSQL. Start each runtime task with a failing test, then run the touched tests. Never loosen a current guard or mutation floor.

## Review focus

- Missing, false and malformed activation values and prompt revocation in another session are tested in tasks 2 and 4.
- A denied type or subtype, reference type mismatch, malformed reference ID, nested omission, bounded candidates, list admission and the unrestricted path are tested in task 3.
- Impersonation and confirmation races are tested in task 4. Task 5 covers transfer into an active destination, including legacy unconfirmed roots and orphans.

## 1. Follow up on mutation results

- [x] Inspect the backend mutation artifact from PR #97, run `46136641392`, job `140953403984`. Its 914 surviving mutations include 585 in the seven modules below their floors. The largest groups are platform migration (240) and workspace transfer (196).
- [x] Add regressions for import authorization, pending and existing identity, effective Admin checks, 403/404, stale relation targets, chart state and actor attribution. Cover the same boundaries in card creation, writes, approval, survey responses and rollback. Cover direct and inherited permissions, source disclosures and domain grants.
- [x] Run the targeted groups below in one isolated database run at a time. The import groups passed 311 cases, card writes and lifecycle groups passed 325, and permission regressions passed 9. The current mutation floors and suppressions are unchanged. Only the next CI artifact measures changed-line mutations; its scope differs from PR #97 and cannot confirm all historical survivors.

| Historical module | Survivors | Behavior and test files under `backend/tests/services/` |
| --- | ---: | --- |
| `migration/apply.py` | 240 | Staged authorization, identity and lock refresh in `test_migration_authorization.py` and `test_migration_apply_exact.py`. |
| `workspace_io/applier.py` | 196 | Orphan changes and events, position-role flags, matrix, links and preview in `test_workspace_applier_cards_exact.py` and `test_workspace_applier_exact.py`. |
| `card_write_service.py` | 43 | Admin gates, create states, reattachment and archive in `test_card_write_validation_exact.py` and `test_organization_review_boundaries.py`. |
| `permission_service.py` | 40 | Grant intersection, source privacy and stable provenance in `test_organization_cone_permissions.py`. |
| `rollback_service.py` | 38 | The parent and orphan state change independently in `test_rollback_apply_exact.py`. |
| `survey_apply.py` | 21 | Relation authorization, actor and mixed answers in `test_survey_apply.py`. |
| `card_approval.py` | 7 | Child strategy event and exact state difference in `test_card_approval_exact.py`. |

Pass the corresponding `tests/services/<file>` paths to `./scripts/test.sh --serial`. An ordinary regression proves its assertions on the live code. Explicit and equivalent default arguments, redundant re-reads of the stored type, and UUID-to-string conversions with identical ordering are candidates for equivalence. Keep them distinct from unmeasured mutations.

## 2. Share the relational eligibility query

**Files.** `backend/app/services/organization_cones.py`, `backend/app/services/permission_service.py`, `backend/tests/services/test_organization_cone_permissions.py`.

- [x] Add a failing test that compares bounded inherited grant rows and the relational set of readable cards for a manager. Include an archived target role, a grant without `card.view`, a peer, a vacant intermediary, an expired holder and an orphan. Exercise two subjects in one SQL statement.
- [x] Factor the existing role joins into one selectable. Keep the point resolver's cardinality and provenance. Expose a distinct card-ID select for an active inherited `card.view`, with no synthesized assignments or Python list of inherited IDs. Each use in a statement can coexist with a different subject or alias.
- [x] Read `AppSettings.organization_visibility_cones` in the same SQL statement as inherited grants. A missing row means disabled. The dedicated boolean isolates revocation from older writers that replace the entire General settings document. Restrict activation writes to task 4, with transfer handling in task 5. Test new and upgraded workspaces and an authorized stored value surviving restarts. Point and relational checks share that condition. Read it without a process cache. Ship activation together with SQL and Python parity.
- [x] Add Alembic revision 205 to create the flag with a false database default and clear the obsolete JSON key on upgrade. Prior workspace imports could pass arbitrary General settings through. Test removal of a preexisting true value, survival of unrelated keys and no changes to rows without the reserved key. Later startup preserves the Admin's saved setting.
- [x] Run `tests/services/test_organization_cone_permissions.py` and the committed-revocation tests. Preserve grant attribution, target readability for inherited writes and application-only admission.

## 3. Apply the grant in CardReadScope and its callers

**Files.** `backend/app/services/card_read_scope.py` and the existing consuming modules. Tests start in `backend/tests/services/test_card_read_scope.py`, `test_card_read_scope_guard.py`, `backend/tests/api/test_read_scope_sentinel_sweep.py` and `test_cards_type_read_permissions.py`.

- [x] Add failing parity tests for `clause`, `ref_clause`, `readable`, `readable_card_ids`, `hidden_card_ids` and the point check. Run both modes, with the switch on and off, type and subtype View Deny, and direct and inherited grants. Test the explicit application-only `include_stakeholders=False` separately. Include NULL and malformed reference IDs. An inherited reference branch must match the real card type when the payload supplies one.
- [x] Build SQL membership from the selectable in task 2. Preserve existing type and subtype predicates, direct grants and no-reference behavior. Keep `clause() is None` and no cone query on unrestricted routes. Keep `can_browse_inventory` independent from stakeholder grants.
- [x] Before any synchronous readability check whose authorization includes stakeholders, look up a single loaded card or prefetch inherited membership once at the async boundary for the bounded candidates. Deletion and missing subtype must retain the existing policy. Derive hidden existing IDs with the relational predicate. Test BPM replacement with a readable inherited link the manager removes, a hidden existing link the server retains and a deleted card link the server can remove.
- [x] Verify each caller against current source. Python consumers include `backend/app/api/v1/{cards,bpm,bpm_workflow,eol,todos}.py` and `backend/app/services/{bo_relationship,card_lifecycle,card_query,cost_import,mention_service,tag_service}.py`. For SQL consumers such as `cost_filters._readable`, verify inheritance through their existing `where` predicate. Keep BO application-only paths. Keep assignment identity queries direct.
- [x] Extend the sentinel and inventory tests with an allowed manager, a denied peer and aggregate, nested and reference omissions, with the switch on and off. A manager with only an inherited grant can fetch one card and gets 403 on list admission. With a type-level Allow for A, that same manager can browse and sees a card of denied type B in both results and totals through the cone. Verify personal feed, assignment counts and notification recipients using a direct holder and their manager.
- [x] Compare small and large subtrees at fixed page and candidate sizes. Assert unchanged SQL statement counts and bound parameter counts and zero cone work on the unrestricted path. Test application-only scope independently. Add a guard for missed Python adapters where the guard can identify them reliably.
- [x] Run the scope, API and modified consumer tests before merging activation behavior into the branch. The consumer run passed 675 cases. Four cases with Windows connection resets passed on rerun. The local run excluded the existing parser performance test after it stalled.

## 4. Add Admin activation and explicit root review

**Files.** `backend/app/api/v1/settings.py`, `backend/app/schemas/`, `backend/app/schemas/card.py`, `backend/app/services/card_write_service.py`, `backend/app/services/organization_cones.py`, matching API/service tests.

- [x] Test missing/off/default, enabling only with explicit review, and Admin, Member with administrative keys and Admin impersonating Member. A non-Admin cannot read or change the setting or confirm a root. Test 404 for a hidden card. Denials leave state and audit unchanged. Test malformed input, unrelated setting preservation and no-op audit behavior.
- [x] Add `GET /settings/organization-visibility-cones` and `PATCH /settings/organization-visibility-cones` under the existing API prefix. GET returns `{enabled, roots: [{id, name}], total}` for active `unconfirmed_root` Organizations, ordered by name then ID. `offset` defaults to 0, minimum 0. `limit` defaults to 25, range 1–100. PATCH returns `{enabled}`. Require strict boolean `enabled` and optional strict boolean `reviewed`. Enabling requires `reviewed: true`. Test ordering, bounds, invalid input and error responses. Define Pydantic and TypeScript contracts. Use effective built-in Admin, service-owned settings logic, row locking, a single-column update and existing audit plumbing.
- [x] Test Admin confirming a legacy active root via the existing card PATCH with `confirm_organization_root: true`. Reject confirmation of an orphan, child, inactive card, ordinary card or a request also changing Parent or reattaching. Read persisted state under the write lock. Verify exactly one state-change event across a retry and verify the acting Admin. Keep explicit reattachment as the route back for true orphans.
- [x] Keep valid branches active while ambiguous roots remain. Test a separate database session using the real switch before and after committed disable. Check point, reference and list visibility, an inherited-only write, effective permissions and a direct control. Re-read the successful manager action's event and verify that it contains the acting manager and no inherited authorization provenance.
- [x] Regenerate `docs/api/openapi.json` with `scripts/dump_openapi.py` and verify exact output.

## 5. Preserve destination policy on transfer and provide the UI

**Files.** `backend/app/services/workspace_io/{applier,exporter}.py`, workspace tests, `frontend/src/features/admin/metamodel/StakeholderRolePanel.tsx`, the frontend contracts and tests, `frontend/src/i18n/locales/en/admin.json`.

- [x] Test import preview and apply with both destination states and missing, true and false source values. Preserve unrelated imported settings. Keep activation out of exports and out of the applied General settings. Include a bundle with only the reserved key, preview rollback and a repeated no-op apply. In an active destination check actual reads from an unrelated valid branch, an imported orphan before and after reattachment, and an ambiguous root before and after confirmation.
- [x] Show the switch above the role list only for the effective built-in Admin on Organization. Do not request the review list when impersonating Member. Show the ambiguous root page and allow explicit confirmation. Give each root a distinct link to its card. Refresh a newly mounted panel when an earlier save completes. Explain that unresolved branches stay inactive and true orphans need reattachment. Require an explicit dialog confirmation for enable. Use the request hooks and preserve server state after errors. On page refresh after confirming its last root, return to the last nonempty page and ignore late responses.
- [x] Add focused Vitest coverage for display by type and role, confirmation, toggling, failure, pagination and stale responses. Verify root import and confirmation, activation and deactivation in `frontend/e2e/visibility-cones.spec.ts` on `tea-e2e`. The 55 frontend tests and the browser scenario passed.

## 6. Verify the integrated branch

- [x] Update `docs/admin/metamodel.md` and `docs/guide/card-details.md` for activation, chart review, direct and inherited behavior, and check screenshot references. Run the translator for strings and manual, then `docs-keeper` and the strict manual build. Advance `VERSION` and `CHANGELOG.md` once for phase 3.
- [x] Run targeted backend and frontend tests, affected guards, locale parity and OpenAPI parity. Record test evidence and differences from the PR #97 mutation scope. Leave mutation execution to CI.
- [ ] Follow the code simplification and review chain and isolated permission verification before opening a PR. Then review the touched rules. Ask before editing them or writing any Trail learning.

## Agent's calls

- Keep activation in a dedicated workspace-local column on the existing settings row. Migration and workspace transfer discard the old `organizationVisibilityCones` JSON key. Keep the phase 2 chart states.
- Preserve direct lookups and subtype-aware filters. Add the inherited select only to restricted scopes. Use the saved flag in that query so an otherwise unrestricted mode can still avoid cone work.
- Confirm valid legacy roots through the existing card patch and list them separately in the settings response. A review acknowledgement allows activation while unresolved branches remain inactive.
- No new event provenance fields. Existing actor attribution applies to card and settings writes.

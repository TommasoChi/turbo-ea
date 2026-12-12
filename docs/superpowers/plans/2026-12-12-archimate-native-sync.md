# T5 — Native ArchiMate Sync and formatting implementation plan

> **For agentic workers** — Use `superpowers:subagent-driven-development` with the named project agents, or `superpowers:executing-plans` for the same ordered tasks. The parent owns Git and review handoffs. Track work with the checkboxes below.

**Review basis** — Regenerated against [the twice-reviewed design](../specs/2026-12-11-archimate-native-sync-design.md) at `6cecfa9c4`. Changes to the design after this baseline take precedence. Review the two provisional behaviours below with the owner before implementing them.

**Tech stack** — FastAPI, Pydantic, async SQLAlchemy, PostgreSQL, Alembic, React, TypeScript, MUI, diagram-js, native Exchange XML, Vitest and Playwright.

**Goal** — From a native diagram, review changes to names, mappings and inventory links. Save precisely the confirmed changes together. Format each occurrence independently. Preserve manual choices through Sync and reopen. Keep the existing drawing on failures, and return a safe read-only view after a scope loss.

**Architecture** — The existing diagram-js host presents the proposals. A server planner owns authorization, comparison and the mapping of native IDs to inventory. Apply uses the same planner, the existing relation writer and one transaction. Preserve the current Exchange format.

**References** — [T5 spec](../specs/2026-12-11-archimate-native-sync-design.md) · [Interactive mockup](../specs/2026-12-11-archimate-native-sync-design-assets/mockup.html) · [Review panel](../specs/2026-12-11-archimate-native-sync-design-assets/review.png) · [Confirmation](../specs/2026-12-11-archimate-native-sync-design-assets/confirm.png)

![T5 native review](../specs/2026-12-11-archimate-native-sync-design-assets/review.png)

![T5 confirmation](../specs/2026-12-11-archimate-native-sync-design-assets/confirm.png)

[Interactive formatting](../specs/2026-12-11-archimate-native-sync-design-assets/format.html) · [Object](../specs/2026-12-11-archimate-native-sync-design-assets/object.png) · [Relationship](../specs/2026-12-11-archimate-native-sync-design-assets/relationship.png) · [Filtered view](../specs/2026-12-11-archimate-native-sync-design-assets/filtered.html)

![Object border and text controls](../specs/2026-12-11-archimate-native-sync-design-assets/object.png)

![Right-click menu and a moved vertical relationship name](../specs/2026-12-11-archimate-native-sync-design-assets/relationship.png)

![Filtered read-only diagram](../specs/2026-12-11-archimate-native-sync-design-assets/filtered.png)

### Five independent formatting examples

[Open the interactive comparisons](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html). Each tab isolates one requirement. The left drawing is the reference and the right drawing responds to the controls. The fourth tab supports dragging and keyboard nudges. Use the [full diagram](../specs/2026-12-11-archimate-native-sync-design-assets/format.html) to combine changes and try the context menu. The examples demonstrate proposed interactions, with no storage or inventory calls.

**1. [Object border](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#bordo)** — Change only the border. Compare the fill, glyph and label.

![Object border before and after](../specs/2026-12-11-archimate-native-sync-design-assets/compare-bordo.png)

**2. [Relationship line](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#linea)** — Change stroke and arrow colour together. Compare endpoints, route and label.

![Relationship line before and after](../specs/2026-12-11-archimate-native-sync-design-assets/compare-linea.png)

**3. [Object text](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#testo)** — Choose Georgia, 28 px, purple, bottom right. Exercise all nine combinations of the two alignment controls.

![Object text before and after](../specs/2026-12-11-archimate-native-sync-design-assets/compare-testo.png)

**4. [Relationship name position](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#posizione)** — Drag Serving away from the midpoint without rotating it. Check the same connection, then recenter.

![Relationship name position before and after](../specs/2026-12-11-archimate-native-sync-design-assets/compare-posizione.png)

**5. [Relationship name orientation](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#orientamento)** — Select with the left button and choose Vertical in the properties panel. Verify the same value in the right-click menu and switch back without rerouting.

![Relationship name orientation before and after](../specs/2026-12-11-archimate-native-sync-design-assets/compare-orientamento.png)

## Global Constraints

- Baseline fork `0bb5446ec` through #159. Upstream `46e49c879`. Work on the native ArchiMate editor. DrawIO and its conversion arrive through the future upstream merge. No ArchiMate 4, registry reset or palette migration.
- Keep the 3.2 relationship matrix, existing 3.x registry, administrator defaults, Exchange 3.1 vocabulary, manually applied styles, all views and model IDs. Preserve the native editor's manage gate. A read of a hidden card discloses nothing.
- Preserve the existing XML limit. Reject more than 1,000 candidate cards or 3,000 model relationships as one 422 `sync_limit_exceeded`. Use batched, caller-scoped reads. No per-object GET or polling.
- Use one coherent product PR for T5 unless the owner splits delivery. S0–S7, including S2a and S5a, are execution steps within T5. Keep UI exposure behind completed backend behavior. No feature branch, push, CI run or product change is part of this document revision.
- Paths below use **BE** = `backend/app/`, **BT** = `backend/tests/`, **FE** = `frontend/src/`, **A** = `frontend/src/features/archimate/` and **D** = `frontend/src/features/diagrams/`. In commands start at the repository root unless stated otherwise.
- For each code step write the named failing assertions first. Run its listed commands before and after the edit. The initial result must demonstrate the missing behavior. The final result must pass without new skips, weaker guards or suppressions. The parent runs `ruff format .` then `ruff check .` from `backend/` before each local commit. Stage only that step's files.

### Rules to read

Use `.claude/rules/feature-map.md` and the following files from `.claude/rules/` before changing the relevant area.

| Area | Rules |
|---|---|
| Relations, ArchiMate, diagrams (4, 16, 18) | `relations.md`, `data-modeller.md`, `archimate.md`, `diagrams.md`, `public-access.md` |
| Audit, transfer, API (35, 36, 39) | `db-sessions-events-audit.md`, `mcp-server.md`, `workspace-transfer.md`, `api-contracts.md`, `card-read-scope.md`, `testing-ci.md` |
| Locales, extensions, MCP (40, 42, 43) | `custom-locales.md`, `i18n-locales.md`, `extensions-backend.md`, `extensions-sdk-bridges.md`, `extensions-ui.md`, `mcp-server.md` |
| Deploy, manual, demo (44–46) | `deploy.md`, `release-audit.md`, `docs.md`, `settings-and-seed.md`, `testing-ci.md`, `bpm.md`, `ppm.md`, `licensing-items.md` |
| UI and tests | `frontend-patterns.md`, `vapt.md`, `frontend/UI_GUIDELINES.md`, `scripts/e2e/README.md` |

## Review Focus

| Failure mode | Required assertion |
|---|---|
| Subtype still exists with zero eligible objects or only one allowed by the viewpoint | S3 blocks fallback and keeps ambiguous choices explicit, as in #149. |
| Two model relationships resolve to the same tuple | S4 creates one row and one event or rejects incompatible attributes without writes. |
| A revoked grant or a mapping edit occurs between review and confirmation | S4 rechecks under lock and returns 403, hidden 404 or stale 409 with no partial updates. |
| The response is lost, the page reloads or session storage is full | S4/S6 keep editing locked until resolution, replay the same body once, reject identity changes or prevent the first write. |
| A reversed relationship has manual bends or shares its model object with a second view | S1/S5 keep geometry and untouched views intact. Block unsupported structural changes. |

### Acceptance gates

1. **S0–S2a** establish model identity, revision and filtered reads. No new Sync operation is exposed by this stage.
2. **S3–S4** add an independently testable preview and atomic confirmation. Never ship this intermediate state without S7 transfer and contract checks.
3. **S5–S6** add rendering, formatting and the two-step review. S5a is per occurrence, S6 changes model semantics only on explicit consent.
4. **S7** checks the integrated feature on isolated fixtures before any product PR. Audit and release work remain separate.

### Provisional behaviour

- In S2a, an association present only in the database permits a full read when the complete XML is readable. Preserve the private association without returning its ID.
- In S3 and S4, block a rename affecting another view. Visual overrides are per occurrence. Changing the owner's choice requires adjusting both the proposal and its corresponding server test.

## S0 — Compare the two trees before editing

**Owner** Parent. **Input** The two pins above. **Output** A verified list of reusable helpers and regression cases.

- [ ] Fetch the current refs and compare both the pins and any newer changes. For each file in the table inspect both versions with `git show <ref>:<path>`. Record new behavior before choosing a port. Use the existing Git objects. Keep the fork's additions and original paths.
- [ ] Run `git diff 0bb5446ec 46e49c879 -- frontend/src/features/diagrams` and `git diff 46e49c879 upstream/main -- frontend/src/features/diagrams`. At these pins the following decisions apply.

| Files under D | Reuse or port | Destination and test |
|---|---|---|
| `relationSync.ts`, `relationSync.test.ts` | Call the shared structural payload helper for the preview direction and attributes. Preserve `storedRelationReversed`. | S6 `A/sync/review.ts` and `review.test.ts`. Check reverse and self-type pairs. |
| `staleCheck.ts`, `staleCheck.test.ts` | Keep `fetchInventoryState` and fork batching. Tests at the two pins match. Adapt comparisons to Exchange identities. | S5/S6 canvas statuses and withheld-card tests. |
| `DiagramSyncPanel.tsx`, `DiagramSyncPanel.test.tsx` | Reuse grouping, labels and interaction cases. Preserve fork Data Object subtype behavior. Avoid shared component churn for atomic selection. | S6 `A/sync/ArchimateSyncPanel.tsx` and adjacent test. |
| `expandChildren.ts`, `expandChildren.test.ts`, `DiagramEditor.notationLines.test.tsx` | Reuse directional cases including moved flow arrows. Keep `resolveRelation` as the native authority. | S3 planning and S5 bend reversal tests. |
| `notation.ts`, `notation.test.ts`, `drawio-shapes.ts`, `drawio-shapes.archimateLines.test.ts` | Adapt per-line semantics and pending/synced transitions. Avoid importing the DrawIO library, editor and shape definitions. | S1 Exchange round-trip and S5 renderer tests. |

- [ ] Compare the fork's `A/mapping/resolveLdvShape.ts`, `FE/features/reports/ldvArchimateSnapshot.ts`, `BE/services/archimate/ldv_creation.py` and `ldv_mapping.py`. Confirm #158's E2E and docs isolation helpers are still present. No code change or commit in S0.

## S1 — Preserve native identities through Exchange

**Owners** backend-dev, then frontend-dev. **Files** `BE/services/archimate/{validate,sync_exchange}.py` (new `sync_exchange.py`), `A/exchange/{exchangeModel,readExchange,writeExchange}.ts`, `A/ArchimatePropertiesPanel.tsx`. Test alongside those TS files and in `BT/services/test_archimate_sync_exchange.py`.

**Interface** `readSyncLink(rel: ModelRelationship): SyncLink | null` and `withSyncLink(rel: ModelRelationship, link: SyncLink | null): ModelRelationship` in `exchangeModel.ts`. Define `SyncLink` in `FE/types/index.ts` as the inventory ID/type pair with inventory intent or diagram-only intent without IDs. The server validates the same three string properties from the spec's persistent wire table. Preserve unrelated properties.

- [ ] Add `test_sync_link_round_trip` and `test_reject_misplaced_sync_property`. Cover the only valid states: no values, ID + type + inventory intent, or diagram-only intent on its own. Assert all three reserved IDs survive, malformed or duplicate values fail before persistence, and legacy #149 XML with only card IDs remains valid. Use `A/exchange/fixtures/multiview.xml` for repeated views. Reserved properties stay out of generic editing.
- [ ] Extend the existing property readers and writers. Implement `parse_sync_snapshot(xml: str) -> SyncSnapshot` in `sync_exchange.py` using the existing safe parser and size checks. Index every element and model relationship, including undrawn definitions. Index nodes, connections, first-view membership, other-view references and native subjects. Assert that an undrawn hidden subject remains in the authorization set while absent from proposals. Keep the full index usable for ordinary reads of legacy diagrams. Apply `check_sync_limits(snapshot)` only to Preview and Apply. Use a valid 3,001-relationship fixture below the XML size ceiling. A scoped GET succeeds in S2a, both Sync endpoints reject it with 422 in S3/S4. Also test 1,000 vs 1,001 distinct cards and 3,000 vs 3,001 relationships.
- [ ] Add `BT/services/test_archimate_appearance.py` and `A/exchange/viewAppearance.test.ts`. Round-trip the spec JSON fixture together with two occurrences of one relationship across views. Assert that an absent property writes no metadata, node and connection line colours survive and editing only one occurrence leaves the other unchanged. Reject unknown, malformed or duplicate keys, invalid channels, font injection, invalid offsets and wrong-view references. Add validation in `BE/services/archimate/validate.py` and the typed codec in `A/exchange/viewAppearance.ts`. Extend `exchangeModel.ts`, `readExchange.ts`, `writeExchange.ts` and `engine/viewIO.ts` to retain connection styles and model metadata. Register the reserved key at the same boundary as routing. Test legacy XML, import rejection without data loss and preservation of unknown unrelated properties. S5a binds deletion and undo to this codec. Run `./scripts/test.sh tests/services/test_archimate_appearance.py tests/services/test_archimate_validate.py tests/services/test_archimate_sync_exchange.py`.
- [ ] Run `./scripts/test.sh tests/services/test_archimate_sync_exchange.py tests/services/test_archimate_validate.py tests/services/test_archimate_ldv_exchange.py`. From frontend run `npm run test:run -- viewAppearance.test viewIO.test exchangeModel.test readExchange.test writeExchange.test ArchimatePropertiesPanel.test`. Commit the round-trip contract.

## S2 — Guard saves and retries

**Owner** backend-dev. **Files** `BE/models/{diagram,archimate_sync_submission,__init__}.py`, next sequential revision in `backend/alembic/versions/`, `BE/schemas/archimate_sync.py`, `BE/services/archimate/sync_revision.py`, `BE/api/v1/diagrams.py`, `BE/services/extensions/{bridges,sdk}.py`, `mcp-server/turbo_ea_mcp/server.py`. Move the current `DiagramUpdate` into `BE/schemas/diagrams.py` before touching the controller. Preserve the existing fields, add optional `expected_digest` and import the model from the route. Put the new Sync contracts in `BE/schemas/archimate_sync.py`.

**Interface** `content_digest(diagram: Diagram, card_ids: Collection[UUID]) -> str` and `check_revision(diagram: Diagram, current: str, expected: str | None) -> None`. Use the spec's canonical HMAC-SHA-256 from `app.core.security.derive_key(b'archimate-diagram-revision-v1')`. Keep operation and request hashes separate. `ArchimateSyncSubmission` stores the exact receipt fields, foreign keys and uniqueness in the persistence table. Reuse the LDV receipt pattern, keeping submission spaces separate.

- [ ] Start with `BT/services/test_archimate_sync_revision.py`. Assert canonical key order, sensitivity to a changed private association and invalidation on secret rotation. Verify that A → B → A restores the original content token. The revision is opaque to clients.
- [ ] Test migration upgrade on populated and empty databases in `BT/services/test_archimate_sync_migration.py`. Check the role snapshot, actor and diagram foreign keys, deletion behaviour, default false on existing diagrams, database timestamp and uniqueness per principal/diagram/submission UUID. Exercise downgrade on disposable data only.
- [ ] Add the receipt model, registration and migration. Store the effective role from `effective_role_key(user)` with both IDs. Use the existing LDV submission implementation as a reference. Keep this table and the sync flag out of exported columns from the start. In `BE/services/workspace_io/{entities,exporter,applier}.py` ignore incoming authority fields, preserve local ones on existing rows and test this boundary in `BT/services/test_workspace_io_local_state.py`. Complete ID remapping in S7.
- [ ] In `BT/api/test_diagrams_archimate_kind.py` exercise existing rows with the default false and protected rows with missing, stale and matching tokens. Assert `409 diagram_revision_required`, `409 diagram_changed` and successful save respectively. Verify sorted association IDs, preserved private associations outside the XML, rejection of extra visible IDs, and serialization against deletion. Follow every workspace checklist item.
- [ ] Expose the digest on full-access native responses, including create/get/update as used by MCP. Use the shared row lock on every native save of data, display, name or description. Keep the unprotected legacy and DrawIO behavior. Add optional `expected_digest` to MCP native updates, `DiagramRef.content_digest` and the extension rename keyword. Preserve existing extension grants plus native checks. Do not add a generic XML writer or retry stale writes with a newer token.
- [ ] Run `./scripts/test.sh tests/services/test_archimate_sync_revision.py tests/services/test_archimate_sync_migration.py tests/services/test_workspace_io_local_state.py tests/api/test_diagrams_archimate_kind.py tests/api/test_archimate_diagram_permissions.py tests/services/test_extension_sdk_bridges.py`. From mcp-server run `python -m pytest tests/test_archimate_tools.py -q`. Assert each adapter propagates a stale error to its caller. Commit protected native saves.

## S2a — Restrict native reads before sending data

**Owners** backend-dev, then frontend-dev. **Files** `BE/services/archimate/filtered_view.py`, `BE/schemas/archimate_view.py`, `BE/api/v1/diagrams.py`, `BT/api/test_archimate_filtered_view.py`, `BT/services/test_archimate_filtered_view.py`, `FE/api/diagrams.ts`, `FE/types/index.ts`, `A/ArchimateModeler.tsx`, `A/FilteredArchimateView.tsx` and `FE/features/diagrams/DiagramsPage.tsx` with adjacent tests. Match the [filtered state](../specs/2026-12-11-archimate-native-sync-design-assets/filtered.png).

- [ ] In `test_scope_loss_native_detail` revoke one grant in a two-view model. Exercise list and detail GETs with a hidden element outside all views, a stored thumbnail containing old labels, restricted content in the inactive view, a removed parent, a visible edge and a hidden incident edge. Assert a filtered 200, no raw XML, digest, hidden IDs, strings, counts, properties or hidden geometry anywhere in serialized JSON. Cover full, empty, filtered and diagram-denied reads. Test a forged write using a formerly valid digest, and restoration of permission. Include the 3,001-relationship GET fixture from S1. Run `./scripts/test.sh tests/api/test_archimate_filtered_view.py tests/services/test_archimate_filtered_view.py tests/api/test_diagrams_archimate_kind.py`.
- [ ] Implement `native_access` on list and detail, with full/filtered branches on detail. Batch-classify all native list rows. Withhold stored titles, thumbnail, associations and counts on restricted rows. Define matching Pydantic and TypeScript `FilteredArchimateView` payloads for the spec's node and connection allowlists, including checked style, label offsets, bend points and markers derived from verified semantics. Reject raw SVG or XML. Authorize the diagram first, batch-check all references using module scope, and build the projection from an allowlist with transient IDs. Centralize access checks at native reads, writes and before receipt replay. Deny unsupported full-document consumers on restriction. Test GET then PATCH with a private database-only association. Under the provisional rule, retain full mode for readable XML, withhold the private ID and preserve its association and digest contribution. Confirm native publication stays blocked. Keep shared download helpers unchanged and gate XML/SVG exports in the native caller. A missing or unreadable card never reaches normal Sync. A removed relation with readable endpoints is a separate case. Reuse this check in S3/S4.
- [ ] Revisit `BE/services/extensions/{bridges,sdk}.py` and `mcp-server/turbo_ea_mcp/server.py` from S2. Revoke a card reference in the second view and verify no full artifact escapes on a tool read. A previously valid digest cannot authorize an update or rename. Keep metadata-only adapters limited to their supported fields and actions. Rerun `./scripts/test.sh tests/services/test_extension_sdk_bridges.py` and, from mcp-server, `python -m pytest tests/test_archimate_tools.py -q`.
- [ ] In `DiagramsPage.test.tsx` open a filtered row from each layer as a Viewer with view only. Show the read-only projection in a dialog without navigating to the admin editor. Recheck the actual viewpoint on GET. Dismiss and refresh a stale list on denial or restoration. Keep Resources, full-mode routes and DrawIO intact. Check a permitted vertical label with an offset and an empty projection in `FilteredArchimateView.test.tsx`.
- [ ] With the modeler mounted, simulate a same-user permission change from `useAuth`, a native access denial and a browser `visibilitychange` back to visible. Recheck detail once per transition. Assert the canvas is masked during revalidation and that an older full response arriving after a filtered result cannot restore it. Keep the dirty model's `baseDigest` separate from the newly observed server token. On full revalidation with a changed token and dirty model, preserve local edits, suspend the queue, issue zero PATCHes and require explicit reload or reconciliation. A clean model may be reloaded with its matching token. Verify a masked Retry on network error.
- [ ] Branch on `native_access` before mounting an editor, issuing a recovery attempt or autosaving. Clear any prior full document and pending submission on restriction. Provide only a read-only rendering surface with pan and zoom. Cover permission loss and restoration, an empty projection and zero calls to write or export. Run `npm run test:run -- api/diagrams.test FilteredArchimateView.test DiagramsPage.test ArchimateModeler.test ResourcesTab.test` from frontend. Commit the read boundary and projection.

## S3 — Build the read-only review

**Owner** backend-dev. **Files** `BE/schemas/archimate_sync.py`, `BE/services/archimate/sync_preview.py`, `BE/services/relation_cardinality.py`, `BE/api/v1/relations.py`, `BE/api/v1/archimate.py`, `BT/services/test_archimate_sync_preview.py`, `BT/api/test_archimate_sync.py`.

**Interface** `preview_archimate_diagram_sync` accepts `ArchimateSyncPreviewRequest` and returns `ArchimateSyncPreviewResponse` at the spec's POST preview route. `build_review(snapshot: SyncSnapshot, facts: SyncFacts, choices: Sequence[SyncChoice]) -> SyncPlan` is pure. Define `SyncFacts` and `SyncPlan` in the preview service and the public models in schemas. Return a deterministic operation ID per subject/action and a fingerprint for exactly the selected choices.

- [ ] Pin the S1 review limits and 422 `sync_limit_exceeded` in both endpoints as each becomes available. Add `test_preview_no_writes`. `choices=[]` produces unchecked operations, readable labels, no event and no receipt. Test duplicate actions, unrelated IDs, mismatched XML, missing module/grants, hidden or archived endpoints and per-card restrictions. Current native managers lacking relation creation rights still see diagram-only operations.
- [ ] Load authorized facts in batches with one module-mode CardReadScope and the current viewpoint gate. Match exact subtype before All, resolve before viewpoint filtering, keep ambiguous results explicit. Exercise the three Hardware cases from the spec. Verify `eligible_element_types`, `requires_choice` and the selected `element_type` after an excluded default, even with one option. Assert Preview returns only permitted attribute definitions and values. Reuse native relation semantics including reverse Serving, fixed/CRUD Access, directed Association and slot cardinality. A future/expired tuple prevents duplicate creation. Withhold sensitive values from the response and fingerprint inputs that the user cannot inspect.
- [ ] Extract the effective-slot rule used by `_require_cardinality_room` into the shared cardinality service. Use `validate_capacity(existing, proposed)` over oriented, deduplicated tuples and effective slot counts. Preview and locked Apply reuse this pure function. Retain the existing bulk behaviour and normal POST contract. In `test_archimate_sync_preview.py` group normalized tuples before validating the complete selection. Test two distinct targets competing for one source slot, two sources competing for one 1:1 target, one duplicate tuple, unaffected n:m and a legitimate link consuming no slot. Check the final Organization graph, attribute schema and protected costs.
- [ ] In `test_preview_shared_relationship` allow a metadata-only link but block changes to direction, kind, Access or Association on a relationship used by another view, including adoption during `link_existing`.
- [ ] Return the selected and blocked rows with localized reason codes. Check dependent incident edges against the selected shapes and deny shared cross-view remaps. Under the provisional rule, exercise a blocked `refresh_name` on an element shared by two views in Preview. Dates and lifecycle use the same reference day per evaluation. Run `./scripts/test.sh tests/services/test_archimate_sync_preview.py tests/api/test_archimate_sync.py tests/services/test_archimate_ldv_mapping.py tests/api/test_relations_bulk.py tests/api/test_organization_relation_writes.py`. Commit the preview.

## S4 — Commit the selected changes together

**Owner** backend-dev. **Files** `BE/services/archimate/{sync_apply,sync_exchange,sync_revision}.py`, `BE/services/card_write_service.py`, `BE/api/v1/archimate.py`, `BE/schemas/archimate_sync.py`, `BT/api/test_archimate_sync.py`, `BT/api/test_archimate_sync_retry.py`, `BT/services/test_card_write_service.py`.

**Interface** `apply_archimate_diagram_sync` accepts `ArchimateSyncApplyRequest` and returns `ArchimateSyncApplyResponse` at the spec's POST apply route. `apply_sync(session_factory, request: Request, diagram_id: UUID, body: ArchimateSyncApplyRequest) -> ArchimateSyncApplyResponse` owns the two short sessions. Supply the project's async session factory as an injectable callable for tests. The controller does not hold a database session across this call. Extend `upsert_relation` with an optional keyword `planned_id: UUID | None = None` for preallocated creates. Preserve all existing call sites and tuple return values.

- [ ] Use `BE/api/deps.py::get_current_user(request, db)` as in LDV creation. In the first session authenticate, check module and diagram access, resolve a possible receipt, materialize immutable facts and exit the session. Principal and effective user IDs both equal the authenticated user ID for today's role impersonation. Bind `WriteActor.from_user(user).effective_role` separately. No client-supplied actor fields. In Preview use the same short read boundary without a write phase.
- [ ] Instrument the session factory in a test. Assert zero connections held during off-thread XML work. Open a separate write session with its own transaction, repeat authentication and reload effective role, grants, the entire protected reference set and any receipt-result IDs after locks. Use the existing authentication logic, abort on a changed identity, and release the connection on every outcome.
- [ ] In `BT/api/test_archimate_sync.py`, check the over-limit Apply response from S1 and disable the module between Preview and Apply. Separately disable it after a successful Apply and retry the same submission. Assert 403 on each blocked request, no receipt details or XML, and no new writes, events or notifications. Reject a forged selection for an unavailable shared-element rename before any writes.
- [ ] Add `test_confirm_subset`, `test_two_lines_one_tuple`, `test_apply_rollback` and `test_replay_after_timeout`. Assert one inverse relation, one creation event, one receipt and unchanged Hardware with the mockup selection. Two compatible lines share one ID. Reject conflicting attribute sets. Reuse an existing matching row byte-for-byte, with zero inventory events. Inject one failure during final XML preparation before writing and assert unchanged inventory. Separately fail diagram persistence after the relation insert. Assert rollback of inventory, diagram XML and associations, batch, flag, audit and receipt with no post-commit notifications.
- [ ] In `test_archimate_sync_retry.py`, use the same account with two effective roles. Check denial precedence, changed role with remaining grants (409), cross-user isolation, no disclosure after scope loss, superseded result, identical content restored, and role-bound replay after a lost response.
- [ ] In `BT/api/test_archimate_sync_concurrency.py`, coordinate two database connections using barriers. Hold the endpoint locks in an ordinary writer and commit either the same tuple or the last slot without updating the endpoint cards. Assert the waiting Sync sees it and returns 409. Repeat with two Sync requests on one submission and verify a single event and an identical result.
- [ ] With the same barriers, change the scope or role, disable the module, add a missing subtype scope, replace a preferred shape and remove a viewpoint candidate. Check both direct Apply and retry outcomes. Verify no partial changes on a rejected selection.
- [ ] Resolve a receipt with current access before planning. For `test_commit_between_lookup_and_digest`, time the first commit between the second receipt lookup attempt's initial miss and digest check. Recheck the receipt under the diagram lock before any stale digest/tuple 409. `test_noop_receipt` checks one receipt but no diagram write, event or batch. In `test_adopt_on_link` show Access before/after, link once, create zero and retain inventory attributes. For a new attempt validate frozen XML and create the reviewed output off the event loop outside the write transaction. Reserve UUIDs in memory only for new tuples.
- [ ] Start a short READ COMMITTED transaction with fresh ORM state. Lock in the spec's order. Requery tuples, complete batch occupancy and Organization constraints after endpoint waits. After the diagram lock recheck the receipt and token. With a final batched SQLAlchemy read compare all decision inputs including negative grants, unset scopes, defaults and viewpoint membership. Return the specified denial or conflict before any mutation. Verify authority, ACTIVE status, receipt, digest, permitted attributes, effective lifecycle, mapping and fingerprint. Use sorted BO advisory locks where applicable and ordinary endpoint locks for every tuple. For each confirmed new row call `upsert_relation` with `create_only=True` and its planned UUID. The service builds a private lock context from normalized tuples and acquired BO, endpoint and relation keys. Verify reorientation yields the same tuple and repeated locks are a subset of that context before entering the shared write path. Retain Organization checks. In tests record lock keys, reject any new key after the diagram lock, and roll back all writes on a reused result or unexpected UUID. If the tuple appeared between phases, return 409 and require a new link preview.
- [ ] Persist canonical XML, derived links, audit, receipt and one batch for genuinely new relations. Set the sync flag on the first state change. Use existing mutation-batch and event helpers. Validate exact IDs and deliver events only after commit. Cover a reversed Serving pair, concurrent double-submit, two different diagrams, revoked grants, different body with the same UUID, superseded receipt, no-op, deleted diagram and retryable 503.
- [ ] Run `./scripts/test.sh tests/api/test_archimate_sync.py tests/api/test_archimate_sync_retry.py tests/api/test_archimate_sync_concurrency.py tests/services/test_card_write_service.py tests/services/test_relation_orientation.py tests/services/test_mutation_batch_service.py`. Use distinct DB sessions for concurrency and short transaction tests. Commit the atomic apply.

## S5 — Render status and preserve drawing semantics

**Owner** frontend-dev. **Files under A** `sync/status.ts`, `engine/{ArchimateRenderer,ArchimateEngine,EditorBridge,ModelSync,viewIO,reconcile,modules,ApplySyncHandler}.ts`, `useArchimateBridge.ts` and adjacent tests. Reuse `engine/nativeAppearance.ts` and `mapping/resolveMapping.ts`. Check the [canvas and review mockup](../specs/2026-12-11-archimate-native-sync-design-assets/review.png).

**Interface** `syncStatus(model: ArchimateModel, inventory: InventoryState | null, review?: ArchimateSyncPreviewResponse): ReadonlyMap<string, SyncStatus>` keys by native subject ID. Use `FE/types/index.ts` for the status and API types. `ArchimateEngine.applySync(model: ArchimateModel): void` dispatches one reversible command. Engine methods receive model data and never import the API.

- [ ] In `sync/status.test.ts` distinguish unknown, unavailable, current, pending, unlinked and diagram-only. Verify opacity **0.5** for pending body or stroke and arrowheads, **1** for text and current/diagram-only objects. Expose status in accessible text. Separate manual fills, stale hints and transient opacity. A failed refresh never becomes a deleted-card verdict.
- [ ] In `engine/ApplySyncHandler.test.ts` accept a remap that reverses a bent line. Assert ordered bends reverse while physical routing, nesting, shapes and notes remain in place. Preserve each view's node identity. Make an earlier unrelated edit before confirmation. Apply one compound command without `load()`. Undo restores the prior drawing, another undo reaches the earlier edit, and redo restores both changes. Inventory receives zero undo/redo calls. A replay or no-op adds no command. Autosave retains the latest server digest outside undo history. Reject structural changes shared with another view. Run existing Exchange round-trip tests after editing and reopening.
- [ ] From frontend run `npm run test:run -- features/archimate/sync/status.test ApplySyncHandler.test ArchimateRenderer.test ModelSync.test viewIO.test reconcile.test noApiImports.test useArchimateBridge.test resolveMapping.test`. Commit the native rendering and model changes.

## S5a — Edit and persist native appearance

**Owners** backend-dev for validation then frontend-dev. **Inputs** S1 and S5. Follow [border](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#bordo), [line](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#linea), [text](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#testo), [dragging](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#posizione) and [orientation](../specs/2026-12-11-archimate-native-sync-design-assets/compare.html#orientamento). Match the [object and relation prototype](../specs/2026-12-11-archimate-native-sync-design-assets/format.html). Read the current routing metadata pattern in `A/engine/ArchimateEngine.ts`, the shared `FE/components/ConnectorRoutingMenu.tsx` including the other caller `FE/features/boRelationship/BoRelationshipDiagram.tsx`, and the default renderer and style tests. Leave the DrawIO adapter alone.

- [ ] Use S1's validated codec. Delete an occurrence, verify no orphan overrides are serialized, then undo and verify identical appearance. Pin a custom-object round trip in `viewIO.test.ts`, `readExchange.test.ts` and `writeExchange.test.ts`. A custom shape saves as the existing Label with the same occurrence ID. Preserve its manual RGB fill, outline and name style in the reserved node entry. Restore on the resulting note. Verify unrelated notes are unchanged, reject Label-only keys on standard nodes and never infer type or inventory identity.
- [ ] Extend `A/engine/{ArchimateEngine,ArchimateModeling,UpdateStyleHandler,ArchimateRenderer}.ts`, `A/ArchimatePropertiesPanel.tsx` and `A/ArchimateModeler.tsx`. Use a typed patch per occurrence. Omitted fields survive, null clears an override. Keep the existing Fill control. Implement outline, local font list, integer size, text colour and all nine alignment combinations with the spec defaults. Measure wrapped text inside the usable bounds. In adjacent tests verify custom, linked and nested shapes, mixed selection, clearing one field, no-op undo depth and per-colour marker isolation on two connections of the same kind.
- [ ] Add `A/engine/relationshipLabel.ts` and its test. Bind through `engine/modules.ts`. Convert pointer deltas using canvas zoom. At zoom 2 a drag by (40, −12) CSS pixels stores (20, −6). Escape restores the original offset. Keep `ArchimateLabelEditing.ts` double-click editing, ordinary selection and bend handles working. Verify a reroute updates the midpoint but retains the offset and orientation. Reverse a bent line, move an endpoint and assert no label drift after save and reload. Test an arrow-key nudge and recenter without rotation. Assert a single undo step for a drag. SVG uses the same transform and colours.
- [ ] Add an optional name group to `FE/components/ConnectorRoutingMenu.tsx`, with callbacks bound to the context target ID. Reuse the native routing callbacks. In `A/ArchimatePropertiesPanel.tsx` offer the same orientation options after left-click selection. In `ArchimatePropertiesPanel.test.tsx` and `ArchimateModeler.test.tsx` verify both directions of panel/menu agreement, selection without rotation and disabled actions for an unnamed edge. Test right-click on the line, name and handle with another edge selected, keyboard access, unnamed edge, both routing choices, independent orientation choices, and no new actions for the BO caller. Disable edits in filtered mode and during Sync. Add English keys in `FE/i18n/locales/en/archimate.json`.
- [ ] From frontend run `npm run test:run -- viewAppearance.test relationshipLabel.test readExchange.test writeExchange.test ArchimateRenderer.test ArchimateEngine.test ArchimateLabelEditing.test ArchimatePropertiesPanel.test ArchimateModeler.test ConnectorRoutingMenu.test BoRelationshipDiagram.test viewIO.test`. Add adjacent tests for the changed command handler and shared menu and run them by name. Run `npm run test:run -- UpdateStyleHandler.test ConnectorRoutingMenu.test` from frontend. Commit the formatting changes with their tests.

## S6 — Connect Sync to the native editor

**Owner** frontend-dev. **Files** `FE/api/diagrams.ts`, `FE/types/index.ts`, `A/ArchimateModeler.tsx`, `A/sync/{review,useArchimateSync,useNativeSaveQueue}.ts`, `A/sync/ArchimateSyncPanel.tsx`, their adjacent tests and `FE/i18n/locales/en/archimate.json`. Follow the [interactive prototype](../specs/2026-12-11-archimate-native-sync-design-assets/mockup.html), [review](../specs/2026-12-11-archimate-native-sync-design-assets/review.png) and [confirmation](../specs/2026-12-11-archimate-native-sync-design-assets/confirm.png).

**Interface** `previewArchimateSync(id: string, body: ArchimateSyncPreviewRequest, signal: AbortSignal): Promise<ArchimateSyncPreviewResponse>` and `applyArchimateSync(id: string, body: ArchimateSyncApplyRequest): Promise<ArchimateSyncApplyResponse>` mirror S3/S4. Use the existing API client, request hooks and engine bridge. Keep receipt state outside command history.

- [ ] Replace the button's refresh-only callback, keep metadata refresh on load and update selected-card details on review. Route metadata, display and content saves through a single queue. Capture digest, identity, generation and XML before rendering a thumbnail. In `useNativeSaveQueue.test.ts` stall SVG generation, change the name or switch diagrams, finish the previous render and assert zero stale PATCHes. Drain both name and description saves plus dirty XML before Preview. Save failure preserves edits and prevents Preview.
- [ ] Freeze edits and undo on review. Cancel releases the freeze only before submission. A timeout, panel close or reload with an unresolved Apply keeps the client locked until access is checked and the result is resolved. On stale revision fetch the current authorized document before re-enabling editing. Bind results to the current identity and diagram. Never let an older preview win. In `useArchimateSync.test.ts` delay the first CRUD preview until the second completes. Verify only the latest Access mode, fingerprint and selected IDs can enable confirmation. Reproduce the stale full GET from S2a with an in-flight save and assert no stale PATCH.
- [ ] Exercise the three groups with no initial checkmarks. Show both orientations, blocked reasons, permitted choices and attributes, existing or new status and the undo warning. Confirm a subset as in the mockup. On Back retain choices. On Cancel make no Apply request. Test that only the attributes authorized by Preview reach `relationCreatePayload`. Use the shared helper only to display a selected candidate's endpoint order, with the reviewed server operation authoritative. Send only the spec fields. Keep native default, direction and Access semantics until selected.
- [ ] Test double click, failed preview, blocking dependencies, 409, 403/404 and uncertain completion. Persist one principal, effective user, effective role and diagram-bound submission before sending. Test switching the impersonated role with unchanged user ID while a request is pending. Clear the previous submission and prevent a late full response or automatic retry under another role. On storage failure issue zero writes. Recover an unchanged retry before autosave. Reconcile canonical XML and digest before unfreezing. Clear pending data on definitive outcomes or identity changes. Retry a 503 with the identical body. Never silently resubmit after review changes.
- [ ] Add **Include in Sync** to `A/ArchimatePropertiesPanel.tsx` for eligible diagram-only lines. Use S1's property helpers and the command stack. Test detach, save, reopen, opt in, undo/redo and reopen again. Check three absent link values, pending status and zero inventory requests until explicit confirmation.
- [ ] From frontend run `npm run test:run -- ArchimatePropertiesPanel.test api/diagrams.test features/archimate/sync ArchimateModeler.test LdvArchimateCreateDialog.test ldvArchimateSnapshot.test relationSync.test staleCheck.test DiagramSyncPanel.test`. Confirm the existing DrawIO suites run unchanged. Commit the native panel.

## S7 — Transfer, acceptance and release gates

**Owners** backend-dev for transfer, frontend-dev for UI follow-up, translator, docs-keeper and e2e-tester. The parent owns release files and validation. **Inputs** S1–S6 plus the [same visual reference](../specs/2026-12-11-archimate-native-sync-design-assets/mockup.html). **Result** One tested feature that survives a genuine second workspace and a browser reload.

- [ ] Extend `BE/services/workspace_io/{remap,entities,sections,exporter,applier}.py` at the existing diagram XML boundary. Test source IDs regenerated on a second instance, missing or incompatible viewpoint, missing or incompatible Enterprise Object configuration, omitted relations and private rows. Verify each configuration error in dry-run identifies the permitted label/key and blocks apply before any writes. Preserve destination mappings, defaults, private scopes and undisclosed links. Exclude receipts and sync authority from bundles. Resolve imported native properties with the destination ID map. Remove unmatched foreign card/relationship IDs and dependent link fields. Verify unlinked occurrences and styles survive and open normally unless another card remains restricted. Dry-run against an existing protected target, change its contents and confirm import refuses the stale state. Verify unchanged dry-run, successful existing-row import under lock with local authority preserved, fresh row with flag false and no source receipts. Run `./scripts/test.sh tests/services/test_workspace_io_local_state.py tests/services/test_workspace_io_id_bearing_columns.py tests/services/test_workspace_io_id_remap.py tests/services/test_workspace_io_remap.py tests/services/test_workspace_io_unit.py`. Commit transfer support. Do not expose S4 in a release before this passes.
- [ ] Regenerate `docs/api/openapi.json` with `python scripts/dump_openapi.py` from the root and inspect the two routes, response codes, optional native digest and unchanged DrawIO contracts. Update `docs/guide/archimate.md`, screenshot definitions in `scripts/screenshots/pages.ts` and English strings. Register `116_archimate_sync_review`, `117_archimate_sync_confirm`, `118_archimate_object_style`, `119_archimate_relationship_name` and `120_archimate_filtered_view` with isolated demo fixtures and reference all five English files from the guide. Run `/translate` for the manual, UI and screenshot names before parity tests. Use `./scripts/docs/docker-docs.sh capture --only 116_,117_,118_,119_,120_`, then run `./scripts/docs/docker-docs.sh all` to verify strict build and reference parity. Preserve all #158 captures. Use the next minor version on main and one changelog entry in the eventual product PR.
- [ ] Run scoped tests in sequence after translation. Include `./scripts/test.sh tests/services/test_card_read_scope_guard.py tests/services/test_permission_keys_guard.py tests/services/test_audit_log_guard.py tests/services/test_db_session_holding.py tests/api/test_archimate_contract.py tests/api/test_archimate_ldv_creation.py`, backend `python -m mypy app/` with CI dependencies and frontend `npm run test:run -- src/i18n`, `npm run lint`, `npm run lint:biome`, `npm run build`. Confirm no new warnings on changed code.
- [ ] Create `frontend/e2e/archimate-sync.spec.ts`. Follow the Viewer and disposable-target gates of #158. Use a #149 native snapshot, link a matched row, draw an inverse relation, select a subset, confirm once, reload and verify geometry and inventory. Test a default change, failed confirmation and denial. Follow the five comparisons in order. Change an outline without changing its fill, recolour a connector including its arrow, align and format the object text, drag the horizontal name at zoom, then set Vertical in the panel. Verify Vertical is checked in the right-click menu. Reroute, sync and reopen. Verify the same relationship ID, label offset, orientation and colours. Remove access to one card and verify the filtered response and disabled editing. Sign in as a view-only user, open a filtered row from a layer list and assert no raw thumbnail, admin navigation or save call. Clean up only the isolated fixtures. Run `./scripts/e2e/docker-e2e.sh all e2e/archimate-sync.spec.ts e2e/archimate-editor.spec.ts e2e/archimate-metamodel-shapes.spec.ts` on a fresh isolated database. Check teardown.
- [ ] After green tests run the named simplifier, retest changed files, then independent code and static security reviews with fixes and targeted reruns. Check feature-map and protected rules for the new native relation path. Obtain owner approval per file before any rule edit. The new routes and storage trigger the project's `vapt` permission check. Record the owner's restriction as a blocker while it stands. If lifted, assign that role the isolated permission checks and record their outcome before the product PR. Ask about learnings. No local mutation runs. Report applicable CI scores and survivors in chat when available.
- [ ] On the owner's explicit PR request include all five overall screens, five before/after comparisons and links to the prototypes at the pushed revision.

## Feature map coverage

Each directed row follows the spec. S0 verifies the unchanged surface against the pinned fork and upstream. S7 checks the affected integration or the stated absence of change.

| Feature | Related feature | What changes, or why nothing | Task |
|---|---|---|---|
| Cards & inventory | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Cards & inventory | Relations | Reuse the inventory relation write and orientation path, preserving bulk and hierarchy callers. | S3, S4 |
| Cards & inventory | Audit & history | Existing card events remain unchanged; Sync uses the same relation-created history and batch conventions. | S4, S7 |
| Card page | Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Created relations appear through the existing relation/card events and card tabs. | S3, S4 |
| Card page | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Metamodel admin | ArchiMate | Read the shared All/subtype preference and selected viewpoint on preview and apply. Preserve alternative associations. | S3, S6 |
| Metamodel admin | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Relations | Calculations | New relations rerun dependent calculations through the existing shared service. | S3, S4 |
| Relations | Data quality & flags | New relations rescore their endpoints through the shared service. | S3, S4 |
| Relations | Costs | Preserve existing relation values and redact cost attributes to the caller. | S3, S4 |
| Relations | Data Modeller | Honor business-object relation attribute rules and Master/cardinality guards. | S3, S4 |
| Relations | Cards & inventory | Reuse sorted endpoint locks, Sync ACTIVE checks and the shared relation writer. Keep the daily relation-lifecycle sweep on its existing card write path. | S3, S4 |
| Costs | Workspace transfer | Workspace cost sections and import limits retain their behavior. | S7 |
| Costs | Relations | Provider relation identities and cost semantics remain intact when linking existing rows. | S3, S4 |
| Licensing | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| PPM / Initiatives | Relations | Existing relation writers keep their shared service behavior. | S3, S4 |
| BPM | Relations | Existing BPM relation creation retains its entry point and data contracts. | S3, S4 |
| ArchiMate | Diagrams | Persist reviewed XML, per-view formatting and inventory links. Provide a filtered read-only projection on scope loss. | S1, S2a, S4, S5, S5a, S6 |
| ArchiMate | Metamodel admin | A diagram-local choice preserves the shared mapping and the All-based palette. | S3, S6 |
| Data Modeller | Relations | Reuse business-object guards when a compatible relation is selected. | S3, S4 |
| Data Modeller | ArchiMate | Data Modeller reuses dialog and download helpers only. It never reads a native diagram through them. Only the full ArchiMate editor may pass XML or SVG to `downloadText`. | S2a, S5a |
| Diagrams | ArchiMate | Validate complete Exchange content and preserve other views. | S1, S2a, S4, S5, S5a, S6 |
| Diagrams | Web portals | Public diagrams remain DrawIO-only. Native publishing stays rejected. No portal receives current native XML or the private projection. | S0, S7 |
| Reports | Diagrams | Dependency-created diagrams participate in native Sync with stable diagram IDs. | S0, S7 |
| Reports | ArchiMate | Reuse existing subtype defaults and native semantics from dependency creation. | S3, S6 |
| ADR & SoAW | Diagrams | Diagram references retain their IDs across synchronization. | S0, S7 |
| TurboLens & Compliance | Relations | Existing commit-created relation types and shared writers retain their behavior. | S3, S4 |
| EOL | Audit & history | No EOL writes or EOL event contracts change. | S4, S7 |
| Calculations | Relations | Future or expired existing rows stay unchanged and never create duplicates. | S3, S4 |
| Calculations | Audit & history | Existing calculation batches keep their semantics; Sync has its own confirmation batch. | S4, S7 |
| Notifications | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Live updates | MCP server | Existing MCP-session revalidation stays compatible with digest-bearing tool responses. | S2, S2a, S7 |
| Live updates | Deploy | Retain the current single-backend deployment and existing event delivery model. | S2, S7 |
| Documents & resources | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Users & auth | Custom locales | New Sync strings use existing locale selection and fallback. | S7 |
| Settings | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Custom locales | Metamodel admin | Resolve mapping labels through existing translated entity labels. | S7 |
| Custom locales | AI features | New UI keys use the normal translation pipeline without changing AI translation services. | S7 |
| AI & ServiceNow | Extensions | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Extensions | Cards & inventory | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Extensions | Workspace transfer | Content-pack dry-run observes the same pre-provisioned-viewpoint and reference-remapping rules. | S7 |
| Extensions | ADR & SoAW | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Extensions | Risk Register | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Extensions | Surveys & Todos | This integration keeps its existing public contract; changes are confined to native Sync and its explicit adapters. | S0, S7 |
| Extensions | Diagrams | Pass expected_digest on native rename and preserve DrawIO and unsynced contracts. | S2, S2a, S7 |
| Extensions | MCP server | Core native tool token changes do not change extension-contributed tool schemas. | S2, S2a, S7 |
| MCP server | ArchiMate (platform coverage) | Return the revision on authorized native reads and creates. Propagate expected_digest on update and refuse unrepresentable restricted content. | S2, S2a, S7 |
| MCP server | Diagrams (platform coverage) | Cover list_diagrams and get_diagram, withheld previews and unchanged DrawIO tool behaviour. | S2, S2a, S7 |
| Demo data | TurboLens & Compliance | No TurboLens demo seeder changes; Sync uses separate isolated fixtures. | S7 |
| Demo data | ADR & SoAW | No collaboration demo seeder changes; existing document links retain diagram IDs. | S7 |
| Demo data | BPM | No BPM demo seeder changes; native Sync browser tests use their own fixtures. | S7 |
| ArchiMate | Relations (new) | Create or link a reviewed native relationship through the canonical inventory service. | S3, S4 |
| Users & auth | ArchiMate (platform coverage) | Bind authenticated and effective identities; recheck scoped access under locks. | S2a, S4 |
| Settings / module flags | ArchiMate (platform coverage) | Both Sync endpoints enforce the enabled module. | S3, S4, S6 |
| Workspace transfer | ArchiMate (platform coverage) | Remap reserved IDs, keep receipts local and require pre-provisioned viewpoint/configuration. | S7 |
| Workspace transfer | Diagrams (platform coverage) | Import native artifacts without Sync authority and invalidate unmapped linkage. | S7 |
| REST / OpenAPI | ArchiMate (platform coverage) | Add the two typed Sync contracts, operation IDs and native full/filtered detail responses. | S2a, S3, S4, S7 |
| REST / OpenAPI | Diagrams (platform coverage) | Document content_digest and expected_digest compatibility. | S7 |
| Audit & history | Relations (platform coverage) | Record only actual relation creations as reversible actions in one confirmation batch. | S4, S7 |
| Audit & history | Diagrams (platform coverage) | Record artifact changes without XML in event payloads. | S4, S7 |
| Custom locales / i18n | ArchiMate (platform coverage) | Translate statuses, choices, formatting controls, restricted mode, errors and accessible labels. | S7 |
| Deploy | ArchiMate (platform coverage) | Add receipt and sync-enabled migrations with populated-data checks. | S2, S7 |
| Manual | ArchiMate (platform coverage) | Document preview, confirmation, retry, undo, formatting, restricted access and inventory effects. | S7 |
| Manual | Diagrams (platform coverage) | Document stale saves and existing artifact-link behavior. | S7 |
| Demo / e2e fixtures | ArchiMate (platform coverage) | Use isolated data for native Sync, styling and restricted view journeys. | S7 |
| Demo / e2e fixtures | Relations (platform coverage) | Cover new, existing, archived and unauthorized endpoint cases. | S7 |

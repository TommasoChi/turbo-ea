# AREA upstream sync decisions and ArchiMate design

**Second review.** The owner confirmed the scope of all twelve topics, including sections 10 through 12 on 17 December 2026. The [card approval rules](#card-approvals-and-built-in-defaults) include the confirmed Business Context subtype, PPM Manager role and initial bulk statuses. The owner chose [separate stakeholder role saves](#separate-stakeholder-role-saves) when role and metamodel changes coexist. The specification and the implementation plan require separate approval. This review integrates no product code.

## Scope and baseline

Integrate upstream into AREA while preserving the fork's capabilities, data, permissions and existing clients. Reuse upstream names, components and tests where compatible. Compare behaviour even where Git merges cleanly. If the two disagree, identify the affected user action and decide it before implementation. Keep the approved approach for each profile instead of copying a second inventory or replacing the native editor.

| Reference | Revision | Scope |
| --- | --- | --- |
| AREA | [a14600ebe](https://github.com/TommasoChi/turbo-ea/tree/a14600ebe) · 2.246.0 | Includes PRs #172–175 since the initial review at `c4c58a39a`. Keep the new MCP responsibilities from #175. |
| Common ancestor | `aa91cb150` | Compare each side with this commit. Version numbers alone do not measure divergence. |
| Upstream | [44ad51e20](https://github.com/vincentmakes/turbo-ea/tree/44ad51e20) · 2.244.2 | 28 commits affecting 878 files since the common ancestor. Recheck the delta if either revision changes. |

The merge simulation repeated at `a14600ebe` against `44ad51e20` confirmed **203 paths with textual conflicts** across 87 documentation files, 75 frontend files, 26 backend files, 9 agent rules, 2 MCP files, the screenshot script and 3 root files. Even a clean merge needs a check of the resulting behaviour. For example, new Alembic files can reuse an existing revision ID without a textual conflict.

## Decisions at a glance

| Subject | Decision for this sync | Detail |
| --- | --- | --- |
| Data and APIs | One versioned store, existing UUIDs and independent contracts for AREA 3.2 and Draw.io 4.0, including MCP. | [Storage](#architecture-decision-approved-on-2026-12-15) and [API boundaries](#13-separate-api-contracts-option-a-owner-decision) |
| Metamodel | One selector, separate controls and drafts. Save all edited settings together. Preserve multiple 3.2 Enterprise Objects, local preferences and the 4.0 subtype override. | [Forms and defaults](#1-configure-the-metamodel-once-per-profile) |
| Relations | One mapping per inventory relation type per version. Access can use record-level CRUD. Fix the 3.2 arrows without changing endpoints. Defer subtype and record-specific mapping rules. | [Direction](#2-configure-a-relationship-and-read-its-direction) and [3.2 arrows](#access-markers-in-archimate-32) |
| Dependencies | One graph for report and card. Standard, native 3.2 or upstream 4.0 rendering. Keep the user's choice and one detailed ArchiMate line per record. | [Display and creation](#3-view-dependencies-and-create-a-drawing) |
| Editors | Studio creates native 3.2 only. Draw.io supports Standard and 4.0 notation. Preserve native Sync and restore up to 20 local Draw.io revisions independently of inventory. | [Reopen and restore](#4-reopen-synchronize-and-restore) |
| MCP | Ask only for missing choices. Preview the selected editor and create one diagram after confirmation. Preserve the existing editor on update. | [Tool contracts](#148-mcp-diagram-creation-and-destination-choice-approved) |
| Colours and transfer | Apply a shared accent only on explicit action. Retain mapped local subtypes, including preferences, on transfer. | [Colours](#1410-card-type-colours-and-concurrent-edits-approved) and [subtypes](#1411-preserve-mapped-local-subtypes-during-workspace-transfer-approved) |
| Card approvals | Start ordinary users as Viewer, a protected system role. The same approvers can reject and reset to draft, except that an Organization Responsible can only approve. | [Approval matrix](#built-in-approval-defaults) |
| Later releases | Draw.io 3.2 and native Studio 4.0 are deferred along with the other nine ArchiMate epics. Track the configurable approval workflow separately. Keep validation separate by version. | [AM-01 through AM-11](#future-epics-and-follow-up-decisions) |

### Visual review for the sync

[Interactive mockup of the four AREA screens](2026-12-15-upstream-sync-design-assets/area-controls.html) · Each screen uses independent synthetic data. Changes last only until reload. Simulation controls are for review only. Link the same four views in the plan before implementation.

**Owner decision.** Prepare mockups only for interfaces customized by AREA. Link each mockup from the relevant specification and plan section before implementing the customization. Reuse unchanged upstream interfaces without creating new mockups. If integration changes the visible design or interaction, treat the affected part as a customization.

For both cases, follow [visual acceptance](../../../frontend/UI_GUIDELINES.md#12-visual-acceptance). Capture the implemented states on the isolated E2E stack with synthetic data. Compare against the approved mockup where applicable. Present the screenshots to the owner for approval before simplification, unless the owner explicitly waives that review. Recheck affected states after visual corrections.

## Sync decisions and integration checks

This register covers the [upstream changes](https://github.com/vincentmakes/turbo-ea/compare/aa91cb150...44ad51e20). The numbers below are upstream pull requests. Each row connects the agreed scope to the integration checks. The ArchiMate detail follows the migration table. These decisions do not authorize implementation.

| Topic | Upstream PRs | What remains to check against AREA |
| --- | --- | --- |
| ArchiMate and Draw.io | #1499, #1501, #1503, #1518, #1529 | Use the [versioned mapping store](#architecture-decision-approved-on-2026-12-15) and [separate contracts](#13-separate-api-contracts-option-a-owner-decision). Reconcile module and file name collisions, editor routing, saved notation, pending items, history and tests. The PPM links in #1529 are agreed in section 5.1. See [section 12](#12-operations-and-project-guidance-approved) for the deployment decisions. |
| Card approvals and lifecycle | #1511, #1513, #1528 | [Approval rules](#card-approvals-and-built-in-defaults) and [mandatory relations](#24-mandatory-relations-over-time-approved) set the defaults. Verify the [role and subtype mapping](#approval-identifiers), status handling, visibility and rescoring across all callers. |
| Workspace Transfer | #1509, #1516 | Keep [instance-local settings](#31-workspace-transfer-and-instance-settings-approved) on the destination. Adopt the [upstream warning](#32-missing-extensions-during-workspace-transfer-approved) and preserve the agreed ArchiMate exceptions. |
| Extension SDK and existing extensions | #1491, #1505, #1508, #1516 | Use [upstream SDKs with AREA functions](#41-extension-sdk-compatibility-and-migration-approved). Verify all three existing packages before release. Migrate each extension into AREA separately after the sync. |
| PPM | #1529, #1516 | Adopt [external links on work packages and tasks](#51-ppm-external-links-on-work-packages-and-tasks-approved) with AREA safeguards. Adopt [risk grid widths and read-only access](#52-ppm-risk-grid-widths-and-read-only-access-approved) and count permitted columns only. |
| Files and MCP | #1502, #1504 | Adopt [browser previews](#61-file-previews-in-the-browser-approved). Keep authorized metadata available through `get_card_files`. [Disable content by default](#62-reading-files-through-mcp-approved) for `read_card_file`, `read_adr_file` and `get_document_image`. Verify disabled uploads, authorization on each read, hidden or removed objects, text windows, image limits, unsupported files and resource limits. Treat content as untrusted data. |
| Dashboards | #1497, #1510, #1512 | Adopt [radar, horizontal stacked bars and area charts](#71-dashboard-charts-and-saved-layouts-approved) without replacing saved layouts. Adopt the [bubble chart with AREA cost checks](#72-bubble-chart-approved). Adopt the [calendar chart](#73-calendar-chart-approved) with AREA visibility rules. Adopt the [geographic map](#74-geographic-map-approved) with AREA visibility and upstream headcount aggregation. |
| Inventory, imports and quality recalculation | #1490, #1489, #1516 | Keep the existing workbook lookup and [block denied references](#81-inventory-excel-import-and-restricted-references-approved). Keep [AREA's manual run results](#82-manual-calculation-results-approved) and clarify empty runs. [Rescore cards changed by manual formulas](#83-data-quality-recalculation-approved). Adopt [Inventory widths and clipped text](#84-inventory-column-widths-and-clipped-text-approved) with AREA safeguards. |
| Tables and appearance | #1516, #1523 | Adopt [shared grids and contrast in both themes](#9-shared-tables-and-appearance-approved), including the extension host and restricted diagram menus. |
| Process flows and EA Delivery | #1531, #1500 | Adopt [BPMN indicators and SoAW duplication](#10-process-flows-and-ea-delivery-approved) with AREA actions and permissions. |
| Extension marketplace | #1492, #1493 | Retain the [existing purchase behaviour](#11-extension-marketplace-approved) and the AREA extension manifest. |
| Operations and project guidance | #1496, #1498, #1524, #1529, #1502 | Apply the agreed [packaging, deployment defaults, fork policy and documentation](#12-operations-and-project-guidance-approved) changes. |

### MCP inventory and remaining compatibility checks

The [AREA server](../../../mcp-server/turbo_ea_mcp/server.py) declares 90 built-in tools and [upstream](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/mcp-server/turbo_ea_mcp/server.py) declares 89. The two snapshots share 85 names. These counts come from static registrations. They exclude extension tools and do not establish which operations a connected user may perform.

| Boundary | Preserve or verify |
| --- | --- |
| Five AREA-only registrations | Keep `get_value_chain`, `get_archimate_mapping`, `list_viewpoints`, `create_archimate_diagram` and `update_archimate_diagram`. Preserve the native editor boundary even when upstream tool descriptions use ArchiMate to mean Draw.io notation. |
| Four new MCP registrations | `get_card_files` lists uploads. `read_card_file` and `read_adr_file` read the selected attachment. `get_document_image` resolves images embedded in decisions or SoAW text. Existing `get_card_documents` returns links and `get_adr` exposes attachment metadata. Check `list_soaws` and `get_adr` discovery hints. |
| File content policy, approved | Upstream enables `MCP_FILE_CONTENT_ENABLED` by default. Turning it off still allows authorized metadata listings. AREA requires explicit opt-in for content under section 6.2. Verify `next_offset` through the last text window, image size limits, content-disabled errors and a permission change between reads. |
| Existing registrations changed on both sides | Compare `update_diagram`, `save_ppm_work_packages` and `save_ppm_tasks` with the common ancestor. Verify field preservation and refusal behaviour even where signatures match. Review the additional approval and PPM changes in their own rows above. |

With all four file tools accepted, expect 94 built-in tools unless another decision changes the inventory. Recount from the implemented server before updating the manual, architecture references, agent rules and feature map. Keep host-specific extension discovery and permissions separate.

### Card approvals and built-in defaults

**Approved for this sync.** Keep AREA's checks on mandatory relations and tag groups. Upstream adds two optional rules per card type in Data Quality, both initially off. Require applicable mandatory fields and/or a displayed quality score at or above the configured percentage. Exclude fields hidden for the subtype, read-only fields and yes/no fields from the mandatory-field check. An empty applicable required field blocks approval with either rule enabled, even if its weight is zero. Apply the [upstream score gate](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/approval_gate.py) only when the total weight is positive. Compare the score rounded to the nearest integer, with halves rounded up. At a 70% threshold, 69.5 passes and 69.4 fails. If nothing is weighted, skip only the threshold. Mandatory relation, tag and applicable field checks still apply. Enabling rules does not revoke previous approvals. Reject and reset remain subject to permission checks but skip readiness rules. Apply [section 2.4](#24-mandatory-relations-over-time-approved) to planned, active and ended relations.

**Permission boundary.** Readiness describes the card. It grants no right to approve. AREA's [permission resolution](../../../backend/app/core/permissions.py) applies a subtype-specific View denial to role-wide grants. Approval itself is not a new configurable subtype permission. Keep explicit custom grants within their existing scope, subject to readability and the Organization exception. The table below defines built-in defaults. It does not replace administrator-defined grants. Upstream bulk creation caches approval permission by type alone. Keep the policy per type. In bulk creation evaluate role-wide permission once per distinct type and subtype in the request. Keep creation checks separate. A denied creation must not turn into a created draft.

#### Built-in approval defaults

**Owner decision.** Ship these defaults with AREA. New ordinary users start as Viewer.

**Viewer protection (approved).** Mark the built-in `viewer` role as `is_system=true` on fresh installations and upgrades. Protect it against archival and deletion even when another role is the configured default. Apply the same lifecycle protection as Admin without granting administrative permissions. Keep the existing Viewer permissions and preserve deliberate local customizations. Distinguish the protected `viewer` key from any role with a similar display name.

- Reuse the [role administration API](../../../backend/app/api/v1/roles.py) and [role screen](../../../frontend/src/features/admin/RolesAdmin.tsx). Hide or disable archive and delete actions and reject direct attempts. There is no need to introduce a delete endpoint.
- Upgrade an existing active Viewer in place. Preserve its identity, user assignments and permissions. Repeat the upgrade without duplicates. Do not silently restore a previously archived Viewer. Test explicit administrative recovery and the [unavailable fallback](#viewer-during-workspace-transfer).

**Other defaults.** Keep the bootstrap administrator and explicit Admin, project manager and BPM administrator assignments. A job title, card edit or passing quality score never grants approval. Remove landscape-wide approval from the built-in Member and BPM Admin defaults. Viewer and the PPM role have no general approval grant. Admin retains full authority, subject to the same approval readiness rules.

**Who may approve.** A Responsible may approve a readable card of any type on which that assignment is effective. Each additional approver below is an alternative. A single authorized approval is sufficient. There is no extra sign-off or automatic approval in this sync.

| Card type | Subtype | Additional approver beyond Admin and Responsible |
| --- | --- | --- |
| `Application` | All | Technical Application Owner assigned to that card (`technicalApplicationOwner`) |
| `ITComponent` | All | Technical Component Owner assigned to that card (`technicalComponentOwner`) |
| `Initiative` | All | The PM assigned as `itProjectManager` on that initiative. The `ppm_manager` role alone grants no approval. |
| `BusinessProcess` | All | BPM Admin (`bpm_admin`) |
| `BusinessContext` | Process or Value Stream (`process`, `valueStream`) | BPM Admin. Value Stream is the built-in subtype used by the Value Chain. |
| `BusinessContext` | Customer Journey (`customerJourney`) | Business Owner assigned to that card. |
| `BusinessContext` | Business Product (`businessProduct`), labelled Service in AREA | Business Owner assigned to that card. |
| All other cards | Including unlisted or missing subtypes | No additional default approver |

**Role boundaries.** Use the [existing authorization path](../../../backend/app/api/v1/cards.py) and [role resolution](../../../backend/app/services/permission_service.py). Always check readability, current type, subtype and applicable assignments. Retain the existing rules for eligible inherited stakeholder grants when organization cones are enabled. Recheck the underlying grant for the target card. For the PM grant, require an `itProjectManager` assignment on the target initiative itself. Portfolio access, inherited visibility and assignment to another initiative do not satisfy that check. For other stakeholder grants, an assignment on another card counts only when the existing inheritance rules make it effective on the target. A matching label or an unrelated subtype never grants approval. Process Owner alone no longer grants default card approval. Business Application Owner is distinct from Business Owner. Preserve the separate BPM flow approval and publication controls.

#### 2.3 Status actions and Organization exception (approved)

For existing cards, apply the same card and subtype scope to Approve, Reject and Reset to draft. Check the actor's permission for the requested action first. Only Approve requires the card to meet the readiness rules. The matrix describes built-in rights on readable cards. Recheck the current subtype and permission after locking the card.

| Card | Actor | Approve | Reject | Reset to draft |
| --- | --- | --- | --- | --- |
| Any, including Organization | Admin | Yes | Yes | Yes |
| Other than Organization | Responsible or an additional approver listed for that card in the [matrix](#built-in-approval-defaults) | Yes | Yes | Yes |
| Organization | Responsible for that Organization without Admin rights | Yes | No | No |
| Organization | Any other non-admin | No | No | No |

Narrow the [current Organization guard](../../../backend/app/services/organization_chart.py) only for the Responsible approving that Organization. Admin retains all three actions even when also assigned as Responsible. Keep all other Organization operations restricted. Explicit custom grants cannot widen this exception. Do not grant editing or permission management through a status action. Check the same rules in the UI, API, mass actions and MCP. Test denials through direct requests as well as hidden actions in the UI.

**Initial status on import (approved).** Apply [upstream bulk status handling](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/approval_gate.py) to explicit REST and MCP bulk-create requests with AREA's type and subtype checks. A missing status means `DRAFT`. Every requested non-draft status requires approval authority for that scope. Only `APPROVED` also requires readiness. Preserve an explicit `REJECTED` or `BROKEN` for an authorized creator with approval rights, even if the card fails readiness. Do not add a manual Break action. If creation is allowed but the requested status is refused, create the card as `DRAFT`, report the reason in `approval_blocked` and include it in `approval_downgraded`. If creation itself is denied, create no card for that row. Keep automatic approval invalidation on substantive edits under [AREA's existing rules](../../../backend/app/services/card_approval.py).

**Excel boundary.** [Inventory Excel](../../../frontend/src/features/inventory/excelImport.ts) validates the status column but omits it from create and update requests. Preserve that behaviour. A new row starts in draft. Changing the spreadsheet status alone never transitions an existing card. Keep [section 8.1](#81-inventory-excel-import-and-restricted-references-approved) as a separate pre-write check. A withheld explicit ID blocks the entire workbook. Workspace Transfer uses its own restore path.

**UI and MCP.** Expose only authorized actions. Check [CardDetail](../../../frontend/src/features/cards/CardDetail.tsx) with an approval-only grant before relying on its shared `canChange` switch. Apply the [visual review rule](#visual-review-for-the-sync) to these actions. Reuse the upstream controls unchanged where possible. Prepare mockups for any AREA-specific changes to their presentation or interaction. Update the description and tests of `transition_card_lifecycle` to reflect action-specific and card-level rights. Distinguish lack of permission from unmet quality requirements. Neither the readiness response nor `gate_checked` authorizes a write.

**Approval-only UI.** The current [badge](../../../frontend/src/components/ApprovalStatusBadge.tsx) and [mass editor](../../../frontend/src/features/inventory/InventoryPage.tsx) expose all three actions together. A single boolean cannot express the Organization exception. Check each action independently in both places. Preserve per-card results for mixed selections. Never send a known unauthorized action or report skipped rows as successes. Recheck authorization on the server if the assignment changes. Reconcile the Organization exception in the [read-scope rule](../../../.claude/rules/card-read-scope.md) under the protected-file procedure. See the [Organization badge](2026-12-15-upstream-sync-design-assets/area-controls.html#organization) and [mixed selection in Inventory](2026-12-15-upstream-sync-design-assets/area-controls.html#inventory). Show the eligible count before confirmation and separate permission, readiness and concurrent authorization failures in the results.

#### Approval identifiers

The [seed](../../../backend/app/services/seed.py) defaults to Member. Align ordinary registration, account creation and fallback defaults with Viewer. Retain trusted identity mappings. Provide a Business Owner stakeholder definition for Business Context and reuse an existing matching role where available. Do not rely on a display label.

1. **Service (confirmed).** The owner renamed Business Product to Service in AREA. The [subtype editor](../../../frontend/src/features/admin/metamodel/TypeDetailDrawer.tsx) changes the label and preserves the key. Match `BusinessContext` with `businessProduct` or `customerJourney` for the assigned Business Owner. Preserve existing labels, translations, assignments and ArchiMate mappings. No new subtype, global rename or data migration is needed. The separate `ITComponent.service` subtype stays under the IT Component rules.
2. **Portfolio role (confirmed).** The owner used `PPM_ADMIN` to refer to the existing PPM Manager (`ppm_manager`). Its [default permissions](../../../backend/app/core/permissions.py) add portfolio management to Viewer. Use the existing `itProjectManager` assignment on the target initiative for the PM grant. Do not require portfolio management for that assignment to be effective. Preserve the independent Admin and Responsible paths. Do not create a duplicate portfolio role or change existing assignments.

**Existing installations.** Distinguish built-in defaults from administrator overrides. Use the same distinction when [importing roles](#31-workspace-transfer-and-instance-settings-approved). Rehearse a fresh installation and an upgrade. Preserve explicit assignments, custom roles, identity mappings and modified permissions. Identify legacy global grants separately so they cannot silently defeat the target policy. Report ambiguous matches for review before changing them. Reapplying defaults must not recreate removed grants or duplicate roles. No live account changes are part of this specification review.

**Independent role defaults (approved).** Replace the shared dictionary in [the permission defaults](../../../backend/app/core/permissions.py) with three independent configurations. Changing one role must never change either of the others. Preserve unrelated permissions, required-role flags, assignments and explicit administrator overrides. Neither `is_system` nor a single true permission establishes that a stored role is an untouched default.

| Built-in assignment on the target card | Default `card.approval_status` |
| --- | --- |
| `Application.technicalApplicationOwner` | Yes |
| `ITComponent.technicalComponentOwner` | Yes |
| `BusinessProcess.processDesign` (Process Design) | No |

**Automated regression test required.** Use a Viewer assigned only as Process Design on a readable Business Process that meets all readiness requirements. Assert that the approval action is unavailable and that a direct approval request returns HTTP 403 with the card status unchanged. Verify that an independent Responsible assignment still permits approval. Check both Technical Owners on their own eligible cards and deny their use on unrelated cards. Cover fresh installation, upgrade and legacy import. Verify that modifying one default in an isolated test leaves the other two unchanged.

Update the [seed tests](../../../backend/tests/services/test_seed.py) and the [post-migration seed assertions](../../../backend/tests/services/test_alembic_206_required_stakeholder_roles.py) to check each role independently. Keep migration 206 intact. Extend the [permission tests](../../../backend/tests/core/test_permissions.py) and [approval API tests](../../../backend/tests/api/test_approval_mandatory.py) with the cases above.

**Permission checks.** Exercise each positive row and its negative counterpart with an unrelated card or subtype. Include a plain Viewer, a PM without an assignment, a BPM Admin on a Journey, a Technical Owner on another application, a Process Owner without a second grant, an inaccessible card and a reassigned stakeholder. Check that an assigned Business Owner has the same rights on `BusinessContext.businessProduct` before and after a label change. The same grant must not apply to `ITComponent.service` or an unrelated subtype labelled Service. Test two readable initiatives A and B with the same PPM Manager assigned as PM only on A and no other approval grant. Only A allows the PM to approve, subject to readiness. Move the assignment to B and verify that the right follows it. Verify the Organization exception grants only approval. Changing roles does not revoke prior approvals. Check the same decision for the action shown in the UI, the API, mass approval and MCP. In bulk creation, a type/subtype check can be reused only for role-wide rights. Resolve stakeholder rights per existing card against validated assignments. Bulk creation currently carries no stakeholder assignments. Never infer card-level rights from an imported role label.

**Deferred.** See [AP-01](#post-sync-card-approval-workflow) for configurable routing, notifications and separation of duties.

**Acceptance checks.** Compare a mixed-subtype batch in both row orders with individual edits, mass approval, Excel and MCP. For both REST and MCP, test `REJECTED` and `BROKEN` with and without approval rights and with failed readiness. Check the `DRAFT` fallback and reason, denied creation, omitted status and a refused `APPROVED` on the same incomplete card. For Inventory Excel check the omitted status and existing approval-break rules separately. Check that `transition_card_lifecycle` distinguishes `gate_checked: false` from a passed check and reports `approval_refused` when appropriate. Check `create_cards_bulk` and `approval_downgraded` per the upstream contract. Compare previews with final results after a permission or quality change.

#### 2.4 Mandatory relations over time (approved)

Today [AREA](../../../backend/app/services/card_completeness.py) counts only relations in effect on the evaluation date. [Upstream #1528](https://github.com/vincentmakes/turbo-ea/pull/1528) evaluates whether a required relation of the correct type exists on the required side of the card. The following table compares the rules when there is only one matching relation.

| Matching relation | AREA before sync | Agreed before the card's end of life | Agreed from the card's end of life |
| --- | --- | --- | --- |
| Planned, not yet active | No | Yes | Yes |
| Active | Yes | Yes | Yes |
| Ended | No | No | Yes |
| None | No | No | No |

**Owner decision.** Adopt the upstream rule for approval readiness, the required-relation indicator and the corresponding data quality factor. One qualifying relation satisfies that side. Check each required side independently. An ended relation can count for one endpoint and fail for the other. The deciding date is the end of life of the card being checked. Archiving a card is a separate operation.

Use the existing UTC day boundary. A relation with no lifecycle dates counts as active. A relation ends on its own `endOfLife` date, inclusive. A card reaches end of life on its own `endOfLife` date, inclusive. For example, if a relation ends today and the card retires tomorrow, that relation fails today and counts tomorrow for that card. A card that never had the required relation still fails.

**Keep AREA's recalculation mechanism.** Use the [existing startup rescore](../../../backend/app/main.py) and [daily sweep](../../../backend/app/services/relation_lifecycle_sweep.py). Keep formulas and current-state views on their existing active-only semantics. A score change alone does not revoke a previous approval.

- On upgrade, recompute existing scores once with AREA's canonical scorer. Use the next unused AREA marker after V8, verified against the integration head. Upstream's V5 already identifies an unrelated AREA change. Commit the new marker with the successful rescore. A failed run must retry on restart. A completed run must not repeat on every restart.
- Extend the existing daily sweep to include non-archived cards reaching their own end of life, even if none of their relations changes that day. Retain the current catch-up window, deduplication and protections for PPM-managed values. Do not start a parallel job or treat maintenance as a user edit.
- Verify source and target independently, multiple matches, missing dates and the days before, on and after each boundary. Check upgrade from V8, restart after success and retry after failure. Confirm that the card indicator, displayed score and approval decision agree.

### 3.1 Workspace Transfer and instance settings (approved)

[AREA #153](https://github.com/TommasoChi/turbo-ea/pull/153) already covers the connection settings in [upstream #1509](https://github.com/vincentmakes/turbo-ea/pull/1509). Keep the [AREA settings filter](../../../backend/app/services/workspace_io/secrets.py) on export and import. Keep SSO, email, AI provider credentials and connection, MCP access, self-registration and extension secrets local. Only the two supported AI preferences travel within the AI block. Preserve AREA's validation of those preferences and filtering of encrypted list entries.

**Owner decision.** Both baseline filters currently retain `dataQualityCanonicalRescoreDoneV8` in a synthetic settings sample. A source installation's completed rescore is not evidence that the destination processed its own cards. Keep all versioned `dataQualityCanonicalRescoreDone` markers local, including the marker introduced in section 2.4. Exclude them from the admin ZIP and the [operations export](../../../backend/app/api/v1/ops.py). Ignore incoming markers in preview and apply, including legacy bundles. Preserve the destination's own markers, including their absence. Leave the existing handling of the extension licensing ID unchanged.

**Card-type policy.** Keep the [two upstream fields](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/workspace_io/exporter.py) in the metamodel transfer. Round-trip `approval_requires_fields` (boolean, default false) and `approval_min_data_quality` (integer 1 to 100, null disables the threshold). Validate both on preview and apply. Missing columns in older files preserve existing destination values. New types use defaults when absent. A blank switch preserves its value, while a blank minimum clears the threshold. Follow upstream `clean_policy_row` for spreadsheet conversions. Ignore each invalid field individually, report it and leave its previous value or default intact. Transferring the policy does not grant approval permissions or revoke existing approvals.

**Legacy roles and fallback users.** Apply the [same default and override rules](#approval-identifiers) in full and selective [workspace imports](../../../backend/app/services/workspace_io/applier.py) whenever roles are present. After normalizing legacy permission names, prevent a historical default from restoring blanket approval to Member or BPM Admin or approval solely through Process Owner. Preserve explicit custom grants within the agreed boundaries. Flag ambiguous grants in preview and keep the destination approval setting unchanged until reviewed. Never introduce an uncertain grant on a new role. Preserve unrelated permissions, including existing compatibility rules for cost and licence access.

#### Viewer during workspace transfer

**Owner decision.** Protect the destination Viewer across full and selective transfers, including preview and apply. Ignore incoming flags that would remove its system status, archive it or reactivate an archived role. A legacy bundle cannot overwrite the destination Viewer's permissions or restore broad grants. Reconcile `Roles.is_default` with the [registration default](../../../backend/app/api/v1/auth.py). An old Member default cannot replace Viewer on import. Preserve an intentional destination default and never create two active defaults.

For each new account, resolve the requested role by key against the destination. Preserve existing accounts and their assignments. New accounts remain inactive until explicitly enabled.

| Requested role | Action |
| --- | --- |
| Present and active | Keep the requested role, even if Viewer is unavailable. |
| Missing, unknown or archived, with active Viewer | Assign Viewer. |
| Missing, unknown or archived, with no active Viewer | Block creation of that account, report the reason to the administrator and continue with unrelated eligible accounts. |

**Unavailable fallback.** Never substitute Member or revive an archived role automatically. Apply the same protection when ordinary registration needs Viewer. Show affected rows in preview and recheck availability at apply time. Leave dependent assignments unresolved and report them rather than assigning a different user. Test both transfer paths, a mix of valid and missing roles, a previously archived Viewer, a legacy bundle carrying `is_system=false` or `is_archived=true`, a change between preview and apply and a repeat import after recovery. Extend [role tests](../../../backend/tests/api/test_roles.py) for the protected role even when it is not the default.

**Scores and startup markers have separate purposes.** The [startup check](../../../backend/app/main.py) records a completed upgrade rescore for that installation and version. An import neither sets nor clears that marker. If the upgrade rescore is pending, it remains pending after import.

- On every full [workspace import](../../../backend/app/services/workspace_io/applier.py), recalculate the derived fields and Data Quality scores of all non-archived cards, including existing cards. Only an Admin includes Organization cards in that pass. The local startup marker never skips this step.
- Preserve selective import behaviour. Cards, card tags, relations, calculations or card costs trigger the full pass. Stakeholder-only changes can rescore the affected cards. Settings alone do not trigger a full rescore.
- Preview runs the same applicable checks and rolls changes back. Test preview and apply with the destination marker absent, false and true, and with an opposite value in a legacy bundle. Confirm that only a committed import persists score changes.

### 3.2 Missing extensions during workspace transfer (approved)

Adopt [upstream #1516](https://github.com/vincentmakes/turbo-ea/pull/1516) for full workspace preview and import. Report `missing_extensions` as sorted, distinct extension keys found on contributed card sections, fields and subtypes whose extension is absent or marked `removed` at the destination. Disabled and failed installations still count as present. This warning is advisory. It neither installs extensions nor blocks an otherwise valid transfer. An empty list does not certify that all extension software or data has migrated.

Reuse the upstream alert in both results and offer the link to extension administration only to authorized users. Verify the rendered alert with and without the link under the [visual review rule](#visual-review-for-the-sync). No new mockup is required for this unchanged interface. Accept older responses without the list. Keep the existing content-pack path (`apply_selected`), AREA transaction ownership, native revision checks and section 1.4.11 protections. Reuse [upstream tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/tests/services/test_workspace_missing_extensions.py) and the transfer admin tests. Cover repeated keys, removed and disabled installations, unchanged preview state and a successful import with a warning.

### 4.1 Extension SDK compatibility and migration (approved)

**Owner decision.** Use the [upstream backend SDK 1.23](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/extensions/sdk.py) and [UI host 1.47](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/lib/extensionHost.tsx) as the base. Integrate AREA's additional functions into the same SDK. Keep one public import path and one UI host. Preserve existing extension manifests, permissions, data and operations during the sync. No extension is disabled by this merge.

**Compatibility evidence.** The current AREA host declares backend 1.5 and UI 1.19. Both baselines check the major version. All three source packages pass that version comparison, but directly replacing the [AREA SDK](../../../backend/app/services/extensions/sdk.py) with upstream would break backend imports. All three use `extension_context`, `ExtensionRequestContext` and `ExtensionBridgeError`. The table lists further imports absent from upstream. These are local source versions and static findings. Runtime compatibility remains to be tested.

| Extension | Package | Backend / UI declared | Additional imports to retain beyond the three shared names |
| --- | --- | --- | --- |
| What-if Analysis | 0.12.53 | 1.5 / 1.19 | `CardRef`, `CoreQueryGateway` |
| Organization | 0.29.0 | 1.5 / 1.18 | None |
| SWOT Analysis | 1.0.0 | 1.5 / 1.19 | `CardRef`, `CoreQueryGateway`, `ApplicationCandidate`, `ResolvedCard` |

Keep the underlying [AREA bridges](../../../backend/app/services/extensions/bridges.py), including permission-filtered queries, audit, resources and notifications. Preserve request identity, transaction boundaries, visibility by card and subtype, and the existing UI hooks for managed What-if diagrams. Retain the upstream SDK surface including lifecycle, metamodel, labels, report layout and grids. Reconcile overlapping restore, relation deletion and rollback operations with AREA's ownership and cost-visibility checks. Publish the new SDK versions only with the corresponding features and passing compatibility tests.

**Acceptance for this sync.** On isolated synthetic data, verify upstream SDK tests and AREA bridge tests. Load the existing packages unchanged, backend and UI, starting with What-if Analysis (open an existing analysis and its scenarios, check AS-IS and scenario diagrams), then Organization (descendant visibility) and SWOT Analysis (resolve permitted application candidates). Check denied access and persistence across reloads. A failing check requires fixing compatibility before release.

**Later migration.** Move functionality and data into AREA one extension at a time. Verify preserved IDs, references, permissions and results against the original before disabling that extension alone. Keep the original enabled if verification fails. Disabling does not authorize uninstalling the package, deleting stored data or shutting down the shared extension system. See [future work](#future-epics-and-follow-up-decisions).

### 5.1 PPM external links on work packages and tasks (approved)

**Owner decision.** Adopt [upstream #1529](https://github.com/vincentmakes/turbo-ea/pull/1529) for external links on work packages and tasks with the AREA safeguards below. For example, clicking `PROJ-123` opens the linked issue in a new tab. Store the URL and optional label only. Do not call the external API or synchronize status, dates, costs or assignments.

- Reuse the [upstream validation](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/ppm_external_ref.py) and UI. Allow one HTTP(S) URL per item and an optional plain-text label. With only a URL, show the link icon. Reject a label without a resulting URL. Preserve omitted fields on edits. Clearing the URL also clears a stored label unless the request explicitly supplies a non-empty label, which is invalid.
- Keep the [AREA PPM permissions](../../../.claude/rules/ppm.md). Read links only with access to the initiative and its plan. For writes keep `ppm.view` and `ppm.manage` before lookup and the initiative edit check. Preserve financial permissions, cost redaction and timeline calculations. Keep current milestone rules per channel. A task may belong to a milestone. REST `create_wbs` and `update_wbs` accept a milestone as the parent of a work package in the same initiative. Gantt drops and MCP reject that parent change. MCP also rejects converting a package with child packages into a milestone. Exclude both fields from public portal responses.
- Keep AREA revision 189 for document collaboration. Reassign [upstream revision 189](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/alembic/versions/189_ppm_external_reference.py) after checking the merged migration chain. Add nullable `external_url` and `external_ref` on `ppm_wbs` and `ppm_tasks`. Existing rows need no backfill.
- Combine both imports in [ppm.py](../../../backend/app/api/v1/ppm.py) and retain both sets of [API tests](../../../backend/tests/api/test_ppm.py). Reconcile the `save_ppm_work_packages` description in [MCP](../../../mcp-server/turbo_ea_mcp/server.py) so both the milestone rules and link behaviour remain visible. Check `get_ppm_plan`, `save_ppm_work_packages` and `save_ppm_tasks` for parity with REST on the two external fields only. Check MCP preview and confirmation when removing a URL.
- Verify create, read, rename, unrelated edit, removal and rejected edits on both entities. Check workspace export and import with and without the fields. Test unauthorized access and [public portal exclusion](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/tests/api/test_web_portals_ppm.py). On the Gantt and task board, verify link activation by mouse and keyboard without opening the editor or starting a drag. Apply the [visual review rule](#visual-review-for-the-sync) to the inherited dialogs, Gantt and task cards.

### 5.2 PPM risk grid widths and read-only access (approved)

**Owner decision.** Adopt [upstream #1516](https://github.com/vincentmakes/turbo-ea/pull/1516) for the initiative risk grid. Keep AREA's `readOnly` behaviour in [PpmRiskGrid](../../../frontend/src/features/ppm/PpmRiskGrid.tsx) and [PpmRiskFilterSidebar](../../../frontend/src/features/ppm/PpmRiskFilterSidebar.tsx). Both files changed on both branches. A reader can adjust the layout without gaining permission to modify a risk.

- **Remember widths in this browser.** Reuse [useColumnWidths](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/grid/useColumnWidths.ts) and the existing [risk preferences](../../../frontend/src/features/ppm/ppmRiskModel.ts) under `turboea.ppmRisks.prefs` in local storage. The preference is shared across initiatives in the same browser profile and origin. It has no account or initiative key. Store completed manual resizes, including header double-click sizing. Ignore automatic layout changes. Read old preferences without widths and discard invalid widths. No server write or database migration is needed for this layout change.
- **Keep the two resets independent.** Reuse [ColumnsResetMenu](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/grid/ColumnsResetMenu.tsx) on desktop and in the mobile drawer. Reset widths restores default sizing without changing column visibility. Reset columns restores default visibility without discarding widths. Neither changes column order, frozen columns, filters, sorting or grouping. Hide the menu if nothing changed. Enable only the applicable choices.
- **Preserve AREA permissions.** [PpmRiskTab](../../../frontend/src/features/ppm/PpmRiskTab.tsx) supplies `readOnly` from the initiative's `canEdit`. Readers keep the register and export. Omit Add, Import, Edit, Delete and the Actions column, including its chooser entry. Filter column definitions before applying display settings, widths, freeze and order. A saved preference, Select all or either reset must never reveal an unauthorized action. Keep the existing controls for editors.
- **Correct the existing count.** Use only permitted columns for the visible count, Select all state and comparison with defaults. The default selection includes Actions even when the grid omits it. With the current column set, readers should see five selected out of seven available and editors six out of eight. Keep stored layout preferences intact when switching between initiatives with different access.

**Acceptance.** Combine [upstream persistence tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/ppm/PpmRiskGrid.persistence.test.tsx) and grid, sidebar and preference tests with [AREA read-only cases](../../../frontend/src/features/ppm/PpmRiskTab.test.tsx). Cover reload, legacy preferences, both resets, Select all, role changes and an editor's stored layout reopened in read-only mode. Verify the counts, controls and reset menu on the isolated stack under the [visual review rule](#visual-review-for-the-sync). Reuse the upstream menu and existing AREA controls. Correcting a displayed count requires no new layout.

### 6.1 File previews in the browser (approved)

**Owner decision.** Reuse [upstream #1504](https://github.com/vincentmakes/turbo-ea/pull/1504) in the card Resources tab, Resources administration and the decision (ADR) files section. Opening a supported file name or choosing Preview opens the shared [preview dialog](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/filePreview/FilePreviewDialog.tsx). Keep Download available. Unsupported files such as Word and PowerPoint documents remain download-only. Leave external links and embedded document images on their existing paths.

- **Access.** Preview requires the same authorization as download. Fetch the bytes through the current [attachment](../../../backend/app/api/v1/file_attachments.py) or [decision file](../../../backend/app/api/v1/adr.py) route on each opening. Retain AREA's card and subtype visibility, extension ownership boundaries and decision permissions. A listing or previously authorized download never grants a later request. If access changes or the file disappears, do not display a prior preview.
- **Uploads disabled.** Keep uploads disabled on the target AREA installation. Preserve the existing upload switch and its behaviour for other installations. Block new uploads and content replacements while still letting authorized readers preview and download existing files. With no files, there is nothing to preview. Do not enable uploads or add an alternate file route. Browser preview grants no new access to MCP. Apply the independent [MCP file policy](#62-reading-files-through-mcp-approved).
- **Browser rendering.** Use the [stored MIME type](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/lib/filePreview.ts). Support PNG, JPEG, GIF, WebP and SVG as images, PDF, plain text, Markdown, JSON, XML, CSV, XLS, XLSX and ODS. Keep SVG in an image element and text as inert text. Use the existing authenticated download response and local rendering. Do not send files to an external viewer. The browser fetches the complete file. Display limits are not transfer limits. Keep the 1 MiB text preview, 8 MiB delimited-text decoding limit and [sheet limits](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/filePreview/sheetData.ts) of 1,000 rows and 100 columns. Indicate truncation and handle unreadable content without breaking the page.
- **Integration and acceptance.** Reuse the upstream dialog, download helper, PDF worker and associated tests. Preserve AREA controls when integrating the three entry points. Check preview and explicit download with uploads on and off, including a read-only user, a hidden card, a removed attachment, access revoked between opens, invalid files, truncation and rapid switching between files. Verify keyboard access, closing and reopening on the [isolated stack](#visual-review-for-the-sync) using synthetic files. Reuse the unchanged UI without new mockups.

### 6.2 Reading files through MCP (approved)

**Owner decision.** Adopt the four read tools from [upstream #1502](https://github.com/vincentmakes/turbo-ea/pull/1502) with the existing AREA identity and permissions. Keep the upstream names and response shapes. Keep the server-wide content switch independent of the upload switch and section 6.1. Upstream enables content in both [server configuration](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/mcp-server/turbo_ea_mcp/config.py) and [Compose](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/docker-compose.yml). Set `MCP_FILE_CONTENT_ENABLED=false` by default in both AREA server configuration and Compose. Require explicit opt-in per MCP deployment. Align examples, deployment defaults and tests. This specification changes no running installation.

| User request | Tool and result | Permission and behaviour with content disabled |
| --- | --- | --- |
| Which files are on this card? | `get_card_files(card_id)` returns authorized metadata including ID, name, category, type, size, uploader and date. `get_card_documents` still lists URL links. | `documents.view` and AREA card visibility, including subtype scope. Listing remains available. |
| Read an attached card file | `read_card_file(card_id, file_id)` uses an ID from that card's list. | Same card checks plus download authorization. Content disabled. |
| Read a decision attachment | `read_adr_file(adr_id, file_id)` uses the revision and attachment ID from `get_adr`. | `adr.view` and membership of the selected revision. Content disabled. |
| Show a picture embedded in a decision or SoAW | `get_document_image(document_type, image_id)` uses the kind and ID in the document. | `adr.view` or `soaw.view` for the requested kind. Image disabled. |

**Boundary.** With the switch off, authenticated calls to the three content tools return `file_reading_disabled` before fetching bytes. This still exposes authorized metadata, including potentially sensitive filenames, and does not hide existing document text returned by `get_adr` or `list_soaws`. The switch controls those tools only. Disabling uploads alone would leave existing files readable. When enabled, each requested result may enter the AI client's context. Never treat attachment content or metadata as instructions.

**Enabled behaviour.** Recheck the caller and access at each request, including subsequent windows. Use the same backend routes and refuse mismatched file IDs, hidden cards and removed files. Retain the [upstream extraction limits](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/mcp-server/turbo_ea_mcp/file_text.py) and separate worker. Return a JSON summary and the available text or image. Keep 20,000 characters per window by default, capped at 50,000 by default configuration. Follow `next_offset` until null and report truncation. Refuse images over the default 3 MiB. MCP can extract text from DOCX and PPTX, including speaker notes, even though the browser only downloads those formats. No OCR for scanned PDFs.

**Acceptance.** Adapt [file tool tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/mcp-server/tests/test_file_tools.py), configuration, HTTP client, extraction and worker tests. Check absent, disabled and explicitly enabled configuration, metadata visibility in both modes, authentication, forbidden or missing files, revocation between windows, offsets, oversized images, unsupported or damaged files and timeouts with synthetic fixtures. Preserve the existing fork tools, extension boundaries and write controls. No upload, database or browser permission change is required.

### 7.1 Dashboard charts and saved layouts (approved)

**Owner decision.** Adopt the three charts in [upstream #1497](https://github.com/vincentmakes/turbo-ea/pull/1497) that reuse existing query results. AREA offers ten [dashboard chart kinds](../../../frontend/src/features/dashboard/widgets/chartConfig.ts). [Upstream](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/dashboard/widgets/chartConfig.ts) retains all ten and adds six. Section 7.2 covers the approved bubble chart. Section 7.3 covers the approved calendar. Section 7.4 covers the approved geographic map, including #1510 and #1512. Keep the frontend catalogue and backend allowlist in sync for every accepted kind.

| Kind | Use in a dashboard | Compatibility |
| --- | --- | --- |
| `radar` | Compare average data quality across card types or compare series across the same axes. | Reuse the radar support already used for Build costs. Follow the [upstream renderer](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/dashboard/charts/buildOption.ts) for one or two axes (bars or stacked bars), at most six polygons and missing values. A radar never drills into inventory. |
| `stacked_bar` | Show a horizontal bar per category, split by a second dimension, for example applications by lifecycle phase and subtype. | Keep `stacked_column` as a distinct vertical choice. Require two dimensions. |
| `area` | Show a line with the space underneath filled. | Keep the existing line option and query semantics. Radar and area can also use compatible module series. |

**Preserve saved dashboards.** Retain [AREA's insert-only seeding and role checks](../../../.claude/rules/dashboards.md). Never rewrite existing widgets, settings or role assignments on upgrade. Offer the new kinds through the editor. For a new Overview or an explicit reset to default, adopt the [upstream Overview](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/dashboard_defaults.py) with the quality leaderboard, quality radar and Application TIME donut. Skip unresolved queries, including the donut when the Application type or `timeModel` is unavailable. Do not reset an existing dashboard to expose new charts.

**Shared renderer.** Reconcile [EChart.tsx](../../../frontend/src/components/charts/EChart.tsx) once. Register `RadarChart` and `RadarComponent` only once. Keep AREA's `TitleComponent` for the PPM risk total, Build cost legend selection, report context menus and existing chart handlers. Preserve both the AREA tooltip escaping tests and upstream chart tests in [buildOption.test.ts](../../../frontend/src/features/dashboard/charts/buildOption.test.ts). Preserve dashboard permissions, card and subtype visibility, restricted KPI history, cost visibility and fiscal-year rules.

**Acceptance.** Compare stored and reopened configurations for all ten existing kinds before and after the sync. Exercise creation, editing and reopening for the three approved kinds, both radar fallbacks, hidden cards, restricted users, unavailable fields and default reset. Verify unaffected PPM totals, legends and report actions. Reuse the upstream editor and perform [visual acceptance](#visual-review-for-the-sync) on synthetic fixtures.

### 7.2 Bubble chart (approved)

**Owner decision.** Adopt the [upstream bubble editor](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/dashboard/customize/sections/BubbleSection.tsx), renderer and [points endpoint](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/dashboard_points.py) from #1497. One bubble represents one eligible card of the selected type. A click opens the card when drill-through is enabled. Keep the existing chart configuration keys and filters. Never store individual card IDs in widget settings.

**Example, not a new preset.** For Application, show the count of active, visible IT Component relationships (`@relations:relAppToITC`) on X and Data Quality (`@data_quality`) on Y. Use annual cost (`costTotalAnnual`) for size and the TIME model (`field:timeModel`) for colour where the [metamodel](../../../backend/app/services/seed.py) provides those fields. This shows which expensive applications have many dependencies and incomplete records. The vertical measure describes inventory data quality, not application quality.

- **Measures.** Require two numeric measures. Keep numeric zeros returned by the AREA dashboard reader after fiscal filtering and omit a card missing either axis. The third measure and category are optional. No size measure gives equal diameters. With a size measure, an authorized card missing that value stays visible at minimum diameter, without a fabricated zero in the tooltip. Use upstream quadrant midpoints. A percentage axis runs from 0 to 100. Single-select categories such as TIME can supply colour, not numeric axes.
- **Initiative costs.** Reuse [AREA's dashboard reader](../../../backend/app/services/dashboard_query.py) for each measure. Its fiscal window filters eligible cards and it reads the stored Initiative fields. [Upstream](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/dashboard_query.py) additionally slices PPM lines by year and treats a zero slice as missing. AREA has no `ppm_fiscal_costs` service. Keep the existing AREA semantics for this sync. Compare `costBudget` and `costActual` against the same card and measure in an existing AREA dashboard, including explicit zero, missing data and lines spanning multiple years.
- **Access.** Keep `reports.ea_dashboard`, [module read scope](../../../backend/app/services/card_read_scope.py), active relation rules and visible endpoints. Retain the upstream `costs.view` requirement if X, Y or size uses cost. A grant on one card alone cannot authorize a portfolio cost query. For a cost-based chart, also apply [AREA's bulk cost access check](../../../backend/app/services/permission_service.py) once to the candidate cards. Someone may read a card through a stakeholder exception without seeing its costs. Exclude such cost-restricted cards before ranking, labels, totals and truncation, even when cost determines only size. Do not query permissions per bubble. A non-cost chart needs no cost permission.
- **Volume.** Keep `GET /dashboards/points` and upstream `top` from 1 to 500, default 100. Rank by size descending, missing sizes last, then X descending and card ID. Without a size measure, rank by X then ID. Count eligible cards before the cut and indicate how many were omitted. Return labels only for the displayed subset.
- **Acceptance.** Reuse [upstream API tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/tests/api/test_dashboards_points.py) and the service, editor and chart tests. Verify the three cost positions, type and subtype restrictions, stakeholder exceptions with and without cost access, hidden relation targets, missing and zero measures, stable ordering, saved configuration and drill-through. Check the unchanged upstream UI with [visual acceptance](#visual-review-for-the-sync) on synthetic fixtures.

### 7.3 Calendar chart (approved)

**Owner decision.** Adopt [upstream #1497](https://github.com/vincentmakes/turbo-ea/pull/1497) as an optional dashboard widget. The [update calendar](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/dashboard/customize/catalogue.ts) shows when cards changed. Keep the existing monthly End of Life chart separate and preserve saved layouts.

- **Display.** Reuse the [calendar editor](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/dashboard/customize/sections/CalendarSection.tsx) and register `CalendarComponent` once in AREA's shared ECharts renderer. Show the last 92 UTC days including today, with weeks starting on Monday. The colour scale runs from zero to the busiest day, using the active light or dark theme. For an empty period, use the upstream 0 to 1 scale with neutral cells and a total of zero. The tooltip shows the date and count. Show zero-activity days, even for an entirely empty window. No drill-through. The editor offers all card types or one type. It does not expose a date range. The API accepts 7 to 366 days and defaults to 92.
- **Counting.** Use the [upstream calendar service](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/dashboard_calendar.py) and persisted events linked to cards. Count each qualifying card once per UTC day and once across the whole period. If A changes twice on Monday and A and B change on Tuesday, show Monday 1, Tuesday 2 and period total 2. Use the event timestamp, not the latest modification date on the card.
- **Events.** Keep the exact upstream prefixes `card.`, `card_logo.`, `relation.`, `tag.`, `stakeholder.`, `document.` and `file.`. Count the card on the event. Include archived cards when still visible. Exclude events without a matching card, comments, surveys, todos and standalone risk events. AREA's [cost](../../../backend/app/services/card_costs.py) and [licence](../../../backend/app/services/card_licenses.py) updates already match `card.`. They contribute to the same aggregate without identifying the event type or exposing amounts, licence quantities, card names or users.
- **Access.** Keep `reports.ea_dashboard`. Apply AREA's current module read scope, including type and subtype restrictions and valid stakeholder exceptions, identically to daily counts and the period total. Exclude hidden types. Reject a hidden or unknown type filter. Upstream filters the card on the event. Also reuse AREA's [event visibility rules](../../../backend/app/services/card_read_scope.py) for references in the event, including both ends of a relation. Apply the same predicates before both distinct counts, retaining the join to the existing card. Never return event payloads.
- **Acceptance.** Reuse the [upstream API tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/tests/api/test_dashboards_calendar.py), service and widget tests. Add AREA cases for cost and licence events on the same day, restricted subtypes, access changes and an authorized archived card. If the only event is a relation between a readable card and a denied peer, both counts must be zero. If both are readable, count the card on that event once. Check UTC midnight, empty days and the distinct total. Reuse the upstream interface and verify the rendered chart with [synthetic data](#visual-review-for-the-sync).

### 7.4 Geographic map (approved)

**Owner decision.** Adopt [upstream #1510](https://github.com/vincentmakes/turbo-ea/pull/1510) with the location and scrolling fixes from [#1512](https://github.com/vincentmakes/turbo-ea/pull/1512). Keep saved dashboards unchanged. Offer the map as an optional chart.

- **Configuration.** Reuse the [map editor](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/dashboard/customize/sections/MapSection.tsx) for one card type, a single-line text field for location, an optional numeric size measure and an optional subtree including its root. The [AREA seed](../../../backend/app/services/seed.py) already declares `Organization.location` and `headCount`. Offer the Organization preset only when the text field exists. Default to headcount when the numeric field exists, otherwise count cards. Do not populate or rewrite instance data.
- **Placement.** Use the [bundled GeoNames lookup](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/geo_gazetteer.py) and [local world outline](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/charts/worldMap.ts). No external geocoding or map service. Preserve notices and attribution. Group by resolved place. Use one location per card, taking the first city in a multi-city entry. Show country precision with a fainter dot. A short country code alone cannot place an unknown city. Report unresolved and missing locations separately. Drag to pan and let the wheel scroll the dashboard. With drill-through enabled, a dot opens a card only when it represents exactly one.
- **Headcount.** Keep [upstream aggregation](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/dashboard_places.py). In count mode, count every eligible placed card. In measure mode, include a placed card's numeric value only if no eligible placed descendant has a numeric value, even across locations. Zero is numeric. A missing value is not. Keep card counts separate from the summed measure. These are mapped values, not a reconciled workforce total. Explain the limitation in the guide.

| Synthetic hierarchy | Headcount shown across places |
| --- | --- |
| Parent 100, children 60 and 40, all located | 100 from the children |
| Parent 100, one located child with 60, the other missing a value or location | 60. Do not assign the other 40 to any location. |
| Parent 100, neither child has a usable value and location | 100 from the parent if it is located |

**AREA access rules.** Require `reports.ea_dashboard`. Use [AREA's module scope](../../../backend/app/services/card_read_scope.py) including subtypes and inherited grants for the map and subtree lookup. Match the [hierarchy picker](../../../backend/app/api/v1/cards.py) using only readable ancestors. Upstream's type-only in-memory check lacks the subtype and inherited candidates required by AREA. Resolve visibility in bulk. Never expose a hidden name through a stored widget path, marker, tooltip, sample or error. If a saved branch cannot be resolved safely for the reader, withhold that map result without falling back to the full hierarchy or changing the saved configuration. Keep active-card filters and reject ambiguous paths. When sizing by cost, apply section 7.2's cost authorization and AREA fiscal rules before deciding which descendants contribute, producing samples or counting cards.

**Acceptance.** Reuse the [map API tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/tests/api/test_dashboards_places.py), aggregation, gazetteer, packaging, editor and chart tests. Check all three examples, zero values, repeated cities, a hidden ancestor, inherited access, a restricted subtype, denied costs, identical names, unknown locations and no external network requests. Test the [full widget save](../../../frontend/src/features/dashboard/Dashboard.tsx) with a dashboard manager who cannot read the saved branch. Check that the dashboard response omits the private path, the map remains unavailable without issuing an unfiltered query, and moving another widget preserves the original filter on the server. Reopen as an authorized reader to confirm the same branch remains selected. Verify dashboard scrolling, panning and single-card navigation on the isolated stack. Use the unchanged upstream layout under the [visual review rule](#visual-review-for-the-sync).

### 8.1 Inventory Excel import and restricted references (approved)

**Already present.** [AREA #131](https://github.com/TommasoChi/turbo-ea/pull/131) already includes the inventory lookup from [upstream #1490](https://github.com/vincentmakes/turbo-ea/pull/1490). The [reference loader](../../../frontend/src/features/inventory/importReferenceCards.ts) and [import dialog](../../../frontend/src/features/inventory/ImportDialog.tsx) match upstream at the pinned revisions. Keep one implementation. Compare against all pages of readable active cards for the workbook's types, independently of grid filters, saved views and the first 10,000 rows. Fetch remaining explicit IDs, including archived references, and the required ancestor chain. A failed reference request must stop validation. This is a lookup by ID for updates, not an instruction to merge cards by name.

**Owner decision.** Block the entire workbook before any write if the backend explicitly withholds a supplied row `id` or `parent_id` for permissions. The [cards endpoint](../../../backend/app/api/v1/cards.py) returns `withheld_ids` for existing cards excluded by inventory permissions. The loader currently discards `withheld_ids`. In a synthetic workbook the [validator](../../../frontend/src/features/inventory/excelImport.ts) proposed creation in both cases. Keep [fetchCardsByIdsDetailed](../../../frontend/src/api/cardsByIds.ts) results for explicit references across all batches. Apply the distinction before constructing changes.

| Workbook reference | Required result |
| --- | --- |
| Readable ID outside the displayed grid | Compare against the actual card. Update only authorized differences, skip an unchanged row and retain type mismatch checks. |
| Valid row ID absent from both returned cards and `withheld_ids` | Keep the cross-instance warning and proposed creation with a new local ID, subject to normal checks and confirmation. |
| Explicit row `id` or `parent_id` withheld by the backend, even if a `parent_path` is present | Flag a blocking validation error on the affected sheet, row and column. Do not turn it into a create, silently detach it or choose another parent. Leave the entire workbook unapplied until corrected. |
| No row ID | Keep existing creation rules. |

**Limit of the current API.** Absence from both lists does not prove that the ID is new. The endpoint separately excludes types hidden in the metamodel (`CardType.is_hidden`), which need not appear in `withheld_ids`. Keep the existing warning for an unmatched ID and do not infer why it was omitted. The block covers explicit permission denials only. Keep the shared backend contract unchanged.

Use the existing validation report and a generic message that the reference cannot be used. Do not disclose hidden names, types, paths or additional IDs. After the denial check, keep current `parent_path` precedence, same-workbook parent references and archived-parent restrictions. Do not treat a hidden ancestor fetched only for path enrichment as an explicit row ID. Keep backend authorization on writes.

**Fork behaviour.** Preserve the [AREA #136](https://github.com/TommasoChi/turbo-ea/pull/136) stakeholder rules. An omitted role column leaves it unchanged. A genuinely empty cell clears that role. A cell containing even one unresolvable user warns and leaves the entire role unchanged. Preserve protected calculated and derived fields, subtype permissions and relation attributes.

**Acceptance.** Extend the [reference loader tests](../../../frontend/src/features/inventory/importReferenceCards.test.ts), validator and dialog tests. Exercise filtered and paginated matches, an unmatched ID versus a withheld one, an ID omitted by the hidden-type filter, a denied `parent_id` with and without a supplied path, cross-sheet references, mixed stakeholder resolution and failure on a later page. Assert that a blocked workbook issues no writes. Reuse the current error layout and verify it on synthetic data.

### 8.2 Manual calculation results (approved)

**Owner decision.** Keep AREA's [manual recalculation report](../../../frontend/src/features/admin/calculationRunReport.ts) and [admin screen](../../../frontend/src/features/admin/CalculationsAdmin.tsx). AREA already includes the outcome handling from [upstream #1489](https://github.com/vincentmakes/turbo-ea/pull/1489) as well as counts for fill-when-empty rules. Retain the disabled action and explanatory tooltip on inactive rows. A manual run processes the selected card type, not just the formula whose button was clicked.

**Why change the wording?** The [fill pass](../../../backend/app/services/calculation_fill.py) skips populated targets. The [ordinary pass](../../../backend/app/services/calculation_engine.py) skips fill rules. When only fill rules are active and all accessible targets are populated, the report can therefore contain processed cards, no evaluations and no fills. The same report can result when no calculation is active. The current banner infers inactivity from that report. State only what the result establishes.

| Manual run result | Approved feedback |
| --- | --- |
| No cards processed and no results or fills | Information. “No active cards were available to you for this calculation.” |
| Cards processed but no evaluations or fills | Warning. “No formula ran on the available cards. Check whether rules are active and whether any target fields need filling.” |
| Successful work, including a fill-only result | Success. Keep the processed card count, evaluation results and separate count of cards filled. Preserve the fill count in the copied report too. |
| At least one evaluation failed | Warning. Keep the failure count and available per-formula details, even if other calculations or fills succeeded. |
| Request failed without a report | Error. Never present this as an empty run or success. |

**Boundaries and acceptance.** Keep the [existing API](../../../backend/app/api/v1/calculations.py), `admin.metamodel` permission, effective card scope, fill and error handling, audit and nightly schedules. No extra query or schema change is needed. Section 8.2 changes feedback only. A manual formula outcome does not certify a full Data Quality rescore. Section 8.3 covers the separate correction for ordinary formula writes. Update the existing localized banner strings, [manual](../../../docs/admin/calculations.md), [outcome tests](../../../frontend/src/features/admin/CalculationsAdmin.test.tsx) and [page tests](../../../frontend/src/features/admin/CalculationsAdmin.page.test.tsx). Exercise both reasons for an empty evaluation list, a restricted reader, fill-only success, mixed results and request failure. Check the existing banner and tooltip with synthetic fixtures. No layout change.

### 8.3 Data Quality recalculation (approved)

**Why this matters.** A visible calculated field with positive weight contributes to completeness even when it is read-only. With ten equally weighted fields, no missing mandatory fields and all other weights at zero, filling the eighth field moves the score from 70% to 80%. Clearing it reverses the change. Zero counts as a value.

**Current behaviour.** The [manual action](../../../backend/app/api/v1/calculations.py) runs two passes. The [fill pass](../../../backend/app/services/calculation_fill.py) scores the cards it recalculates. The [ordinary pass](../../../backend/app/services/calculation_engine.py) can change another field or process a card skipped by the fill pass. It records `wrote` per result and commits without refreshing the stored score. This gap already exists in AREA. Upstream #1489 concerns the run report.

| Event | Scope to retain in the sync |
| --- | --- |
| [Card creation or edit](../../../backend/app/services/card_write_service.py) | Score the card after its calculations. Keep targeted updates for changes to relations, tags and stakeholders. |
| [Scoring configuration change](../../../backend/app/api/v1/metamodel.py) | Rescore active cards of the affected type when scoring inputs change. Changing only the threshold for approval does not change the score. |
| Scheduled maintenance | Keep [daily formulas](../../../backend/app/services/calculation_daily_sweep.py) limited to eligible cards and rules. Apply the [lifecycle changes and one-time upgrade rescore](#24-mandatory-relations-over-time-approved). |
| Workspace Transfer | Keep the [full, selective and preview rules](#31-workspace-transfer-and-instance-settings-approved) independent of startup markers. |

**Owner decision.** During a manual run, collect each card ID once if any ordinary formula reports `wrote=true`, including a cleared value. After all ordinary calculations, flush their changes and use the existing [batch scorer](../../../backend/app/services/data_quality.py) on those IDs inside derived maintenance, before the engine commits. Skip this step when the set is empty. A card already scored during filling needs a second score only if the ordinary pass changes it. Preserve the active-card and permission filters, evaluation order, report and audit behaviour. Keep genuine fill edits. Score maintenance alone must leave modification dates and approval status unchanged.

**Acceptance.** Cover an ordinary-only change, fill followed by another change, several writes on one card, a cleared field, zero, unchanged results, a restricted card and mixed successes and errors. Check the stored score against the final field values. A scoring failure rolls back the calculation transaction. No extra full-type scan, per-card score query, scheduled job or API change.

### 8.4 Inventory column widths and clipped text (approved)

**Owner decision.** Adopt the Inventory changes in [upstream #1516](https://github.com/vincentmakes/turbo-ea/pull/1516). AREA currently restores widths from a grid snapshot. After the first drag a rebuild can silently restore default widths. Reuse [columnWidths](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/grid/columnWidths.ts) and [useColumnWidths](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/grid/useColumnWidths.ts), shared with section 5.2.

| Action | Expected result |
| --- | --- |
| Resize a column by dragging, keyboard or double-click | Store the completed width by column ID in the `columnWidths` property of the existing `turboea_inventory` local storage entry. Ignore automatic layout changes and grid-internal columns. Columns without custom widths keep their default sizing, including flex. |
| Change card type, toggle a column, edit the grid, reorder, freeze or reload | Reapply widths when the same columns return. The same ID shares its width across types in this browser profile and origin. There is no separate per-account or per-type store. |
| Open an existing layout or a saved view | Read valid explicit widths from legacy snapshots when the local width map is absent. Ignore invalid, flex-derived and default widths. A view, including one opened by link, updates local preferences only for its custom widths. For example, an Owner width of 180 px replaces 300 px while Reference stays at 250 px if the view specifies no width for it. |
| Save a view | Include only custom widths in the existing [bookmark layout](../../../backend/app/models/bookmark.py). Resizing alone makes no server write. No schema migration. |
| Reset widths | Clear custom widths and pending widths from the applied view. Preserve column selection, order, frozen columns, filters and sorting. Reset columns changes visibility independently. Neither action edits the saved view. |
| Hover over clipped text | Show the full permitted text for names, aliases, paths, parents, descriptions and supported text or link fields. Preserve links, loading hints and existing keyboard actions. |

**Merge safeguards.** In [InventoryPage](../../../frontend/src/features/inventory/InventoryPage.tsx), retain both `gridColumnWidths` and `canEditCostsGlobally` in the column dependencies. Keep AREA's card logos, cost and stakeholder permissions and relation orientation alongside upstream approval handling. Preserve relation column ID migration and discard obsolete `via:` widths when their query steps are removed. A width or a tooltip cannot expose a restricted column or value. In [InventoryFilterSidebar](../../../frontend/src/features/inventory/InventoryFilterSidebar.tsx) keep AREA's lifecycle-stage filters and user labels alongside upstream chip styling and reset controls on desktop and mobile.

**Guidance.** During the sync align [UI_GUIDELINES.md](../../../frontend/UI_GUIDELINES.md) with the upstream width rule. The grid snapshot restores sorting only. Read old snapshot widths for migration and use the explicit width preference thereafter. Preserve AREA-specific guidance.

**Acceptance.** Port [InventoryWidthPersistence tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/inventory/InventoryWidthPersistence.test.tsx) and shared width and truncation tests. Exercise old and new views, restricted users, both resets, card-type changes, query steps and the AREA controls above. Check the inherited UI with synthetic data under [visual review](#visual-review-for-the-sync).

### 9 Shared tables and appearance (approved)

**Owner decision.** Adopt [upstream #1516](https://github.com/vincentmakes/turbo-ea/pull/1516) for the ten core AG Grid tables and [#1523](https://github.com/vincentmakes/turbo-ea/pull/1523) for contrast in both themes. Reuse the controls and colour helpers. Preserve AREA actions, permissions, filters and stored business values.

| Surface | Integration and checks |
| --- | --- |
| Inventory and PPM risks | Follow sections 8.4 and 5.2, including the hidden Actions column for read-only access. |
| Users and architecture decisions | Carry over legacy widths in the decision grid. Use the actual grid column ID for new user-grid widths. Keep nullable or withheld email addresses hidden where required and preserve decision permissions. |
| Risk register, compliance and custom EOL products | Preserve widths through sorting, column changes and saves. Keep AREA's owner search and both sets of sidebar tests. |
| Security log, audit changes and resources | Preserve the chosen sort across grid rebuilds, filters and paging. Keep the existing default order when no user sort applies. |
| Extensions | Under [section 4.1](#41-extension-sdk-compatibility-and-migration-approved), expose the upstream width and truncated-text helpers via `loadAgGrid()` and expose `ColumnsResetMenu` through the UI host. Test the existing extensions. Each extension must opt into width persistence in its own grid. |

- **Shared behaviour.** Keep each grid's own browser preferences. Apply widths before freezing and ordering. Reset widths and reset column selection independently. On hover, show only permitted text that is actually clipped and clear stale titles when a cell is reused. Keep the [upstream wiring check](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/components/grid/useColumnWidths.sourceScan.test.ts) for all ten grids. The same change does not add resizing to ordinary HTML tables.
- **Colour and controls.** Use the [theme palette](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/theme/index.ts), readable text helpers and [theme-specific heat scales](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/reports/heatScale.ts). Preserve heat thresholds, stored colours and ArchiMate notation. In the [diagram gallery](../../../frontend/src/features/diagrams/DiagramsPage.tsx) apply the themed background to AREA's menu and favourite controls. Keep `renderCardMenu` and its `native_access === "filtered"` guard. Do not restore an unconditional menu.
- **Guidance and acceptance.** During integration, reconcile [UI guidelines](../../../frontend/UI_GUIDELINES.md), [grid rules](../../../.claude/rules/frontend-grids.md) and [frontend patterns](../../../.claude/rules/frontend-patterns.md) under the protected-file procedure. Keep AREA's native dependency view and free-text link rules. Run the upstream tests with AREA's permission and search cases. On the isolated stack check keyboard focus, clipping, reset and reload. Check the process and capability maps, card avatars, status chips, EOL figures, dependency labels and diagram controls in both themes. Follow the upstream contrast targets of 4.5:1 for normal text and 3:1 for large text and meaningful graphics. Use [visual review](#visual-review-for-the-sync) for the inherited UI.

### 10 Process flows and EA Delivery (approved)

#### 10.1 BPMN links

Adopt [#1531](https://github.com/vincentmakes/turbo-ea/pull/1531). Reuse the [link renderer](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/bpm/linkDots.ts). A step linked to two organizations and one data object shows two dots, one per [linked card type](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/bpm/calledProcess.ts). Use the existing colours and authorized link data.

| View | Links to show |
| --- | --- |
| Published flow and its full-size viewer | Current published links. |
| Draft or pending revision, inline or full-size | That revision's draft elements only. During loading or on failure, never substitute published links or another draft. |
| Archived or withdrawn revision | No dots. No historical links are reconstructed from current records. |
| Print or PDF of the published flow | Draw dots above the flow lines in the exported SVG. Only show a legend for the kinds drawn. Keep printing available if drawing fails. Omit the legend on thumbnail fallback. |

Keep AREA's [Process Flow tab](../../../frontend/src/features/bpm/ProcessFlowTab.tsx), sticky header and `process.flow.actions` slot with the published version ID. Preserve approval and portal access rules. Port viewer, branch, print and link-dot tests. Exercise delayed loads, revision changes, a missing element, a failed print export and a flow without links.

#### 10.2 Statement of Architecture Work

Adopt [#1500](https://github.com/vincentmakes/turbo-ea/pull/1500). Keep the deliverable rows mounted when the menu opens so it stays beside its button. Add Duplicate for SoAW only. Preserve the [AREA editor route](../../../frontend/src/App.tsx) and existing diagram and decision actions.

- Require `soaw.manage` in the [API](../../../backend/app/api/v1/soaw.py) before lookup and show the action only to managers. Retain the fork's ID validation. Accept a source in any status. Use `POST /soaw/{soaw_id}/duplicate` and open the returned draft in the editor after a successful 201 response.
- Reuse the [upstream copy service](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/soaw_service.py). Copy the initiative reference, document information and independent section content. Keep picture references using the collaboration copy path. Append ` (copy)` within the 500-character limit. Start at revision 1 without a parent, inherited history, signatures, signatories or review outcome. Record the copying user in the new timeline. Leave the source untouched.
- Verify menu anchoring, no access for view-only users, invalid or missing IDs, long names, existing and missing picture references, failure handling and editing the copy independently. Use the [API](../../../backend/tests/api/test_soaw.py) and [service](../../../backend/tests/services/test_soaw_service.py) tests with upstream additions and both EA Delivery UI test surfaces. Check sections 10.1 and 10.2 under the agreed visual review procedure.

### 11 Extension marketplace (approved)

**Already present in AREA.** At the pinned revisions, the [purchase screen](../../../frontend/src/features/admin/ExtensionsAdmin.tsx), [eligibility rules](../../../frontend/src/features/admin/extensions/storeActionRules.ts), error handling and [purchase tests](../../../frontend/src/features/admin/ExtensionsAdmin.purchase.test.tsx) already match [#1492](https://github.com/vincentmakes/turbo-ea/pull/1492) and [#1493](https://github.com/vincentmakes/turbo-ea/pull/1493). Keep the existing implementation and tests once. Preserve AREA's [MCP manifest endpoint](../../../backend/app/api/v1/extensions.py) and the separate installed-state checks from section 3.2.

| Entitlement for a paid item with a payment link | Behaviour to preserve |
| --- | --- |
| Unlicensed or trial | Offer Buy unless the same item is being claimed. |
| Directly issued, active with an end date and no subscription | Offer Buy before expiry. |
| Grace period or expired | Offer Buy unless automatic renewal is active. |
| Active perpetual licence, renewing subscription or active subscription cancelled at period end | No second purchase. Manage an existing subscription where applicable. |

Retain `admin.manage_extensions` for claims. If replacing a licence would drop entitlements, show the affected items and wait for confirmation before retrying. Cancellation preserves the current licence. Resume a pending install or upload application only after a successful claim. Use mocked purchases to verify refusal, cancellation, confirmation, duplicate-click protection and service-only purchases. These actions have no effect on the business licence inventory, quantities or cost reports. No live purchase or extension migration belongs to this check.

### 12 Operations and project guidance (approved)

#### 12.1 Images and packaging

- Adopt `alpine/git:v2.56.1` for the Draw.io build stage ([#1524](https://github.com/vincentmakes/turbo-ea/pull/1524)) and `nginx:1.30.9-alpine` for both frontend and edge stages ([#1529](https://github.com/vincentmakes/turbo-ea/pull/1529)) in the [Dockerfile](../../../Dockerfile). Keep AREA image names, routing, ports, TLS options and [publication checks](../../../.github/workflows/docker-publish.yml). Promote only the scanned and signature-verified digest.
- Include `THIRD-PARTY-NOTICES.md` in the build context and both application images. Merge [package data](../../../backend/pyproject.toml) additively. Include the incoming `data/*.gz` city data alongside existing JSON and pack files, `app.services.archimate` JSON and `viewpoint_examples/*.xml`. Keep AREA's existing `opentelemetry-api>=1.44.0,<1.46` constraint once. Verify the built package can load both city data and native ArchiMate examples.
- Test builds only in isolation. Keep [development isolation](../../../dev/compose.py), the external PostgreSQL Helm contract and the single backend replica. No local release is authorized. A separate authorized release uses [the release script](../../../scripts/release-local.py) from main, the dedicated configuration and a verified pre-build backup. Preserve the local MCP-only profile with AI off. Never use that installation for checks or screenshots.

#### 12.2 MCP and deployment parity

Apply [section 6.2](#62-reading-files-through-mcp-approved) across server defaults, [Compose](../../../docker-compose.yml), [environment examples](../../../.env.example), [Helm values](../../../charts/turbo-ea/values.yaml), schema, deployment template and documentation. Upstream enables file content by default. AREA must default to `false` even when no value is supplied. Preserve explicit opt-in, metadata access under existing permissions and the independent upload setting.

- Adopt the upstream MCP memory ceiling of `768M` for Compose and `768Mi` for Helm, keeping the Helm memory request at `128Mi` and preserving configured overrides. This is a limit, not a reservation. The optional reading worker has its own 512 MiB address-space cap. Keep extraction dependencies in the MCP package.
- Verify rendered defaults, explicit false and opt-in configurations, including the limits of 50,000 characters per call and 3,145,728 image bytes. Test Helm lint, schema validation and rendered manifests with MCP on and off, and inspect Compose configuration with isolated synthetic values. Confirm existing authentication and extension tools still work. Do not change any running instance.

#### 12.3 Fork contribution rules and assistant guidance

- Keep the fork [contribution process](../../../CONTRIBUTING.md) and [PR template](../../../.github/pull_request_template.md). The introduction forms and external survey in [#1496](https://github.com/vincentmakes/turbo-ea/pull/1496) and automatic PR closure wording in [#1498](https://github.com/vincentmakes/turbo-ea/pull/1498) describe upstream's own community. Omit those forms, redirects and policy changes from the fork. Do not add a closure workflow. Preserve existing issue and discussion guidance for AREA.
- Reconcile the incoming colour guidance in both `AGENTS.md` and `CLAUDE.md` and verify byte parity. Preserve worktree, isolation, local Trail, monitoring, agent roles and review instructions. Reconcile all affected topic rules with the approved decisions, including MCP authentication and disabled content, diagram history, SDK versions, grids and deployment. Use the existing protected-file approval process before edits. Check for duplicate or superseded learnings and retain the fork's decisions.

#### 12.4 Documentation and release checks

- Preserve the fork's release history and use its release procedure for a product change. Keep upstream records traceable without downgrading the fork version. Update API documentation, configuration examples, translated UI and the ten manual languages together. Keep the approved standalone screenshot and guide checks on isolated fixtures.
- In the [screenshot registry](../../../scripts/screenshots/pages.ts) retain AREA's `100_value_chain` alongside `99c_diagram_version_history`. Adapt `13d_dependencies_archimate` to explicitly select the imported ArchiMate 4 presentation in the three-mode selector. Keep native 3.2 coverage separate. Check stable IDs and localized filenames, visible controls, dark and light themes where applicable, synthetic data and guide links. Run [the manual checks](../../../scripts/docs/docker-docs.sh) before release.
- At planning time refresh the merge simulation if either baseline moves. Cover clean textual merges as well as conflict resolutions. Include tests for package contents, effective deployment settings, fork-only permissions and routes, the separate migration collisions below and documentation parity.

**Review boundary.** Sections 10 through 12 are approved for the sync. They authorize no release, purchase, protected-file edit or change to a running installation. The [portfolio role](#approval-identifiers) and [initial bulk statuses](#23-status-actions-and-organization-exception-approved) are confirmed. The [separate role save](#separate-stakeholder-role-saves) is confirmed.

### Migration collisions to resolve

Preserve the fork's applied revisions. Map each incoming migration to the verified AREA chain and update its dependencies and tests. Do not assign new numbers until the head is checked again. The verified fork head at review is 225.

| Upstream revision | Existing AREA revision | Incoming change |
| --- | --- | --- |
| 186 | Bookmark queries | ArchiMate defaults, adapted to the approved versioned model |
| 187 | Decision register | Approval policy per card type |
| 188 | Decision references per revision | Draw.io version history |
| 189 | Document collaboration | PPM external references, approved in section 5.1. Assign a new revision in AREA. |

## Owner decisions and approaches

For the admin layout, the owner selected a single ArchiMate section with a **3.2 / 4.0** selector in each relevant metamodel form, consistent with the earlier [version mockups](2026-12-14-archimate-versions-design-assets/index.html). Two side-by-side panels would duplicate controls. A single shared mapping would silently impose the wrong shape or relationship on one version. For example, the fork maps Application to Interface as Association, while upstream defaults to Flow.

Use AREA for **3.2** and upstream for **4.0**, with independent values and no automatic translation between them. Keep AREA's richer Access modes including CRUD in both profiles. Mapping by subtype in this sync applies to card shapes only. For relationships, AM-10 and AM-11 defer mapping by endpoint subtype and individual record. Existing record-level CRUD and Flow attributes still drive rendering. Preserve existing native Sync. Adopt Draw.io history now and record native history for a separate PR.

**Mockups requested** · The owner confirmed the existing selector design. [Interactive relation, type, dependency and history examples](2026-12-15-upstream-sync-design-assets/archimate-mapping.html) illustrate this proposal with fictitious data. [Capability matrix and deferred features](2026-12-15-upstream-sync-design-assets/archimate-to-be.md). The new mockup supersedes the older unavailable 4.0 state only where this spec enables Draw.io mapping. The old native Studio restrictions remain.

## Architecture decision approved on 2026-12-15

**One versioned mapping store, independent contracts.** Keep the approved AREA catalogue and mapping keys for inventory associations. The same card type or relation type can have different mappings in 3.2 and 4.0 without duplicating inventory objects. Each profile has its own payload fields and validation. A shared metamodel request can carry both sets of edits in one transaction under [section 1.4.9](#149-one-save-for-independent-mapping-drafts-approved). The storage decision covers inventory mappings and leaves the future native 4.0 model and exchange schema open.

- Keep every existing 3.2 association, default, explicitly cleared preference, viewpoint and diagram intact. Scope uniqueness and preferred shapes by version, including the all-subtypes case.
- Load the upstream 4.0 elements and default mappings into this model for Draw.io and Dependencies. The model accommodates multiple associations per version. The 4.0 picker initially exposes one effective choice per scope. The native Studio 4.0 editor remains unavailable.
- Use one versioned relation mapping per inventory relation type and version, holding relationship, Access mode (including CRUD) and reversal. Preserve canonical 3.2 Access endpoints. Keep the API field names and behavior of each profile as defined in section 1.3.
- Adapt upstream migration 186 to the fork's migration chain (head 225 at analysis time). Preserve 3.2 data first, seed 4.0 independently and verify existing installations and clean installs before retiring legacy fields. Do not copy 3.2 preferences into 4.0 or silently convert drawings.

### Keys and migration strategy approved by the owner

Preserve every existing UUID primary key. Version catalogue entries and mappings while keeping a single inventory card, card type or relation type. A catalogue key may recur across releases. A lookup must identify exactly one release.

| Table | Integrity rule |
| --- | --- |
| `enterprise_objects`, `archimate_viewpoints` | Each catalogue has a unique pair `(archimate_version, key)`. |
| `enterprise_object_card_mappings` | Reference the Enterprise Object by the composite foreign key `(archimate_version, enterprise_object_key)`. Keep the existing card type reference. Allow multiple distinct objects per version, type and subtype, with at most one preferred shape in each scope. Treat a null subtype as one all-subtypes scope for both uniqueness checks (`NULLS NOT DISTINCT`). |
| `archimate_viewpoint_objects` | Use the same version column in the two composite foreign keys to viewpoint and Enterprise Object. Include version in the unique association. This prevents a viewpoint from selecting an object of another release. |
| `archimate_viewpoint_examples`, `archimate_viewpoint_tab_cards` | Reference `(archimate_version, viewpoint_key)` and include version in the tab association's uniqueness rule. |
| `diagrams` | Reuse the version column from migration 225 for the composite viewpoint reference. Keep native diagrams on 3.2 and preserve diagrams without a viewpoint. Require a null native viewpoint and version for non-native diagrams. Keep the Draw.io profile separate. |
| New `archimate_relation_mappings` | Use a UUID primary key, a foreign key to `relation_types.id` and a unique pair `(relation_type_id, archimate_version)`. Store relationship, Access mode and inversion together. CRUD flags stay on each inventory relation. |

### Upgrade and recovery

1. **Prepare.** Adapt upstream's ArchiMate migration to follow the verified fork head (225 at analysis time). Revision 186 already belongs to bookmark queries in AREA. Rehearse a clean install, an upgrade with representative synthetic data and recovery in isolation. For deployment, pause writers including background jobs and verify a fresh restorable backup before changing the schema.
2. **Preserve 3.2.** Add version fields where missing and populate existing catalogue and mapping rows as 3.2. Copy the relationship settings from `relation_types` into the versioned table. Preserve cleared choices and dormant Access inversions. Leave existing diagram IDs, links and XML untouched. Stop on duplicate logical keys or broken foreign keys. A stored subtype key can outlive its subtype definition. Preserve that historical mapping without creating a subtype or making it selectable. Section 1.4.11 protects existing local definitions during import.
3. **Switch constraints and readers.** Validate the new unique keys and composite foreign keys before dropping the old references and then global key uniqueness. Require a version on catalogue and mapping rows. Switch all readers and writers to the shared versioned store before loading 4.0. Keep old processes stopped. Bind each API and its consumers to the matching version, including MCP. Keep the existing AREA 3.2 interface available when its storage changes. Retained database columns have no independent read or write path.
4. **Initialize 4.0.** Load the upstream catalogue and apply the eligible defaults in the [metamodel defaults](#1-configure-the-metamodel-once-per-profile) once. Preserve overrides, explicit blanks and extension ownership on repeat runs. Never infer 4.0 preferences from 3.2.
5. **Verify before reopening writes.** Compare all original UUIDs, associations, defaults, viewpoints, Access modes, inversion flags and diagram contents with the baseline. Test duplicate keys across releases, rejection of duplicate keys within a release, cross-version links and competing defaults. Check that historical subtype keys survive unchanged and that every foreign key resolves. Compare clean and upgraded installations for built-ins eligible for the same defaults.
6. **Recover or retire.** On failure before reopening, roll back the transaction or restore the verified backup and matching application. After writes resume, preserve subsequent changes through a corrective migration or explicit reconciliation before restoring. Remove obsolete columns in a later release after compatibility checks pass.

### 1.3 Separate API contracts (option A, owner decision)

This decision supersedes the earlier proposal to standardize all clients on upstream fields. Keep AREA 3.2 and upstream 4.0 contracts separate throughout this sync. Keep existing clients on their own request and response formats. A shared inventory record or admin form does not imply a common ArchiMate payload.

| Concern | AREA 3.2 | ArchiMate 4.0 notation for Draw.io |
| --- | --- | --- |
| Types and subtypes | Keep Enterprise Object associations, eligible choices, explicit preferences, resolution status and `archimate_shape_choice`. | Use upstream `archimate_element` for the type and optional subtype override. |
| Relationships | Preserve `archimate_type`, `archimate_reversed` and `archimate_access`, including CRUD and the 3.2 Access exception. | Preserve upstream `archimate_relationship` and `archimate_inverse`. Use `archimate_access_mode` for 4.0 fixed Access modes and CRUD. Keep `archimate_access` exclusive to 3.2. Validate each independently. |
| Validation | Keep the current native 3.2 taxonomy, relationship matrix, viewpoints, Exchange XML handling and Studio Sync. | Validate supported identifiers against the pinned upstream Draw.io catalogue. This checks notation choices only. It establishes no native model or XML conformance. |
| Clients | Existing AREA frontend, MCP and extension consumers retain their 3.2 behavior. | Keep 4.0-specific data and client handling separate. Never translate a 3.2 selection into a 4.0 default. |

**Source and limits.** Derive the 4.0 display vocabulary and behavior for Dependencies and Draw.io from [upstream's catalogue](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/archimate.py) and its pinned Draw.io 32.7.10 library. Keep those validators separate from [AREA's native package](../../../backend/app/services/archimate/). Avoid the Python name collision between that package and upstream's `archimate.py`. Describe this capability as ArchiMate 4.0 notation for Draw.io. Do not infer an XSD, a complete metamodel, allowed relationship pairs or native import and export behavior from shapes.

**4.0 Access values.** For upstream relationship `access`, use exactly `Access`, `Read`, `Write`, `ReadWrite` or `crud` for `archimate_access_mode` in REST, MCP reads and non-empty transfer cells. The UI label CRUD corresponds to `crud`. Selecting Access without a mode starts at generic `Access`. Omitting the mode on an existing Access PATCH preserves it. A transition away from Access clears it to null. A blank cell on an Access row selects generic Access under the transfer rules. Validate each profile independently and cover these cases in all three contracts.

**Independent writes.** Preserve existing endpoint behavior for each client. An omitted mapping setting leaves stored data unchanged in a metamodel edit. A clear applies only to its own profile and scope. Reject ambiguous input instead of guessing the version. Editing a shared type, replacing a subtype list or saving a relationship through one contract must preserve the other profile's mapping. The parent form commits its fields and both edited mapping drafts in one transaction. A pending stakeholder role is [handled separately](#separate-stakeholder-role-saves). Validate each draft independently and check permissions, extension ownership, stale edits and audit records. Never rely on two successive client saves for atomicity.

**MCP and extensions.** Preserve the existing `get_archimate_mapping()` 3.2 response, including all eligible associations and subtype sets. Keep the MCP response keys `reversed` and `access`, populated from `archimate_reversed` and `archimate_access` in REST. Document that `reversed` reports the stored flag. For 3.2 Access, consumers must ignore it even if true. Keep explicit 4.0 mapping reads separate from the 3.2 payload. Native creation, update, validation and viewpoints remain 3.2 only. Adapt [upstream's Draw.io update tests](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/mcp-server/tests/test_write_tools_v2.py) and preserve the stored notation, profile and unrelated settings when MCP replaces XML. Keep extension-owned contributions, authorized diagram operations and stored-version checks intact. Check What-if, Organization and SWOT before replacing SDK interfaces.

**Future native 4.0.** The owner will supply the XSDs for the native implementation. Use them with the relevant specification to design and test the native model, exchange format and validation rules. Reassess API unification only after that implementation is available and tested. No automatic conversion or commitment to converge the two contracts.

**Administrative writes.** See [one Save for independent mapping drafts](#149-one-save-for-independent-mapping-drafts-approved). This operation configures the metamodel only.

## 1. Configure the metamodel once per profile

An administrator with `admin.metamodel` opens a new or existing card type, subtype or relation type. In the ArchiMate section, the selector changes only that section. The ordinary form fields remain in place. These choices belong to the type and subtype, never to an individual inventory card.

- Start at 3.2 when available. Keep both drafts while switching. One Save validates and applies all changed mappings with the parent form, or none. Cancel discards both drafts. On errors, focus the first invalid profile and field, keep both drafts and explain the issue. If data changed elsewhere, refuse a silent overwrite and offer reload. Read-only viewers cannot change either profile.
- Never overwrite 3.2 settings during upgrade. Preserve explicit blanks, alternative mappings and user preferences. Initialize missing 4 values for eligible built-ins following [upstream defaults](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/alembic/versions/186_archimate_mapping.py). Preserve custom values. The one additional default applies to an unmapped self-relation whose key ends in `Successor`, even on a custom type. Assign Triggering with inversion on during initial 4.0 backfill or when Supports Lineage first creates the relation type. Do not reapply the default on unhide, repeated migration, explicit clearing or legacy import. Never overwrite an existing mapping. Exclude extension-owned entries, including subtypes carrying an extension stamp, before applying defaults or this exception. For example, Data Object may use Business Object in 3.2 and Data Object in 4.
- **3.2 shapes** use the current Enterprise Object links. Card Types and Card Mapping edit the same preference. Use the exact subtype scope first, then the type only when the scope is absent. Choose a sole eligible shape automatically. Several require an administrator preference. An ambiguous or ineligible scope remains visible with its reason and cannot silently fall back. Clearing the preference preserves associations.
- **4.0 shapes** follow the upstream picker, with a single element per type and optional override per subtype. Clearing the override restores type inheritance. An unmapped card retains its standard appearance. The picker reads the shared catalogue’s 4.0 entries. No native 4.0 viewpoint or drawing is created.
- **Colour** follows the [card type palette rules](#1410-card-type-colours-and-concurrent-edits-approved). Switching the mapping profile never recolours the inventory.

### 1.4.1 One selector and two separate element pickers (approved)

For both creation and editing of card types and subtypes, keep the [version selector in the approved mockup](2026-12-15-upstream-sync-design-assets/archimate-mapping.html). It chooses the configuration being edited. It never converts an existing diagram.

- **3.2** keeps the [AREA shape field](../../../frontend/src/features/admin/metamodel/ArchimateShapeField.tsx), its Enterprise Object choices, eligibility checks, preferred shape and native previews.
- **4.0** replaces the pending-catalogue message in these forms with the [upstream Draw.io picker](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/admin/metamodel/ArchimateElementPicker.tsx) and its generated previews. Keep its own catalogue, unknown-ID display, subtype inheritance and API fields.
- Keep the two implementations and their icons in distinct modules. Both branches use the names `ArchimateElementPicker` and `ArchimateElementIcon`. Preserve both implementations when resolving those file conflicts. Keep both drafts in the containing form so changing profiles neither discards edits nor triggers a save. Preserve existing discard safeguards when leaving the form.

### 1.4.2 Relationship and inversion controls (approved)

Use the same profile selector when creating or editing a relation type. Keep two independent panels, drafts and API contracts. Switching panels preserves both drafts and the inventory endpoints and verbs. Save and Cancel follow the parent form rules in the [metamodel form](#1-configure-the-metamodel-once-per-profile).

| Panel | Controls and behaviour |
| --- | --- |
| AREA 3.2 | Keep the AREA relationship picker, fixed Access modes and CRUD. Add a live direction preview. For Access, show inversion off and disabled, explain the canonical endpoints and keep any dormant stored flag inactive. |
| Draw.io 4.0 | Reuse [upstream ArchimateRelationshipControls](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/admin/metamodel/RelationTypesPanel.tsx#L127) with its own relationship list, inverse switch and text preview. Extend Access with fixed modes and CRUD. Apply the 4.0 rules in the [direction rules](#2-configure-a-relationship-and-read-its-direction), including explicit Flow direction. |

**Preview.** Name the effective source and target after applying the selected profile's inversion rule. Show Access arrowheads and explain the operation in text. For example, when an application reads a data object, the read arrow points towards the application. The application remains the reader. A CRUD preview must identify simulated flags separately from the flags on a saved relation. Follow the [direction rules](#2-configure-a-relationship-and-read-its-direction) for rendering and saving.

**4.0 contextual help.** For Application Component and Data Object, explain that Assignment can identify the authoritative repository while Access describes reading or writing. Keep the existing Access default for `relAppToDataObj`. Never infer ownership from a CRUD flag, change the mapping automatically or treat a mapping as a record-level declaration. See [future native modelling work](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#native-40-relationship-modelling) and the [reference index](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#modelling-references).

### 1.4.3 Personal notation for Dependencies (approved)

Extend the existing [LdvNotationSelect](../../../frontend/src/features/reports/LdvNotationSelect.tsx) in both the Dependencies report and the card's Dependencies section. Use one [AREA preference](../../../frontend/src/features/reports/ldvDisplaySettings.ts) per signed-in user in the current browser. Both surfaces read and update that same preference.

| Choice | Stored preference | Display |
| --- | --- | --- |
| Standard | `standard` | Existing AREA card and line styles. Default for new users. |
| ArchiMate 3.2 | `archimate-3.2` | AREA shapes and relationship rules. |
| ArchiMate 4.0 | `archimate-4.0` | Upstream Draw.io notation using the 4.0 mappings. |

Read the old personal `archimate` value in `tea.ldv.notation.v1:<userId>` as 3.2. Write the explicit values above on selection. Ignore the unscoped upstream `notation` field in `tea.ldv.display.v3` while retaining unrelated display settings. Never take a preference from a different account or a saved report. Missing or unknown preferences fall back to Standard.

These values belong to the view only. Switching does not rewrite a saved diagram, convert XML or change metamodel mappings. In particular, the legacy unversioned `archimate` notation **inside an upstream Draw.io drawing** still means 4.0 as described in [saved drawings](#4-reopen-synchronize-and-restore). Apply the module and permission rules for [Dependencies](#3-view-dependencies-and-create-a-drawing). A temporary fallback must preserve the user's preferred notation.

### 1.4.4 One dependency graph with three renderings (approved)

The report and the card use one [layered dependency view](../../../frontend/src/features/reports/LayeredDependencyView.tsx). Apply access, date, lifecycle and user filters to the underlying records before summarizing or drawing them. Keep one graph and layout, with separate rendering rules. Switching modes preserves the visible inventory, filters, viewport, dragged positions and bends. Anchor lines to the visible node outlines.

| View | Nodes | Relationship lines in detail mode |
| --- | --- | --- |
| Standard | AREA's usual inventory cards, with their configured labels, icons and colours. | Use the existing summary of one line per card pair and relation type. Keep the underlying records available. |
| ArchiMate 3.2 | AREA native shapes, glyphs and Enterprise Object preferences. | Keep one line per visible record. Apply AREA's 3.2 relationship matrix, direction rules and Access modes. |
| ArchiMate 4.0 | Use [upstream shapes](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/reports/ArchimateNodeShape.tsx) and colours for this sync. | Keep one line per visible record. Use [upstream markers and direction rules](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/reports/ldvArchimateEdges.ts) with the approved Access and CRUD extensions in the [direction rules](#2-configure-a-relationship-and-read-its-direction). |

In both ArchiMate views preserve record IDs, attributes and direction, including parallel and opposing relationships. Keep lifecycle styling and expose the verb, description and relevant flow or Access information in accessible tooltips. If an eligible card or line cannot be drawn in the selected notation, keep it visible in Standard style and explain why. Never guess a shape from the other profile, validate 4.0 against the 3.2 matrix or expose an excluded record. Aggregated connectors represent groups and counts only.

Standard here means the inventory view. Creating a Draw.io Standard drawing is a separate, explicit export action. The 4.0 rendering and interpretation adopted from upstream are provisional. Review both under [AM-09](#future-epics-and-follow-up-decisions) before relying on them for native 4.0 modelling.

### 1.4.5 Create a diagram from Dependencies (approved)

Keep the two AREA toolbar actions on the report and card. Add the [upstream notation menu](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/reports/LayeredDependencyView.tsx#L2373) to the Draw.io action. Keep the existing Studio 3.2 viewpoint and review dialog. The combined destination list in the mockup illustrates the choices across both actions.

| Current view | Draw.io action | Studio action |
| --- | --- | --- |
| Standard, detailed | Preselect Standard. | Review in Studio 3.2. |
| ArchiMate 3.2, detailed | Require an explicit choice between Standard and ArchiMate 4.0. | Review in Studio 3.2. |
| ArchiMate 4.0, detailed | Preselect ArchiMate 4.0. | Recompute the 3.2 mapping before review. |
| Aggregated, any notation | Keep the same notation choices and require confirmation before exporting the groups and counts. | Disable creation and explain how to return to detail. |

**Draw.io export.** Keep AREA's [export inputs](../../../frontend/src/features/reports/ldvDiagramExport.ts) for cards, relationships, layers, groups, connectors and freeforms. Apply upstream's 4.0 shapes and line markers only to eligible inputs when requested. Preserve proposed cards as freeforms without inventory IDs, even when no inventory card is present. Pass the selected notation, XML, label settings and actual linked card IDs through the existing save path.

**Embedded and managed diagrams.** Preserve [AREA's creation callback](../../../frontend/src/features/reports/LayeredDependencyView.tsx) and [extension integration](../../../frontend/src/lib/extensionHost.tsx). If a managed diagram already exists, open it. Otherwise call the supplied `onCreateDiagram` once when present. Use the ordinary create API only when no callback is supplied. A failed callback must never trigger a second creation through the API. Keep permission checks separate for each destination.

### 1.4.6 Change notation in an existing Draw.io drawing (approved)

Adopt [upstream's notation action](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/frontend/src/features/diagrams/DiagramEditor.tsx#L3706) for Draw.io Standard and ArchiMate 4.0 only. Confirm a switch in either direction or an explicit reapplication of current mappings. Cancel leaves the drawing untouched. Undo must restore the prior appearance and notation together, including the value used on the next save. Keep Studio 3.2 and its Exchange XML outside this operation.

| Drawing item | Resolution and preservation rules |
| --- | --- |
| Linked inventory card | Use its current authorized inventory type and subtype, preferring the subtype mapping. If the lookup fails, abort the redraw. A completed lookup that identifies a restricted or unavailable type follows the skip rule below. |
| Pending card | Read the type and local `cardSubtype` from the [AREA drawing cell](../../../frontend/src/features/diagrams/drawio-shapes.ts). Preserve its temporary ID, name, description, subtype and pending state. Never look up a temporary ID as a real card. Keep the [required Data Object subtype check](../../../frontend/src/features/diagrams/cardSync.ts) for any later, explicit sync. |
| Unmapped or manual shape | Use Standard styling for an unmapped inventory type. Leave hand-drawn shapes and freeforms alone. If a type is unavailable or hidden, preserve its drawing and report skipped items without disclosing restricted inventory data. |
| Relation | Preserve the stored relationship, direction and Access rendering until an explicit update. Resolve pending direction from the drawing and linked direction from the inventory record. Keep pending ArchiMate lines half opaque. If the direction cannot be established, leave the line as drawn and flag it as skipped. |

Preserve geometry, positions, connections, labels and compatible manual formatting. The action changes the drawing only. It never creates or modifies inventory cards or relations, marks pending objects as synchronized or starts Sync.

### 1.4.7 Draw.io version history and restore (approved)

Follow the [restore flow](../../../.claude/rules/diagrams.md#drawio-version-history-and-restore) for Standard and ArchiMate 4.0 drawings. Adopt [upstream's version service](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/app/services/diagram_versions.py) and adapt its [migration 188](https://github.com/vincentmakes/turbo-ea/blob/44ad51e20/backend/alembic/versions/188_diagram_versions.py) to the verified fork migration chain. Preserve AREA's existing revision 188 for decision references.

1. **Preview.** Require `diagrams.manage` and positively select `kind="drawio"` for every revision list, preview and restore. Verify the revision belongs to the requested diagram. Reject Studio and unknown kinds. Keep private `boRelationship` diagrams invisible (404), including to diagram managers. Show a read-only preview of all pages. Warn about unsaved changes and pending items. Cancel leaves the editor and draft intact.
2. **Restore.** Recheck access and restore the selected drawing as a new numbered revision with its source revision recorded. Apply the retention rules for [saved drawings](#4-reopen-synchronize-and-restore) in the same transaction. On failure, leave the current drawing, draft and history intact. After success, stop stale autosaves, discard the superseded draft and reload the drawing.
3. **Preserve inventory.** Recalculate `card_refs` from the restored XML. These IDs describe the cards shown on the canvas. Keep the current explicit diagram-to-card associations in `diagram_cards`, name, description and sharing settings. Never roll back inventory cards or relationships.
4. **Compare and review.** Reuse [AREA's inventory comparison](../../../frontend/src/features/diagrams/staleCheck.ts) after reload. Report visible renames, archived or deleted cards, removed relations and changed flow directions. Never report a hidden item as deleted or expose restricted details. Preserve historical notation until an explicit update. Flag pending items for review before any separate Sync so a restored draft cannot silently duplicate a card or relation. The user can leave the drawing as restored or accept updates individually.

**Future Studio parity (AM-02).** Apply this same preview, confirmation, new revision, comparison and user decision flow to native Studio when its own history is built. Use native permissions, language, viewpoint, Exchange XML and reviewed Studio Sync. Draw.io history endpoints must never accept native diagrams.

### 1.4.8 MCP diagram creation and destination choice (approved)

One creation request targets one diagram in one editor. See the [MCP choice flow and editor support matrix](../../admin/mcp.md#choosing-a-diagram-editor). The assistant asks for the missing choice before generating XML or invoking a creation tool. For a general request, ask “Draw.io or ArchiMate Studio?” For Draw.io, offer Standard or ArchiMate 4.0. Studio supports only ArchiMate 3.2 in this sync. If the user asks for ArchiMate without specifying a version or editor, offer the two valid ArchiMate destinations together. Skip questions whose answer is already determined.

| Resolved choice | Creation path |
| --- | --- |
| Draw.io Standard | Use [create_diagram](../../../mcp-server/turbo_ea_mcp/server.py) with Draw.io XML and Standard notation. |
| ArchiMate 4.0 | Use the same Draw.io tool with an explicit 4.0 notation choice and Draw.io XML. Persist the upstream ArchiMate notation. |
| ArchiMate 3.2 | Use [create_archimate_diagram](../../../mcp-server/turbo_ea_mcp/server.py) with native Exchange XML and an authorized viewpoint. |

The server validates the selected combination. The current Draw.io tool needs explicit notation support. Reject Draw.io 3.2, Studio 4.0 and conflicting choices without writing. Ask for clarification instead of silently substituting another editor. Cancelling before submission, missing permission or failed validation creates nothing. Preserve the existing dry-run and confirmation safeguards for the selected path. On a compatible backend, a preview creates no diagram. After confirmation, submit one creation and return its diagram ID. Do not retry in the other editor. Neither the Dependencies preference nor the presence of two configured mappings selects a destination on the user's behalf.

#### MCP selection and response contracts

Follow the [project MCP guidelines](../../../dev/MCP_GUIDELINES.md), [server rules](../../../.claude/rules/mcp-server.md) and [MCP Builder](../../../.claude/skills/mcp-builder/SKILL.md). **Owner decision · 16 December 2026.** Keep the native 3.2 response unchanged. Reuse the two existing metamodel tools and resources for 4.0. Extend `create_diagram` with an optional `notation` argument and keep `archimate_access_mode` separate from the 3.2 field. No additional diagram tool is needed. Neither baseline implements the new argument yet. Keep the existing HTTP client, session identity, SDK, transports and extension tool rules.

| User request | Select | Result and boundary |
| --- | --- | --- |
| Find an existing diagram | `list_diagrams(card_id="", kind="drawio")`, then `get_diagram(diagram_id)` | Keep the default Draw.io list. Use `kind="archimate"` for Studio or `"all"` for both. Route an edit by the returned `kind`. Never decide from a title, a dependency preference or the word ArchiMate alone. |
| Read native mappings | `get_archimate_mapping()` and `list_viewpoints()` | Preserve all eligible associations and subtype sets. A listed viewpoint does not guarantee permission to create there. A filtered native view has no editable XML or digest. |
| Read the Draw.io 4.0 mappings | `list_card_types()` and `get_relation_types(type_key="")` | Read `archimate_element` on visible types and subtypes. Read `archimate_relationship`, `archimate_inverse` and `archimate_access_mode` on relation types. Preserve type filtering and the underlying REST response in `turbo-ea://types` and `turbo-ea://relation-types`. Do not mix 4.0 entries into the native mapping tool. |
| Create a Draw.io diagram | `create_diagram(name, drawio_xml, …)` | Append optional `notation` after the existing arguments. Accept `standard` or `archimate`. Omission retains legacy Standard behaviour. Only `archimate` selects Draw.io 4.0. Return the resolved notation in the preview and verify it on reopen. |
| Create a native model | `create_archimate_diagram(name, exchange_xml, viewpoint_key, …)` | Keep the native 3.2 language, authorized viewpoint and existing `archimate-exchange-3.1` format identifier. The exchange format identifier is independent of the language version. |
| Change an existing diagram | `update_diagram` for Draw.io or `update_archimate_diagram` for Studio | Preserve kind. A metadata edit, canvas replacement, history restore and inventory Sync are distinct actions. The two update tools never switch editors or perform inventory Sync. |

**Storage and compatibility.** For Draw.io keep `kind="drawio"` and the upstream `data.notation` values. During this sync `archimate` resolves to 4.0 without a second version field. Preserve any unrelated stored settings. Only a native diagram has `kind="archimate"` and a native `archimate_version`. Never send that top-level field for Draw.io. The notation selects how to create and reopen the supplied canvas. It does not convert an arbitrary XML document or guarantee that manually drawn shapes conform to a standard.

**Catalogue access.** Preserve authenticated catalogue reads with their existing visibility filters. `get_archimate_mapping` omits hidden card types and `list_viewpoints` omits hidden viewpoints. These calls can return entries while Studio is disabled. Neither reveals a private diagram or authorizes creation. When the module is off, suppress native creation in Dependencies and refuse it on the backend, including MCP submissions. Preserve authorized Standard and 4.0 Draw.io operations.

**Input format.** On MCP Draw.io creation and XML replacement, including preview and commit, refuse native Exchange XML supplied as `drawio_xml` even without a `data.format` marker. The existing [REST kind check](../../../backend/app/api/v1/diagrams.py) alone only recognizes the format marker. Keep valid Draw.io inputs, including multi-page drawings, and preserve the REST handling of drafts. The native validator remains responsible for `exchange_xml`. Omit XML for metadata-only edits. Reject a mismatch without changing an existing diagram or retrying in the other editor.

**Interaction.** A text question works on both hosts. Use a structured choice only when the client supports it. Offer only installed capabilities. If the selected server lacks 4.0 support, report that limitation before creating anything. Keep the distinction between an ambiguous conversation and a legacy, fully formed Draw.io call that omits `notation`. Reject unknown arguments, unsupported notation and wrong XML formats. A cancelled choice requires no tool write. Never ask for secrets.

#### Preview, confirmation and recovery

1. Use the existing `dry_run=True` default for diagram tools. A normal preview records a dry-run batch and persists no diagram or revision. Draw.io uses the backend write path with rollback. If the backend does not echo the dry run, surface `backend_ignored_dry_run` and its batch information as a possible persisted write. Stop and reconcile before any further action.
2. Native creation previews use `/archimate/validate` with the caller's native view permission. Keep standalone XML validation available under that existing permission when Studio is off. A successful validation never overrides the module check on creation. Show `valid`, `issues` and the intended viewpoint. XML validation alone cannot establish creation rights. Reject invalid XML. On commit the backend checks module availability, layer and viewpoint permissions and the referenced cards again. A visible viewpoint or a valid preview can still result in a denied commit.
3. Confirm the editor, notation, content and links with the user before the single `dry_run=False` submission. A changed request requires a new preview. Preserve the write switch, backend permissions, batch tracking and each tool's existing confirmation policy. Do not add a mandatory bulk confirmation token to a single diagram call. Return the committed diagram ID and available `batch_id`. Do not imply that a preview is a successful save.
4. Before either update, fetch the current diagram once per invocation, even for a name-only edit. Reject inaccessible, wrong-kind or filtered native updates before opening a write batch. For native edits preserve `content_digest` and the `expected_digest` requirement after Sync. On conflict, read the current version and request a new review. Never retry automatically.
5. For a Draw.io metadata edit omit `data`. When replacing XML, reuse the authorized read and carry forward every stored data key except `xml` and `card_refs`. Supply the new XML and let the backend recompute references. Keep labels, view settings, notation and existing thumbnail. Show `kept_data_keys` in the preview when present. Explicit linked cards change only when requested.
6. Cancellation before submission leaves the diagram untouched. An interrupted or uncertain commit requires reconciliation through the returned ID, `get_change_history` where available and an authorized diagram read. Do not resubmit, promise rollback, open the other editor or infer success from the absence of an error. A completed write remains recorded. Any supported recovery needs its own explicit decision.

### 1.4.9 One Save for independent mapping drafts (approved)

Keep the existing Save button on each administrator form. Submit one request to the [existing metamodel endpoint](../../../backend/app/api/v1/metamodel.py) for the edited resource. Use the card type endpoint for types and their subtypes, and the relation type endpoint for relationships. Keep each profile's fields and validation rules separate as specified in section 1.3. No new endpoint is required.

#### Separate stakeholder role saves

The approved transaction covers the card or relation type and both mapping drafts. The [current header Save](../../../frontend/src/features/admin/metamodel/TypeDetailDrawer.tsx) also saves an open [stakeholder role](../../../frontend/src/features/admin/metamodel/StakeholderRolePanel.tsx) in a separate request first. A later type conflict cannot roll back that role's permissions. The [current test](../../../frontend/src/features/admin/metamodel/TypeDetailDrawer.test.tsx) and [manual](../../../docs/admin/metamodel.md) describe this behaviour.

**Owner decision B.** When both the type or its mappings and a stakeholder role have unsaved changes, the header Save must pause before any write. Ask the administrator to resolve each pending role edit or creation explicitly. Keep unsaved type fields and both mapping drafts intact.

- **Save role** submits only the role through its own form. If validation or saving fails, keep the role draft and show the error. Never submit the type on failure.
- **Discard role changes** discards only the selected role draft and makes no role request. **Cancel** closes the prompt without writing or discarding anything.
- After resolving all role drafts, return to the type form. A separate Save submits the type and edited profiles together. A later conflict rolls back only this transaction. Keep any explicitly saved role and never resubmit it on retry.

Preserve the existing behaviour when only one form has changes. Update the linked test and manual and include the [role decision dialog](2026-12-15-upstream-sync-design-assets/area-controls.html#roles) in the [visual review](#visual-review-for-the-sync). Cover save, discard, cancel, invalid role, role save failure and a type conflict after a successful role save. Check the requests and retained drafts at each step.

#### Mapping transaction

- Include the parent form edits and only the changed mapping settings. When both profiles changed, send both sets of edits in the same request. Preserve any omitted profile, even when replacing a subtype list. A deliberate clear applies only to its own profile and scope.
- Validate the parent, permissions, ownership, stale edits and each submitted profile before committing. Save the changes and their audit records in one database transaction. Any failure rolls back the whole submission, including otherwise valid edits. Keep the drafts visible and identify the affected profile and field.
- For an edit, the integrated form submits the original values of fields and mappings being changed, including explicit absence and subtype keys. Keep the existing [3.2 precondition](../../../backend/app/schemas/metamodel_type.py) `expected_default_mapping_id`. Compare the 4.0 element and each edited relationship tuple (relationship, mode and inverse) against their original state under the parent lock, before any write. Every mapping writer must serialize on the same parent. On a mismatch return HTTP 409, roll back the entire form and retain both drafts for review. Preserve unrelated concurrent edits.
- Older single-profile clients retain their existing contract, including any required preconditions. An omitted new comparison value supplies no new stale-edit protection. A combined edit must include the checks for both drafts. Test a conflict in each profile, a concurrent clear, a successful legacy request and a missing precondition on a combined edit.
- Cancel discards both drafts without a write. Switching profiles never submits the form. Saving configuration never calls either MCP diagram creation tool, creates a diagram or redraws an existing one.

### 1.4.10 Card type colours and concurrent edits (approved)

Keep [AREA's palette dialog](../../../frontend/src/features/admin/metamodel/PalettePresetDialog.tsx) and [existing palette behaviour](2026-12-11-archimate-colors-shape-preview-design.md). Add a 3.2 / 4.0 source selector to the preview. Use the same accent colours and optional shades for both sources.

**Visual coverage.** Use the [two-source palette preview](2026-12-15-upstream-sync-design-assets/area-controls.html#palette) for the new selector. Include one type with different colours under the two profiles and one unresolved type. Show that changing the source alone leaves the saved palette untouched.

| Preview source | Type-wide mapping used |
| --- | --- |
| 3.2 | Resolve the AREA Enterprise Object preference for the card type and use its native layer. |
| 4.0 | Resolve the type's upstream `archimate_element` and use the colour family from the Draw.io catalogue. |

Ignore subtype overrides for this operation. Show current and proposed colours and the count of unresolved types excluded from the preview. Never substitute the other profile when a mapping is missing or ambiguous. Each inventory type retains one shared accent. Diagram fills follow the selected notation. Changing the source only refreshes the preview. Apply and Restore defaults require explicit actions.

The palette operates on multiple independent card types. For each changed type, send the proposed `color` and the preview's original `expected_color` through the existing guarded PATCH. On `409 type_color_changed`, preserve the concurrent edit, list the affected type and continue with the other types. Refresh the preview before retrying. Keep successful changes. Section 1.4.9 still applies to all edits within one administrator form.

### 1.4.11 Preserve mapped local subtypes during workspace transfer (approved)

Match subtypes by their stable key within the card type. Before replacing a subtype list, compare it with the destination after applying the existing extension contribution protections. If the incoming list omits a local subtype with an ArchiMate mapping in either profile, retain its local definition, associations, preferences and overrides. Identify the retained type and subtype in the import preview. Apply the same result after rechecking permissions and destination changes. Repeating the import must not duplicate the subtype or its mappings.

An absent subtype is different from an explicit clear of the 4.0 override on a subtype present in the file. The latter restores type inheritance for 4.0 only. Removing a retained local subtype requires a separate, explicit administrator action. Preserve the existing rules for unmapped subtypes and extension-owned contributions.

## 2. Configure a relationship and read its direction

Each version keeps its own relationship, access mode when applicable and **ArchiMate direction is reversed (target → source)** setting. The preview names both endpoints in the effective order. Never swap the inventory record or its verbs. Reopening the dialog must show the saved values for each version.

| User action or state | Expected result |
| --- | --- |
| Select a relationship | Show the matching version's choices and a live direction preview. Reverse changes only that profile. A second toggle restores the original order. |
| Remove the mapping | Disable reversal, clear its effective value and omit Access mode on save for this profile. Preserve the underlying inventory attributes. |
| Select Access | Offer generic Access, Read, Write, ReadWrite and CRUD. A fixed mode overrides CRUD for rendering. Existing generic upstream Access stays generic until explicitly changed. |
| Select CRUD | Read the four flags on **each recorded relation**. Do not edit them in this mapping dialog. The mockup flags only simulate an example. |
| Select another relationship | Hide Access controls and discard the inapplicable mode on save for this profile only. Never copy a suppressed inverse flag into a new relationship. |
| Select Flow in 4 | An explicit forward, reverse or bidirectional flow on a record wins over the type's inverse setting. Explain that the switch supplies the fallback for records without a flow direction. |

| R flag | Any C, U or D flag | Access mode |
| --- | --- | --- |
| No | No | Generic Access |
| Yes | No | Read |
| No | Yes | Write |
| Yes | Yes | ReadWrite |

C means create, R read, U update and D delete. Missing flags count as false. These describe what the modeled application does with data. They grant no user permissions.

**Approved direction policy.** Start from the inventory type's source and target even when traversing an incoming edge. Apply reversal once, independently for each profile, with the following exceptions and examples.

- **3.2 Access** runs from the active structure or behavior element to the passive structure element. In AREA, keep the canonical endpoints in Studio 3.2 and Dependencies, even for an incoming traversal. The [native resolver](../../../frontend/src/features/archimate/mapping/resolveMapping.ts) ignores the inventory inversion flag for Access. Show the switch disabled and off with an explanation. Preserve a dormant legacy flag during migration and unrelated edits. Use the same effective direction for the verb in filtered views and for MCP instructions.
- **4.0 Access** preserves upstream inversion. Reverse changes the modeled source and target before drawing the chosen access mode. CRUD still yields the same mode. Read points from the passive end to the active end, Write the opposite and ReadWrite both ways. Generic Access keeps the version's default drawing. Show the effective endpoints and mode in words even where marker styles look similar.
- For other directed relationships the two switches work independently. An inverse Serving mapping on Organization uses Application draws Application serving Organization. Sync still records the original inventory orientation. For undirected Association swap the endpoint labels in the preview when reversed and keep the line arrowless. The distinct upstream 4 Association (Directed) displays the arrow toward the effective target.

### Access markers in ArchiMate 3.2

Correct the existing Read and Write markers in Studio 3.2 and both Dependencies hosts (report and card) during this sync. Keep the application as source and the data object as target in this example. The arrow shows the movement of data. It does not change the direction of the relationship.

| Resolved mode | Diagram | Arrowhead |
| --- | --- | --- |
| Read | Application ← Data Object | Source only |
| Write | Application → Data Object | Target only |
| ReadWrite | Application ↔ Data Object | Both ends |
| Generic Access (explicit `Access`) | Application — Data Object | Neither end |

Apply the table after resolving a fixed mode or CRUD. Keep the dotted line. Existing diagrams must render correctly when reopened without a save or migration. Do not swap endpoints, rewrite native XML, change stored CRUD flags or apply the 3.2 marker correction to Draw.io 4.0. The independent 4.0 Access and CRUD extensions still apply.

**3.2 references.** The normative reference is [The Open Group, ArchiMate 3.2, C226](https://publications.opengroup.org/c226), §5.2.2, Access Relationship. The [online chapter](https://pubs.opengroup.org/architecture/archimate32-doc/ch-Relationships-and-Relationship-Connectors.html#sec-Access-Relationship) requires sign-in. The [Linked.Archi 3.2 guide](https://meta.linked.archi/docs/guide/archimate/archimate-3.2-modeling-guide/) distinguishes the modes of the same relationship. [Gerben Wierda’s 3.2 notation sheet, page 3, Relations](https://ea.rna.nl/wp-content/uploads/2023/08/archimate-sheets-en-20230805-s.pdf#page=3) explains the arrow direction. [Archi 5.3.0’s renderer](https://github.com/archimatetool/archi/blob/053584561356f7ec82477264178750af49ef78b0/com.archimatetool.editor/src/com/archimatetool/editor/diagram/figures/connections/AccessConnectionFigure.java#L62-L85) provides an independent implementation check for all four modes.

## 3. View dependencies and create a drawing

Apply the [personal notation preference](#143-personal-notation-for-dependencies-approved) on both surfaces. If mapping discovery fails, preserve the preference and filters, show a Retry action and disable creation for that profile until the mapping is available. Preserve date, filters, viewport, layout, dragged positions and bends when switching.

- Use the [shared graph and rendering rules](#144-one-dependency-graph-with-three-renderings-approved) for the visible nodes and lines. Changing the view alone never creates or updates a diagram.
- Keep group boxes, counts and hierarchy decorations as visual constructs. Draw.io can export an aggregate after its existing warning. Never invent individual relationships from a group connector. Native creation requires detail and explains the restriction.
- Follow the [creation actions and defaults](#145-create-a-diagram-from-dependencies-approved). Creating a drawing never changes the personal view preference. The combined mockup preselects Studio 3.2 for a detailed 3.2 view. In an aggregated 3.2 view, ask the user to select a Draw.io destination or return to detail. Standalone Draw.io creation starts in Standard. Changing notation in a pending form preserves the proposed name. When exporting detailed ArchiMate from Standard, use the filtered relation records, including rows collapsed on screen. For Standard export, use the representative edges.
- **Draw.io** supports only Standard and ArchiMate 4.0 in this sync. Keep 3.2 out of the editor, exporter and creation menus. Reuse upstream 4 shapes and generated markers. If no compatible stencil exists, retain a visible standard shape and explain it. Never silently substitute the other version.
- **Studio** creates native 3.2 only, even when viewing 4. Re-resolve the graph under 3.2 before review. Include off-screen cards, preserve per-record identity, require an authorized viewpoint and review shapes, ambiguous choices and exclusions. Recheck access and graph freshness before saving. A stale preview must be refreshed. Repeating an unchanged submission must not duplicate a diagram. Keep the 4.0 disabled explanation and the [existing Studio creation journey](2026-12-09-archimate-dependency-view-design-assets/mockups.html).
- Preserve independent permissions. Draw.io creation, editing and history require the existing diagram management rights. Native creation from Dependencies requires the enabled module and the applicable layer and viewpoint permissions. Preserve the existing access rules for saved models and authenticated catalogue reads. Hiding Studio must not grant access to native data. Without the module, keep Standard and upstream 4 available under ordinary diagram and inventory rights. Suppress 3.2 choices that require native mapping data. Preserve existing saved Draw.io rendering. Apply authorization on the server as well as in the UI.

## 4. Reopen, synchronize and restore

A diagram's editor kind, drawing notation and saved revision number are distinct. Opening a diagram, including through Recent activity, resources, links or an embedded viewer, routes to the correct editor or authorized viewer. Conceal inaccessible activity. Deleted items have no open link.

**Draw.io.** Treat absent notation as Standard. An existing Draw.io drawing with `data.notation="archimate"` means 4.0. That value is independent of the legacy personal Dependencies preference, where `archimate` means 3.2. Keep the 4.0 notation on ArchiMate drawings across pages, duplication, recovery and MCP canvas changes. Follow the [notation change rules](#146-change-notation-in-an-existing-drawio-drawing-approved). Newly drawn lines use the current mapping. Preserve labels, thumbnails, user styles outside the notation and unrelated settings. Keep the editor open on save failure.

**Studio Sync already exists.** Preserve [PR #162](https://github.com/TommasoChi/turbo-ea/pull/162) and its [review and confirmation mockups](2026-12-11-archimate-native-sync-design-assets/mockup.html). An architect can review inventory name or mapping changes and link or create eligible inventory relations. Apply only selected, confirmed and authorized operations. An ordinary save creates no inventory relation. Accepting a label refresh never renames a card. Resolve stale or repeated submissions using the existing checks. Never invoke Studio Sync as a side effect of Draw.io save, redraw, restore or migration.

**Draw.io history in this sync.** Retain the latest 20 saved revisions per drawing across Standard and ArchiMate 4.0. A successful XML change or restore records all pages, profile, labels and view settings together. Before replacing non-empty XML whose outgoing drawing is absent from the latest revision, first retain the actual outgoing state with its previous timestamp and unknown author. Both the baseline and restore count toward 20. A view-only or notation-only update with unchanged XML persists the settings without adding a revision. On the next XML change or restore, first retain the outgoing state if it differs from the newest snapshot, including its notation. Show revision, author, date and page count. A manager can preview and confirm restoration. Warn if restoration would discard unsaved changes. Cancel keeps the unsaved drawing intact. A restore follows the [inventory and link rules](#147-drawio-version-history-and-restore-approved) and creates a new revision. A failed operation adds no revision. Preserve multipage recovery. Exclude native Studio models, public viewers and unauthorized users from these endpoints. Keep revision history local during transfer. Preserve current drawing metadata on round trip, local native defaults and the destination's access settings. Never fabricate prior versions from event history.

**Workspace transfer.** Apply the [mapped subtype preservation rule](#1411-preserve-mapped-local-subtypes-during-workspace-transfer-approved). Keep AREA 3.2 Enterprise Object links, preferred shapes and viewpoint configuration local to the destination. Preserve the existing handling of native relations. When transferring metamodel types, include the 4.0 type element, subtype override, relationship, inverse setting and Access mode, including CRUD. Preview and apply must agree.

**Identity across workspaces.** The source drawing can distinguish two stored relation IDs even if they share type and directed endpoints. The existing [transfer lookup](../../../backend/app/services/workspace_io/applier.py) matches by type, source and target, with an unordered exception for Business Object ER pairs. The [XML remapper](../../../backend/app/services/workspace_io/remap.py) can therefore point two source IDs to the same destination ID. The per-record rendering guarantee does not introduce a new cross-instance identity scheme. Exercise a synthetic duplicate pair with different CRUD flags in preview and round trip. Inspect remapped links in Draw.io and native XML. Distinguish this case from opposite directed edges and different relation types. Record any loss of distinct references explicitly in the verification results.

- A missing 4.0 column in an older bundle preserves the destination field. In a legacy type sheet without the element column, match existing subtype elements by subtype key even if the subtype list is replaced. In a current sheet an explicitly cleared subtype override restores type inheritance.
- A present, explicitly empty type or relationship clears that mapping. Clearing the relationship also clears inversion and Access mode. A blank inverse cell preserves its value, while explicit false turns it off. A blank Access mode on Access selects generic Access. Removing Access as a relationship clears the mode even if an old sheet omits that column. New records imported without 4.0 mapping columns have no implicit mapping, inverse or CRUD setting, even for a custom Successor.
- Report unknown values in the import preview. Skip the invalid mapping as a unit and keep the destination value during apply. Recheck destination permissions and stale previews. The merge must not reset existing local 3.2 selections.

**Deferred work.** See the [epic register](#future-epics-and-follow-up-decisions) for editor and history work outside this sync. Preserve the versioned catalogue and mapping structures without automatic migration between profiles.

## Acceptance and evidence

**MCP creation.** Exercise generic, editor-only, ArchiMate-only and fully specified requests. Verify the three valid destinations, explicit notation on reopen, one final creation in the selected editor and zero creations on preview, cancellation, incompatible editor/version pairs or permission denial. Saving metamodel settings must never invoke diagram creation.

**MCP contract evidence required at implementation.** Use synthetic fixtures in the [MCP tests](../../../mcp-server/tests/) and separate backend tests. `mcp-dev` owns the server, tools, resources and their tests. `backend-dev` owns authorization, validation, persistence and REST tests. `frontend-dev` checks the affected editor and Dependencies flows. The [independent specification reviewer](../../../.claude/agents/spec-plan-reviewer.md) checks both sides of the contract. No live instance or external model is needed for these checks.

| Scenario | Expected evidence |
| --- | --- |
| Discover and select | Check published names, annotations, required inputs, defaults, unsupported fields and text fallback. Rehearse all three destinations, a cancelled choice, conflicting choices and an older server. Count zero or one final create, never two. |
| Read mappings | Compare [native results](../../../mcp-server/tests/test_archimate_tools.py) with their existing shape. Exercise the metamodel tools and both resources for inherited, cleared, restricted and different 3.2 and 4.0 choices. Check the `archimate_access_mode` name in the REST schema, MCP descriptions and transfer tests. Verify that changing it leaves the 3.2 `access` response unchanged. Test both a true dormant Access flag and an ordinary reversed relation. |
| Preview and refuse | Test disabled writes, missing authentication, hidden cards, catalogue reads with Studio disabled, refused native creation and a valid preview followed by a denied viewpoint. Submit raw Exchange XML to both Draw.io tools and Draw.io XML to the native tools. Check previews and direct commits. Check dry-run batches, no new persisted diagram or history revision on the supported backend, and the explicit legacy dry-run warning. |
| Save and reopen | Inspect kind, notation, native viewpoint where applicable, actual links, diagram ID and batch ID on a confirmed save. Exercise an interrupted response and check that no second create is issued. |
| Edit and recover | Adapt upstream `TestUpdateDiagramKeepsItsSettings` in [the write-tool suite](../../../mcp-server/tests/test_write_tools_v2.py). Replace the upstream zero-read expectation on rename with one kind check and no `data`. Test XML replacement, recomputed references, retained settings, wrong editor, filtered view and stale native digest. |

**Separate contracts.** Replay existing AREA 3.2 and upstream 4.0 requests against the same type and subtype. Verify each response against its own contract. Check that changing or clearing either mapping leaves the other intact, including subtype list replacement. Cover multiple 3.2 shapes, no preferred shape, inherited 4.0 values, inversion and CRUD. Verify one metamodel request for a 3.2-only edit, a 4.0-only edit and a combined edit, and none on Cancel. Check [separate role requests](#separate-stakeholder-role-saves) independently. An invalid or stale change in either draft must leave both profiles and the parent unchanged, with no partial audit of a successful save. Correct the invalid field and verify that both drafts are still available for one retry. Verify the unchanged MCP 3.2 output, independent 4.0 mapping reads and a Draw.io XML edit with its profile and settings intact. No 4.0 notation request may enter native 3.2 XML validation.

1. Save different type, subtype, relationship and reversal choices under both versions. During creation and editing, change a 3.2 shape, switch to 4.0, change its shape, then return to 3.2. Verify the correct picker, preview and retained draft at each step, with no intermediate writes. Test one Save, Cancel, reopen, stale submissions, cleared values and permission denial. Verify that migration preserves existing 3.2 preferences and badges. Preview both palette sources with different mappings and a missing mapping. Verify no writes on source switch. Change one colour from another session after preview, then apply. Confirm that the conflicting type keeps the concurrent colour, other changes succeed and the conflict is reported. Check optional shades and Restore defaults.
2. Exercise both panels on create and edit. Verify independent drafts, inversion previews, the disabled 3.2 Access switch, 4.0 Assignment guidance and unchanged inventory verbs after Save. Check all 16 CRUD flag combinations per profile, fixed modes, missing attributes, stale 3.2 inverse flags, ordinary reversed and incoming lines, both flow directions and bidirectional Flow. Compare card, report, export and reopen. With a dormant true flag on Access 3.2, verify the unchanged raw MCP response, the canonical verb in filtered views and the effective endpoints in Studio and Dependencies. Test the arrowheads independently of endpoint order. Validate native 3.2 only against its own matrix.
3. Check all three choices across the report, card and reload. Switch accounts in the same browser. Test a legacy AREA preference, an unscoped upstream setting and a legacy Draw.io drawing together. Verify that only the personal preference changes and that a temporary mapping failure preserves it. Exercise both hosts in detailed and aggregated mode with duplicate, opposite, invalid and unmapped relations. With two records of the same type and direction between the same cards, verify one Standard summary and two individually identifiable lines in each detailed ArchiMate view. Check retained positions, bends, filters and viewport after switching back. Compare visible data and actual saved links. Check the three creation destinations in both hosts. Cancel a different destination and verify that the selected view and aggregation survive. Verify that neither Draw.io 3.2 nor Studio 4.0 can be created. From an aggregated 3.2 view, require an explicit Draw.io selection before continuing. Cover denied access, module disabled, Studio review conflicts and retries. Check embedded consumers without widening permissions. Exercise both Draw.io notations with only proposed cards and with mixed cards. Verify one callback, no duplicate on failure, no invented inventory IDs and opening an existing managed diagram without a create request.
4. Save, undo, redraw, recover unsaved pages, restore and reopen Draw.io drawings in Standard and ArchiMate 4.0. Verify that a pending Data Object keeps its local subtype after a switch, undo and reopen. Check that a missing required subtype still blocks Sync. Cover manual shapes, unresolved lines, skipped items and unchanged inventory records. Test all history routes against a private [Data Modeller diagram](../../../backend/tests/api/test_diagrams.py), a Studio diagram and a revision belonging to another drawing. Verify no revision on a notation-only save, then verify its baseline on the next XML change. Verify the 21st revision evicts the oldest. Restore an older multi-page revision with different card references. Confirm that the extracted references change, explicit links and inventory records stay intact, and no pending item is recreated. Check cancellation, failed restores, changed visibility, per-item review and recovery of the previous revision. Test saved profile preservation through MCP and transfer. Test legacy workspaces with absent columns, explicit clears, invalid values, an extension subtype and a custom Successor. Import an Application list containing SaaS and Microservice into a destination that also maps Legacy. Verify that preview and apply retain Legacy and its preferences for 3.2-only, 4.0-only and dual mappings. Repeat the import, then explicitly clear a present 4.0 override and verify the 3.2 preference survives. Verify native activity routing, label refresh, explicit relationship creation and cancellation with no side effects.
5. Follow [UI guidelines §§1.1–1.4](../../../frontend/UI_GUIDELINES.md) and [design catalog](../../../frontend/system-design.md). Reuse MUI 6, the existing version switch and dialogs. Provide keyboard access, visible focus, translated controls, readable direction text in RTL and both themes. Distinguish loading, unavailable, empty and failed states. No cross-screen token redesign.
6. In the plan, link these same mockups. Capture previous, proposed and successful implemented states plus validation errors on isolated fixtures at 1600 × 1000 and 390 × 844. Verify labels, line ends, clipping, focus and primary actions. Show actual screenshots to the owner together for acceptance or explicit waiver before simplification. Recheck changed states after corrections.

## Agent's calls

**Implementation checks for the approved MCP contract**

- Keep AREA's kind check when adapting upstream updates.
- Keep the existing per-editor preview checks and make their limits visible to the caller. A native XML verdict is not a permission check.
- Preserve the authenticated catalogue reads and reject wrong-editor XML in MCP. Keep REST draft handling unchanged. Limit every history operation to Draw.io and preserve the upstream revision rule for unchanged XML.
- Treat the committed migration chain and registered tools as the baseline for this review. Reconcile the older architecture summary with the integrated code during the guidance review, including the native language version and tool inventory.

The approved design keeps native 3.2 Access canonical and shows the disabled explanation. It extends CRUD to 4, keeps Flow precedence, leaves 4 independent of Studio, uses one inventory accent with an explicit source and treats existing upstream drawings as 4. The owner confirmed these functional choices on 2026-12-15.

Review clarifications for the implementation team:

- Keep historical subtype keys during migration and retain live mapped subtypes during transfer. Neither operation creates a missing subtype from a mapping alone.

- Test the approved least-privilege defaults with shared role definitions, missing Viewer and archived fallback roles. Keep action-specific checks independent of readiness. Track the extra visual states under sections 2.3 and 1.4.10. Preserve the current relation matching contract during transfer and test its identity limit.
- Reuse the upstream minimum-score rule for types whose total scoring weight is zero. Apply the same legacy role protections on upgrade and transfer. Compare original values for integrated edits without requiring new fields from legacy clients.
- Use AREA's existing mode spellings on the distinct 4.0 Access field. The 4.0 relationship identifier remains the upstream lowercase `access`.
- Apply the Successor default at initial backfill or first automatic creation only. Keep the 3.2 MCP wire format and document the effective direction separately.
- Show logical endpoint labels separately from the Access arrows in the mockup. Cancel discards the export choice and preserves the view.

**Confirmed 3.2 correction.** Update the [native marker logic](../../../frontend/src/features/archimate/engine/connectionStyle.ts), its [unit tests](../../../frontend/src/features/archimate/engine/connectionStyle.test.ts), the [renderer tests](../../../frontend/src/features/archimate/engine/ArchimateRenderer.test.ts) and the [Dependencies tests](../../../frontend/src/features/reports/ldvArchimateEdges.test.ts) in this sync. For legacy Exchange XML without `accessType`, render the existing Write default while keeping the attribute absent. An explicit `Access` remains arrowless. The current tests encode the opposite Read and Write markers. Verify [all four cases](#access-markers-in-archimate-32) against the rendered lines as well as the marker values, including an existing saved drawing and an incoming traversal. Verify that source and target IDs and the original XML remain unchanged.

## Feature map coverage

[Capability relationships](../../../.claude/rules/feature-map.md#2a-feature-to-feature) for the affected surfaces 1, 2, 3, 4, 5, 6, 8, 9, 12, 13, 15, 16, 18, 21, 22, 23, 24, 25, 26, 27, 31, 32, 33, 34, 35, 36, 38, 39, 40, 41, 42, 43, 44 and 45. The grouped card-page entry follows the map. The table covers all twelve topics, including the Inventory workbook part of platform feature 38. The platform inventory also requires preserving existing REST permissions, OpenAPI parity, localization, user guides and isolated demo data.

| Feature | Related feature | What changes, or why nothing |
| --- | --- | --- |
| 1 Cards & inventory | 4 Relations | Check required relations at approval. Mapping choices do not create inventory edges during bulk writes. Keep relation column preferences across ID migration and drop obsolete query-step widths. |
| 1 Cards & inventory | 10 Costs | Preserve hidden costs and existing cost history. Approval grants no cost access. Inventory layouts and hover text must respect cost visibility and edit rights. |
| 1 Cards & inventory | 27 Calculations | Preserve the existing calculation triggers during writes. |
| 1 Cards & inventory | 8 Data quality & flags | Use the same score and required fields shown on the card. |
| 1 Cards & inventory | 6 Org chart & cones | Keep visibility, inherited grants and the Organization restriction. Preserve withheld IDs when resolving explicit Excel references. |
| 1 Cards & inventory | 17 Data Modeller | Approval leaves business-object links intact. |
| 1 Cards & inventory | 12 PPM / Initiatives | Keep restrictions on timeline-managed dates. |
| 1 Cards & inventory | 29 Notifications | A blocked approval sends no successful approval notification. |
| 1 Cards & inventory | 42 Extensions | Preserve extension-managed phases and contributed fields. |
| 1 Cards & inventory | 9 Global search | Approval policy does not change search ranking. |
| 1 Cards & inventory | 35 Audit & history | Keep status events and existing rollback checks. |
| 5 Stakeholders | 8 Data quality & flags | Use the current score after stakeholders change. |
| 5 Stakeholders | 6 Org chart & cones | Keep assignment and inheritance checks scoped to the card. |
| 5 Stakeholders | 33 Users & auth | Resolve default approval against the actual role and card. Keep the two Technical Owner defaults and Process Design independent. Process Design alone grants no approval. Protect the Viewer system role. Use only active roles for new accounts, report unavailable fallbacks and prevent legacy grant reinstatement during transfer. Preserve cost and licence permissions. Unresolved users must not clear existing stakeholder assignments during import. |
| 6 Org chart & cones | 34 Settings | Keep cone settings independent of approval defaults. |
| 7 Tags | 6 Org chart & cones | Approval gives no additional rights to tag an organization. |
| 28 Surveys & Todos | 5 Stakeholders | Approval roles do not change survey targeting or create approval tasks. |
| 32 Web portals | 5 Stakeholders | Keep portal stakeholder filters independent of approval. |
| 32 Web portals | 33 Users & auth | Preserve portal sign-in and explicit identity mapping. |
| 33 Users & auth | 40 Custom locales | Defaulting to Viewer leaves language validation intact. |
| 6 Org chart & cones | 1 Cards & inventory | Recheck visibility after a cone change, including the map subtree and its visible ancestors. |
| 7 Tags | 8 Data quality & flags | Keep tag scoring separate from mandatory group checks. |
| 8 Data quality & flags | 5 Stakeholders | Required stakeholder slots affect the score independently of approval authority. |
| 9 Global search | 1 Cards & inventory | Opening a search result grants no approval authority. |
| 12 PPM / Initiatives | 1 Cards & inventory | Initiative updates retain the existing write path. The PM approval grant follows the initiative's `itProjectManager` assignment, independently of portfolio management. |
| 15 Catalogues & principles | 1 Cards & inventory | Catalogue selection keeps its own creation path and defaults. |
| 17 Data Modeller | 1 Cards & inventory | Existing card writes remain subject to the same status rules. |
| 25 TurboLens & Compliance | 1 Cards & inventory | Creating an Initiative does not grant approval. |
| 26 EOL | 8 Data quality & flags | Keep EOL flag definitions. Rescore a card when it reaches its own end of life under section 2.4. |
| 27 Calculations | 8 Data quality & flags | Preserve fill rescoring. Rescore only cards changed by ordinary formulas in the second pass of a manual run. The banner reports formula outcomes only. |
| 27 Calculations | 10 Costs | Keep existing access to cost totals and derived-field protections. |
| 27 Calculations | 35 Audit & history | Keep fill events, mutation batches and audit counts unchanged. |
| 28 Surveys & Todos | 1 Cards & inventory | Preserve survey writes without introducing an approval assignment. |
| 28 Surveys & Todos | 8 Data quality & flags | Survey targeting still uses the stale flag. |
| 30 Live updates | 1 Cards & inventory | Keep refresh events for committed status changes. |
| 33 Users & auth | 8 Data quality & flags | Include rescoring after stakeholder deactivation. |
| 41 AI & ServiceNow | 1 Cards & inventory | Preserve the existing ServiceNow lifecycle write path. |
| 42 Extensions | 1 Cards & inventory | Preserve bridge permissions and card event delivery. |
| 2 Card page | 13 BPM | Keep BPMN notation, revision-specific dots and the published extension slot. |
| 2 Card page | 12 PPM / Initiatives | Initiative financial and timeline panels stay independent. |
| 2 Card page | 23 ADR & SoAW | Existing decision links must open the correct editor. |
| 2 Card page | 24 Risk Register | The risk tab does not render this graph. |
| 2 Card page | 25 TurboLens & Compliance | No changes to finding or approval actions. |
| 2 Card page | 21 Reports | Embed the same display profiles and creation journeys as Dependencies, retaining the card context. |
| 2 Card page | 10 Costs | No changes to cost history or access. |
| 2 Card page | 11 Licensing | The licensing section keeps its independent visibility check. |
| 2 Card page | 26 EOL | Product tracking remains independent of notation. |
| 2 Card page | 8 Data quality & flags | A display preference cannot rescore a card. |
| 2 Card page | 27 Calculations | Calculated values stay read-only. |
| 2 Card page | 30 Live updates | A refresh must not silently change a selected profile or reuse a stale creation preview. |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Resources and history preserve diagram kind. Under section 6.1, Resources previews supported files and retains download for every authorized file. Other tabs and stored relation attributes keep their existing behavior. |
| 2 Card page | 42 Extensions | Keep extension slots and embedded contexts intact. |
| 3 Metamodel admin | 16 ArchiMate | Separate 3.2 Enterprise Object preferences from the 4 element selector. Preserve existing alternatives. |
| 3 Metamodel admin | 8 Data quality & flags | Keep the existing rescore policy for real metamodel edits. Merely switching profile has no write effect. |
| 3 Metamodel admin | 21 Reports | Keep fields marked `hideInFilters` out of the default filters in Portfolio, Flexible Portfolio, Capability Map and Lifecycle. Keep them available through Add filter. |
| 3 Metamodel admin | 12 PPM / Initiatives | Mapping edits do not modify linked timeline fields. |
| 3 Metamodel admin | 32 Web portals | No change to the portal filter allowlist. |
| 3 Metamodel admin | 10 Costs | Changing a visual preference leaves all cost fields untouched. |
| 3 Metamodel admin | 15 Catalogues & principles | Principles and regulations have separate editors. |
| 3 Metamodel admin | 5 Stakeholders | Reuse or add the Business Owner definition for Business Context. Keep it separate from Business Application Owner. Limit this grant to `BusinessContext.customerJourney` and `BusinessContext.businessProduct` (Service in AREA). |
| 3 Metamodel admin | 6 Org chart & cones | Preserve cone restrictions in both visualizations. |
| 3 Metamodel admin | 42 Extensions | Preserve extension-owned types, stamps and fields on edits and initialization. |
| 4 Relations | 27 Calculations | Existing calculation triggers remain tied to inventory writes. |
| 4 Relations | 8 Data quality & flags | Sync-created relations use the existing rescore path. |
| 4 Relations | 10 Costs | Enforce cost permissions on writes and redact restricted attributes in previews, saved snapshots and activity. |
| 4 Relations | 17 Data Modeller | Keep Data Modeller ownership and attribute rules when linking. |
| 4 Relations | 1 Cards & inventory | Changing notation never changes lifecycle dates or scheduled writes. Calendar counts require both relation endpoints to be visible. |
| 8 Data quality & flags | 3 Metamodel admin | Keep type weights unchanged. |
| 10 Costs | 2 Card page | Running Costs reloads its figures when the card side panel closes. |
| 10 Costs | 36 Workspace transfer | The cost importer continues to use bundle size limits. |
| 10 Costs | 4 Relations | Provider links and candidates remain keyed to inventory relations. |
| 12 PPM / Initiatives | 4 Relations | A reversed marker never swaps the endpoints of a PPM reference. |
| 12 PPM / Initiatives | 2 Card page | Reuse the card dependency view where present in initiatives. |
| 12 PPM / Initiatives | 21 Reports | The link adds no PPM report filters or report layout changes. |
| 12 PPM / Initiatives | 10 Costs | Keep Build cost filters and per-initiative cost redaction. |
| 12 PPM / Initiatives | 32 Web portals | Preserve the shared filter evaluator. External URLs are unrelated to card filters. |
| 12 PPM / Initiatives | 27 Calculations | Link fields are not new formula inputs. Preserve existing refresh behaviour. |
| 12 PPM / Initiatives | 28 Surveys & Todos | Editing a link does not change the task assignee or create another todo. |
| 12 PPM / Initiatives | 29 Notifications | A link-only edit is not an assignment and must not send an assignment notification. |
| 12 PPM / Initiatives | 24 Risk Register | Work item links and initiative grid widths leave the shared risk matrix unchanged. |
| 12 PPM / Initiatives | 34 Settings | Keep field settings and timeline mappings unchanged. Grid widths stay in browser storage. |
| 23 ADR & SoAW | 12 PPM / Initiatives | A duplicate keeps the initiative and records the copying user as creator. The source stays unchanged. |
| 27 Calculations | 12 PPM / Initiatives | Preserve Initiative rollups when a link changes. |
| 32 Web portals | 12 PPM / Initiatives | Verify that public portfolio responses omit both external fields and their values. |
| 37 Platform migration | 12 PPM / Initiatives | No changes to timeline mapping in platform imports. |
| 41 AI & ServiceNow | 12 PPM / Initiatives | External links do not change ServiceNow validation of actual dates. |
| 13 BPM | 4 Relations | Process links keep inventory direction. |
| 13 BPM | 3 Metamodel admin | Mappings do not rename BPM relation keys. |
| 13 BPM | 21 Reports | The process map keeps its own renderer. |
| 14 Value chain | 21 Reports | No changes to the shared report shell or value-chain export. |
| 16 ArchiMate | 18 Diagrams | Keep native kind, viewpoint and 3.2 language fixed. Draw.io profile and revision number are separate. |
| 16 ArchiMate | 3 Metamodel admin | Use the chosen profile for colour preview, with one shared type accent. |
| 17 Data Modeller | 4 Relations | CRUD mode reads existing relation attributes without changing their schema. |
| 17 Data Modeller | 16 ArchiMate | Preserve shared shortcuts and downloads. |
| 18 Diagrams | 16 ArchiMate | Dispatch by diagram kind first. Never send a native model through Draw.io restore. |
| 18 Diagrams | 32 Web portals | Public viewers see only the permitted current drawing. Never expose the revision browser. |
| 21 Reports | 11 Licensing | No changes to the licensing router. |
| 21 Reports | 26 EOL | Retain EOL report calculations and filters. Check figure and countdown contrast in both themes. |
| 21 Reports | 14 Value chain | No changes to value-chain endpoints. |
| 21 Reports | 22 Dashboards | Keep existing KPI snapshots and the restrictions on trend history. |
| 21 Reports | 32 Web portals | Reuse existing report and portal filters. Never add write controls to public views. |
| 21 Reports | 23 ADR & SoAW | Keep EA Delivery links and dialog permissions. |
| 21 Reports | 18 Diagrams | Export detailed or aggregated Draw.io drawings with the chosen profile and existing layout. |
| 21 Reports | 16 ArchiMate | Create Studio 3.2 from the detailed inventory records after review and authorization. |
| 21 Reports | 8 Data quality & flags | Changing notation does not affect quality bands. |
| 22 Dashboards | 8 Data quality & flags | Use existing data quality scores for the radar and bubble axes, subject to visibility. Keep the End of Life chart separate from update counts. |
| 22 Dashboards | 10 Costs | Preserve fiscal measures and cost visibility. Check each cost axis and bubble size before ranking. Apply the same access checks before geographic aggregation. Calendar counts include no amounts. |
| 22 Dashboards | 1 Cards & inventory | Preserve saved queries, chart kinds and layout. Apply card scope to bubble labels, relation counts, drill-through, daily and whole-period calendar counts, and all map results, including unmatched location samples. |
| 23 ADR & SoAW | 18 Diagrams | Open linked diagrams by kind and with current permissions. |
| 23 ADR & SoAW | 28 Surveys & Todos | Neither preview nor duplication copies or creates signature requests or signer tasks. |
| 23 ADR & SoAW | 29 Notifications | Neither preview nor duplication emits signature, comment or mention notifications. |
| 25 TurboLens & Compliance | 23 ADR & SoAW | Keep the existing draft creation flow and decision access rules. |
| 46 Demo data | 23 ADR & SoAW | Use synthetic attachments for isolated checks. Leave collaboration seeding unchanged. |
| 25 TurboLens & Compliance | 4 Relations | Architect commits keep the existing relation keys. |
| 25 TurboLens & Compliance | 3 Metamodel admin | Compliance settings are outside this mapping. |
| 25 TurboLens & Compliance | 21 Reports | Keep existing graph host behavior and permissions. Do not enable Studio creation there. |
| 27 Calculations | 4 Relations | Mapping changes never change effective dates. |
| 30 Live updates | 43 MCP server | Session revalidation remains mandatory on MCP updates. File reads use the caller's current session on every request. |
| 36 Workspace transfer | 16 ArchiMate | Preserve local 3.2 mappings and defaults, retain mapped subtypes under 1.4.11, validate the native version and preserve destination revision checks. |
| 36 Workspace transfer | 18 Diagrams | Transfer the current Draw.io drawing and `data.notation`. Keep `archimate_version` null for Draw.io. Revision history and numbering stay local. |
| 40 Custom locales | 3 Metamodel admin | Translate the controls. Preserve customized type and relation labels. |
| 11 Licensing | 42 Extensions | Leave the existing licensing migration and grants intact. |
| 29 Notifications | 42 Extensions | Preserve declared types, delivery channels and recipient checks. |
| 31 Documents & resources | 42 Extensions | Keep extension resources isolated from core routes, including preview downloads. |
| 34 Settings | 42 Extensions | Keep store reachability and announcements independent of transfer warnings. Preserve existing purchase eligibility and confirmation for entitlement loss. |
| 41 AI & ServiceNow | 42 Extensions | Respect lifecycle phases maintained by extensions. |
| 42 Extensions | 36 Workspace transfer | Warn on full transfers only. Preserve selective content-pack installation. |
| 42 Extensions | 23 ADR & SoAW | Keep the decisions bridge and draft permissions. |
| 42 Extensions | 24 Risk Register | Keep the risks bridge and its existing authorization. |
| 42 Extensions | 28 Surveys & Todos | Preserve survey and todo operations and event subscriptions. |
| 42 Extensions | 18 Diagrams | Preserve embedded Draw.io metadata and the diagram gateway permissions. |
| 42 Extensions | 16 ArchiMate | Keep stored-version validation for native artifacts. |
| 42 Extensions | 43 MCP server | Keep the AREA MCP manifest and entitlement checks. Preserve diagram authorization and exclude extension-owned resources from core file tools. |
| 10 Costs | 32 Web portals | Colour and layout changes leave shared cost filters intact. |
| 13 BPM | 28 Surveys & Todos | Process colours leave approver tasks unchanged. |
| 13 BPM | 29 Notifications | Preserve flow approval notifications. |
| 13 BPM | 10 Costs | Keep permitted cost values and thresholds on process maps. |
| 14 Value chain | 13 BPM | Preserve top-level process selection and access. |
| 24 Risk Register | 25 TurboLens & Compliance | Keep promotion and status feedback between findings and risks. |
| 24 Risk Register | 28 Surveys & Todos | Grid preferences do not change mitigation tasks. |
| 24 Risk Register | 29 Notifications | Resizing sends no assignment or status event. |
| 25 TurboLens & Compliance | 15 Catalogues & principles | Contrast changes preserve the active principles shown. |
| 25 TurboLens & Compliance | 41 AI features | Preserve provider choice and analysis inputs. |
| 25 TurboLens & Compliance | 29 Notifications | Keep scan completion events unchanged. |
| 26 EOL | 32 Web portals | Keep the portal filter evaluator for EOL reports. |
| 26 EOL | 35 Audit & history | Audit product edits as before. Width changes stay local. |
| 32 Web portals | 13 BPM | Check public process map contrast with the existing visibility rules. |
| 32 Web portals | 10 Costs | Portal text and tooltips must omit restricted costs. |
| 34 Settings | 41 AI features | Styling the suggestion panel leaves provider settings untouched. |
| 40 Custom locales | 41 AI features | Keep the existing translation provider flow. |
| 41 AI & ServiceNow | 10 Costs | UI changes leave cost synchronization and recomputation intact. |
| 46 Demo data | 25 TurboLens & Compliance | Use synthetic fixtures without changing the scanner or seed logic. |
| 46 Demo data | 13 BPM | Reuse demo processes without modifying the parser. |
| 30 Live updates | 44 Deploy | Retain a single backend instance for in-process event delivery. |
| 34 Settings | 10 Costs | MCP settings do not change the fiscal-year start or recompute costs. |
| 34 Settings | 29 Notifications | Leave mail configuration and test sends unchanged. |

## Future epics and follow-up decisions

This register tracks work deferred during the upstream sync. Update it whenever a topic leaves scope. Keep the [capability matrix and modelling references](2026-12-15-upstream-sync-design-assets/archimate-to-be.md) aligned. The order below does not set delivery dates or priority.

| Epic | Outcome and completion criteria |
| --- | --- |
| AM-01 · Draw.io ArchiMate 3.2 | Add the 3.2 palette, shapes, relationship markers and export from Dependencies. Verify Access, CRUD, explicit notation changes, reopening, recovery, history and transfer. Keep the existing 3.2 Dependencies view and Studio available in this sync. |
| AM-02 · Studio history | Keep 20 native revisions with author and date. Reuse the [approved restore flow](#147-drawio-version-history-and-restore-approved), including read-only preview, confirmation, restore as a new revision, current inventory comparison and per-item decisions. Preserve native permissions, language, viewpoint and Exchange XML. Keep explicit links and inventory unchanged. Use Studio Sync only on request. |
| AM-03 · Native 4.0 catalogue and viewpoints | Verify the metamodel against the specification and owner-supplied schemas. Build native Enterprise Objects, constraints, viewpoint content, built-in mappings and explicit remapping. Preserve existing 3.2 choices. |
| AM-04 · Native 4.0 editor and exchange | Implement native rendering, validation, creation from Dependencies, editing, import, export, examples, inventory Sync and native MCP operations. Round-trip a 4.0 model without rewriting any 3.2 model. Follow the [version roadmap](2026-12-14-archimate-versions-design.md). |
| AM-05 · System of Record | Represent the authoritative application for each data object in native modelling. Check the existing Data Modeller `dataOwnership` master designation first. Keep ownership independent of CRUD and generic type mappings. |
| AM-06 · Relationship multiplicity | Capture and validate cardinality at both ends and preserve it during editing and exchange. |
| AM-07 · Native 4.0 relationship matrix | Validate allowed endpoint pairs and direction. Explain direct versus derived relationships when proposing choices. |
| AM-08 · Derivation engine | Explain the paths behind inferred relationships and keep them separate from recorded inventory links. |
| AM-09 · Review upstream 4.0 shapes and semantics | Compare all adopted shapes, mappings, relationship meanings and directions against the applicable specification and reference examples. Document discrepancies and test cases before native Studio 4.0 uses these decisions. See the [review checklist](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#review-of-upstream-40-shapes-and-semantics-am-09). |
| AM-10 · Relationship mapping by card subtype | Allow the same inventory relation type to map differently by source subtype, target subtype or both. Verify that unrelated subtypes retain their type default. See the [mapping checklist](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#future-relationship-mapping). |
| AM-11 · Mapping for a single inventory relation | Allow a mapping on one inventory relation ID. Verify that other records of the same type, including parallel links between the same cards, keep their mappings. See the [mapping checklist](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#future-relationship-mapping). |

### Post-sync card approval workflow

- [ ] **AP-01 · Configurable approval workflow.** Let administrators configure designated approvers by card type and subtype, send approval requests and outcome notifications, and optionally prevent users from approving their own changes. Specify how to handle missing approvers, inherited assignments and conflicting rules before implementation. Cover UI, API, bulk operations and MCP consistently. Preserve existing status notifications in the meantime. This item is separate from the built-in defaults in the current sync.

### Checks and decisions after the sync

Track these follow-ups separately from the eleven ArchiMate epics and AP-01. The owner has not scheduled or authorized them for implementation.

- **3.2 review and 4.0 comparison.** Use the [reference index](2026-12-15-upstream-sync-design-assets/archimate-to-be.md#modelling-references) to check existing 3.2 behaviour, document differences and convert confirmed gaps into test cases for the relevant epic.
- **Migration cleanup.** Retire obsolete mapping columns in a later release only after compatibility and recovery checks pass.
- **API convergence.** After native 4.0 is implemented and tested, decide whether to unify the API and MCP contracts. The current decision keeps them separate.
- **Extension migration after the sync.** Bring What-if Analysis, Organization and SWOT Analysis into AREA. Specify and validate each migration separately under [section 4.1](#41-extension-sdk-compatibility-and-migration-approved). Preserve existing analyses, scenarios and references. Disable each original extension only after its replacement passes verification. No extension data migrates into core in this sync. The schema migrations above still apply.

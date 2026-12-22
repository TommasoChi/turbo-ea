# AREA · Upstream sync through 2.247.1

**Implementation scope · 22 December 2026.** The owner approved decisions 1–7, including the concurrent administrator checks in section 6, and the three cross-cutting decisions below. The owner delegated conservative implementation through merge. The two read-only cases in section 5 follow the existing independent permissions.

| Reference | Revision |
| --- | --- |
| AREA 2.249.0 | [3b5c38d80](https://github.com/TommasoChi/turbo-ea/commit/3b5c38d8024387bc032f57f934ff3096804ff29b) |
| Last integrated upstream | `44ad51e20` |
| Upstream 2.247.1 | [12 commits through c9145875a](https://github.com/vincentmakes/turbo-ea/compare/44ad51e20...c9145875a) |

Preserve AREA customisations and existing data. Evaluate subsequent upstream commits separately. Version numbers refer to the respective repositories.

### Cross-cutting decisions · approved

| Topic | Owner decision |
| --- | --- |
| A. Restored approvals (§§1, 3, 4) | Restore only an explicit historical approval from an authorised transfer. New cards from LeanIX files start as drafts, regardless of `qualitySeal`. Apply the new checks to every new approval request. Community packs can only create drafts. |
| B. Obsolete subtype keys (§2) | Preserve the stored key. While choices exist, only a currently defined key earns credit or meets the requirement. |
| C. Visual scope (§§1, 2, 4) | Reuse existing controls and upstream layouts without additional mockups for the built-in settings, Subtype weight and extension administration. Require visual acceptance of all changed screens before the review chain. |

## 1. Required stakeholder roles and Data Quality

**Weighted stakeholder policy · approved.** Keep AREA’s weighted Data Quality score. Whenever a card is about to be approved, refuse approval if any required stakeholder role lacks an eligible holder. This check applies even with the required-fields switch off, no minimum score and zero stakeholder weight.

### What changes

- Use the active role definitions for the card type. Each unarchived required role needs at least one directly assigned user whose account is active and whose access has no expiry or expires strictly after the check. Inherited permissions and organisation visibility do not fill a role. A second eligible holder suffices if another is ineligible. A person may cover several roles. Preserve existing rules for assigning and replacing holders, including position-specific rules.
- Read current assignments and eligibility when checking readiness and again when approving. A cached percentage cannot establish eligibility. For callers entitled to see approval blockers, return every missing required role through the existing approval reasons, with its stable key and translated label where available. Do not expose user details. A missing role must block independently of the optional scoring policy.
- Keep the same backend decision for readiness, individual approval, bulk approval and any caller requesting a new approval at creation. See decision A for historical state restoration. Apply it consistently to the existing UI, API and MCP paths. Respect each caller’s visibility, authorisation and failure handling. A refused approval must not emit a successful approval event. No new endpoints, tools or approval rights.
- Keep the existing rules for saving drafts, rejecting, resetting and previously approved cards. This check alone does not revoke a past approval. Once all required roles are covered, the other approval checks still apply.

### Approval contract

- Reuse upstream’s additive entry in `missing_required_fields` with `kind=stakeholder_role`, the role key, label (fallback to key), `section=null` and stored translations (empty object when absent). Preserve these fields through response validation, OpenAPI and TypeScript. Existing field entries default to `kind=field`. Distinguish a role from a field with the same key. Show the translated role name and link to Stakeholders in the existing approval menu.
- Keep the existing approval errors. Mandatory links or tag groups take precedence (`approval_blocked_mandatory_missing`), otherwise report `approval_blocked_policy` for missing roles. Include all applicable reasons. Readiness reports completeness separately from authority. Reject an unauthorised approval without revealing hidden data. Check role coverage even on the current fast path that skips optional score checks.
- For an authorised single approval, preserve the current status on refusal. For bulk creation with requested `APPROVED`, preserve [per-row handling](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/card_write_service.py). For an otherwise valid row, a refused approval leaves the card in `DRAFT`. Return the requested status and the applicable reason in `approval_blocked`. Keep creation failures and successful approvals independent. Keep the existing MCP tools `transition_card_lifecycle` and `create_cards_bulk` and their error and result formats. Check `approval_refused` in the transition preview and confirmation and `approval_blocked` on the downgraded bulk row. Check a mixed batch and one role sharing a key with a custom field.

**Bulk creation · approved.** Preserve [AREA’s response contract](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/approval_gate.py) in the API and [MCP](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/mcp-server/turbo_ea_mcp/server.py). For a caller allowed to create the card but not to approve it, return `requested=APPROVED` and `code=approval_permission_missing` even if requirements are missing. Keep `missing_relations`, `missing_tag_groups` and `missing_required_fields` empty and `data_quality` null in that refusal. Do not evaluate approval blockers for this row. Normal card scoring still applies. If the caller can approve, return the applicable blockers under sections 1 and 2.

Verify the same mixed batch in API and MCP preview and submission, with unchanged inputs and permissions. Include one permission refusal, one authorised policy refusal and one successful approval. Expect two downgrades, no creation failures, no persisted changes in preview and two drafts plus one approved card on submission. MCP passes through the backend’s per-row decisions without recomputing permissions or adding details.

### Approval menu · owner decision

Reuse the upstream approval menu for missing stakeholder roles without a dedicated mockup. Decision C in the cross-cutting decisions also covers the other affected screens.

For visual acceptance, capture the menu, missing-role refusal and successful retry after assignment with synthetic data on an isolated stack, in both themes on desktop and, where supported, mobile. Confirm that the role link takes the user to Stakeholders, the score stays weighted and only a successful transition sends the usual notification.

### What stays the same

AREA gives the stakeholder group **one weighted contribution**. If required roles exist, all must have eligible holders to earn that contribution. One missing role and three missing roles lose the same weight. Weight zero excludes the contribution from the calculation. The breakdown still identifies missing roles. With no required roles, retain the existing `counts_for_quality` behaviour. Other causes of zero quality, including empty mandatory custom fields, retain their current semantics.

Reuse [AREA’s role flag from migration 206](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/alembic/versions/206_required_stakeholder_roles.py) and the existing per-type settings. Keep `is_required` as the single source of truth. Preserve configured values and administrator overrides. Upstream migration 190 adds `required` for the same purpose. AREA already uses [190 for document permissions](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/alembic/versions/190_document_comment_permissions.py). Exclude that duplicate upstream migration and column. This decision needs no additional database flag. Preserve the existing migration chain and verify upgrade and fresh installation.

### Acceptance examples

Assume an authorised approver and no other blockers unless stated. The sample Application has 80 points from completed fields and links and 20 possible points for stakeholders. Its required roles are Responsible, Technical Application Owner, Business Application Owner and Cost Controller. These are factory defaults. The live configuration governs each card.

| Situation | Expected quality | Approval |
| --- | --- | --- |
| All four roles covered | 100% | Allowed |
| Cost Controller missing, threshold 70% | 80% | Blocked, identify Cost Controller |
| Two roles missing, both optional approval checks off | 80% | Blocked, identify both roles |
| Only holder inactive or access expires at the time of approval | 80% | Blocked, identify the affected role |
| Stakeholder weight set to zero, one role missing, all other factors complete | 100% | Blocked |
| Missing role filled between attempts | 100% | Allowed after rechecking other conditions |
| Role archived, all remaining required roles covered | 100% | Archived role does not block |
| No required roles | Existing weighted calculation | No additional blocker |
| Complete roles, missing mandatory relation or insufficient permissions | Existing calculation | Existing refusal still applies |

Also verify an expiry between readiness and approval, multiple holders, translated reasons, consistent results across callers and unchanged scores in reports and dashboards. For an already approved card, losing a holder does not by itself trigger a status transition. Check both the calculated breakdown and the persisted score after the normal recalculation.

Engineering references include the [scorer](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/data_quality.py), [eligibility predicate](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/core/user_eligibility.py), [approval gate](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/approval_gate.py), [holder protection](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/stakeholder_service.py) and [score tests](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/tests/services/test_data_quality.py). Upstream’s [scorer](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/data_quality.py) zeroes the entire score. Its [approval evaluation](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/approval_gate.py) checks missing roles only with an active policy. Preserve AREA’s weighted policy and independent approval checks in both places.

## 2. Description, Lifecycle and Subtype

**Weighted built-in policy · approved.** Adopt the [upstream metamodel controls](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/docs/admin/metamodel.it.md#required-built-in-attributes). AREA keeps its weighted score and blocks a new approval whenever an applicable required built-in is missing. Administrators set each requirement independently per card type. All three default to off.

| Attribute | Filled when | Applicability of the requirement | Weight |
| --- | --- | --- | --- |
| Description | The text contains a non-whitespace character | Suspend while the section is hidden | Preserve the configured weight and existing default |
| Lifecycle | At least one date is set for Plan, Phase In, Active, Phase Out or End of Life | Suspend while the section is hidden | Preserve the configured weight and existing default |
| Subtype | A subtype is selected | Suspend when the type has no subtypes | Configurable per card type, default **0** |

### Configuration and scoring

- Store the required keys in `section_config.__required` using the upstream validation. Disable activation of inapplicable requirements, allow clearing them and retain an existing requirement across temporary suspension. Reuse existing metamodel permissions, subtype visibility rules and the upstream approval menu with links to the relevant controls.
- Add a Subtype weight to the Data Quality panel using the existing weight controls. Store it as `section_config.__dataQuality.subtype`. A missing value must read as zero in the backend, UI and imported configurations. The other built-in weights still default to one. No new column or historical score rewrite is needed for these defaults. Preserve other settings on save and workspace round trips.
- When the weight is positive and the card type defines subtypes, include Subtype once in the total possible weight and credit it once when filled. With zero weight or no defined subtypes, omit it from both numerator and denominator. Keep existing Description and Lifecycle scoring. Use the same breakdown, persisted score, reports and dashboard values. Apply normal type-scoped recalculation when scoring inputs change.
- Required and weighted are independent. A missing built-in loses only its applicable weight. At approval time it blocks if required and applicable, including at weight zero, with both optional policy switches off or with the threshold already met. An optional omission can still lower the score below the configured threshold. Keep current mandatory custom field behaviour, draft saves, existing approvals, rejection and reset unchanged.
- Apply section 1’s readiness, approval, bulk, API and MCP rules. Distinguish `kind=builtin` from `field` and `stakeholder_role` even with identical keys. Report all applicable reasons together. Readiness and submission use current settings. Verify the three controls, translated reasons and navigation in both themes with synthetic data on an isolated stack.

### Subtype edge cases and visual checks

- Use the same presence check for scoring and approval. A selection counts only if it is a non-blank key among the type’s currently defined subtypes. Blank or obsolete values receive no credit and an applicable requirement stays unmet. This is stricter for legacy data than upstream’s non-empty value check. Keep stored data intact and preserve the existing DataObject validation on write.
- Refresh the breakdown and stored scores when a positive Subtype weight becomes applicable or stops applying. Test adding the first subtype and removing the last even without hidden fields or optional relations. The [current metamodel comparison](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/api/v1/metamodel.py) skips such changes. If checking declared keys, account for changes to the set of valid keys too. A label-only change does not alter credit.
- Reuse existing and upstream layouts without additional mockups for built-in settings, the Subtype weight and extension administration, including origin badges and installation dialogs where enabled. Visual acceptance remains mandatory for the changed screens. Check save, suspension, reactivation, refusal and successful retry on desktop and, where supported, mobile.

### Acceptance examples

Assume all other checks pass. Each example uses relative weights.

| Example | Expected result |
| --- | --- |
| Existing type, no new settings | No new blockers and unchanged quality |
| Required Description contains spaces only, weight 10, remaining 90 filled | 90%, approval blocked |
| Required Lifecycle empty, weight 0, remaining factors complete | 100%, approval blocked. One phase date satisfies the requirement |
| Required Subtype missing, type has choices, weight absent or zero | 100% if otherwise complete, approval blocked |
| Subtype missing, weight 5, remaining 95 filled | 95%, blocked if required. If optional, the normal threshold applies |
| Type has no subtypes, stored weight 5 and requirement enabled | Exclude Subtype entirely. The stored setting alone cannot block approval |
| Hidden required Description or Lifecycle | Suspend the requirement until visible again. Preserve the existing weighted calculation |
| Required role and required built-in both missing | Show both reasons. Neither omission forces the entire score to zero |

## 3. User deletion and platform migration

**Approved.** Adopt both upstream corrections. Record one history entry per actual assignment change and recalculate weighted quality once per distinct affected card per operation. Preserve AREA’s permissions, user and card locks, transaction boundaries and scoring rules from sections 1 and 2.

### User deletion

For [single and bulk deletion](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/api/v1/users.py), preserve the existing user audit and capture the assignments of users actually being deleted under AREA’s existing locks. Record `stakeholder.removed` with the card, role, holder and acting user before the account deletion cascades. Use the existing [stakeholder event format](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/stakeholder_service.py) and history visibility rules. Retain the existing post-flush rescore instead of adding a second call from upstream. Deactivation and expiry do not remove assignments. Preserve current account safeguards and the existing behaviour when rollback encounters a deleted user.

### Platform migration

In the [subscription pass](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/migration/apply.py) for external platform migration (currently LeanIX), record `stakeholder.added` for every new assignment with the actor, role, holder and migration source. Collect the distinct affected card IDs and use [AREA’s batch scorer](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/data_quality.py) after the additions are visible in the transaction. Preserve identity resolution and skip semantics. Keep Excel inventory import unchanged. The subscription history correction does not change ordinary workspace transfer.

**Decision A · approved.** Preserve an explicit historical `approval_status=APPROVED` only where an authorised restore path already accepts it, including the [workspace importer](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/workspace_io/applier.py). Retain the existing handling of other statuses. A restore sends no new approval notification. A later request for approval must pass the live checks. Bulk creation and Community packs never qualify for this exception.

Keep [LeanIX staging](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/migration/staging.py) unchanged. A new card from a LeanIX file starts as `DRAFT`. Never derive an approval from `qualitySeal`, even if its value is `GREEN` or `APPROVED`. Updating an existing card through LeanIX leaves its approval status unchanged.

Verify both paths separately. Process a synthetic LeanIX workbook through parsing, staging and persistence, covering new and existing cards with a missing seal, `GREEN` and `APPROVED`. Separately verify an authorised transfer carrying an explicit historical approval. A test starting with a prepared payload alone cannot verify the file import.

Apply [AREA’s lock order](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/.claude/rules/card-read-scope.md) to new assignments during migration. Coordinate earlier passes in the same transaction so that users are locked before cards, each group in ID order. Verify a concurrent user deletion cannot leave a committed assignment change without its corresponding history. Keep the existing import exemption from the last-holder rule.

In both paths, keep assignment changes, card history and stored scores consistent in the same transaction. Exclude skipped, duplicate, unresolved, failed or rolled-back changes. An empty change set requires no rescore. Do not trigger an inventory-wide recalculation. A role change can leave the number unchanged and still needs its own history entry. Reuse upstream tests with the fork’s weighted expectations.

| Acceptance scenario | Card history | Recalculation |
| --- | --- | --- |
| One deleted user held two roles on the same card | Two removals | Once for that card |
| Two deleted users held one role each on the same 50 cards | 100 removals | 50 distinct cards |
| 300 new LeanIX assignments across 100 cards | 300 additions with migration source | 100 distinct cards |
| Repeat the same import or skip all rows | No new entries | None |
| Refused deletion or transaction rollback | No persisted assignment events | No persisted score changes |

## 4. Self-built extensions, Store and Community

**Decision 4.5 · approved.** Adopt the upstream extension capabilities. Keep signed internal extensions available. All external extension distribution channels default to off. This decision covers extension distribution and does not change networking for unrelated AREA features.

### Distribution and trust

| Channel | AREA default | Expected behaviour |
| --- | --- | --- |
| New internal extensions | Available to authorised operators with configured trust | Upload a signed `.teax` through the existing administration flow. Require a `local-` identifier and a matching internal public key. No Store access or licence is required. |
| Existing internal extensions | Preserve compatibility | Check the package identity, signer, installed data, grants, routes and upgrade path before transitioning. Do not silently rename, duplicate, disable or reinstall an existing extension. |
| Official Store | Off | Keep AREA’s empty `EXTENSION_STORE_URL`. No catalogue, downloads, reachability checks, remote release notes, licence portal requests or scheduled Store notices. |
| External vendor file uploads | Off | Reject new external vendor packages and updates through manual upload or direct API even when signed. Preserve existing installs and entitlements. Recognise legacy internal packages by verified identity and signer, including internal keys historically in AREA’s vendor map. |
| Community catalogue | Off | Set `EXTENSION_COMMUNITY_URL` to an empty default in the backend and Compose. Keep Helm and example configuration consistent. No index reads, downloads or remote withdrawal checks. |
| Community data packs | Off, including manual import | Refuse installation even for a signed file when the channel is disabled. A hidden catalogue alone cannot enforce this. |
| Third-party publishers | Off, including manual import | No publisher trust by default. An internal key cannot authorise an external publisher or its reserved `local-<publisher>--<name>` namespace. |

Use upstream’s [self-built extension model](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/docs/admin/extensions.md#self-built-extensions) and [signer rules](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/extensions/bundle.py#L347-L395). Only public keys belong in `EXTENSION_LOCAL_PUBLIC_KEYS`. Keep private signing material outside the application. Scope new internal keys to internal packages. They cannot sign licences. Retain signature and origin checks at installation and backend startup, preview, permission grants, audit and data protections. Internal package installation is distinct from document uploads on cards.

AREA has [additional trust entries](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/core/extension_signing.py). Test existing internal packages before changing their trust path. A change of identifier can create a second installation. Preserve existing grants and data and report unverified packages explicitly. The decision does not authorise migrating or changing a live installation.

### Agent's calls · cross-feature safeguards

- Ordinary [workspace transfers](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/.claude/rules/workspace-transfer.md) keep `StakeholderRoles.is_required`, position role validation and selective recalculation. Apply explicit true and false. When the flag is absent, preserve it on update and default it to false on insert. Do not introduce a second role flag.
- If Community is explicitly enabled, retain upstream’s append-only restrictions. Adapt its package validation and import rules to AREA’s `is_required`. Do not allow either spelling of the required flag to impose a requirement. Force `is_required` and `is_position_role` to false for newly imported Community roles. Classify every AREA column on permitted sheets in the [upstream classification test](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/tests/services/test_append_only_columns.py), including the fork’s additional fields. Preserve existing rows. Reject unapproved sheets. Community cards always start as drafts.
- A Community contribution must skip adding the first subtype to an existing type when that would activate a suspended requirement or a positive Subtype weight. With a trusted internal extension, apply section 2’s normal recalculation when adding, removing or restoring subtype choices affects scoring. Preserve stored keys through disable and re-enable. Verify that a label change alone does not cause a rescore.
- Preserve the existing manual installation path for trusted internal packages. Verify the default UI does not offer disabled external channels. Use synthetic packages and mocked catalogues for any enabled-channel visual checks.

### Acceptance checks

- With no overrides, verify zero outbound Store and Community requests on startup, the installed list, catalogue access, refresh, checks in Settings and scheduled jobs. Exercise backend, Compose and Helm defaults. Check explicit empty values as well as missing settings.
- Verify that direct API calls and manual uploads enforce the same channel restrictions as the UI. Reject a Community data pack and an untrusted publisher package without changing inventory. Keep signed internal installation usable when both catalogues are off. Do not grant new permissions through the package origin.
- With the Store disabled, refuse a valid external vendor file both as a new install and as an update. Verify an existing installation still loads with unchanged rights. Check a known legacy internal package separately to avoid mistaking it for an external vendor package.
- Verify a representative signed internal package through preview, installation, restart and update on an isolated stack. Check existing packages with their original identifiers and confirm no duplicate records or lost settings. Record results separately for each package. Use synthetic data and mocked remote services.
- Preserve upstream checks for any future explicitly enabled catalogue. Free status follows the signed package version. Do not silently convert older licensed Store installations or alter existing entitlements.

## 5. UI SDK 1.48

[Upstream 1.48](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/frontend/src/lib/extensionHost.tsx#L920-L974) exposes `FieldValue`, `FieldEditor` and six field helpers. The controls consume props and return changes to the caller. They do not fetch, save or authorise card changes. The backend extension SDK remains at 1.23.

**Decision 5.4 · approved.** Upgrade the UI SDK from 1.47 to 1.48. Add the new exports to [AREA’s UI host](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/frontend/src/lib/extensionHost.tsx) while preserving existing exports, navigation groups and compatibility with 1.47 callers. Reuse [AREA’s card controls](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/frontend/src/features/cards/sections/cardDetailUtils.tsx) and preserve separate read and edit permissions for both costs and card licences. Each domain is independent. Backend authorisation remains authoritative. Verify hidden subtype fields, locked fields, custom field types and mixed access states. The field helpers do not replace the approval checks in sections 1 and 2.

### Compatibility checks

- Reuse upstream’s two controls and its [six shared helpers](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/frontend/src/lib/fieldRules.ts). All six implementations already exist in AREA’s card utilities. Extract them once and keep existing imports working. They recognise empty values, locked and mandatory fields, missing versus cleared values, subtype-hidden fields and valid URLs.
- Extend the existing host. Retain the eight AREA exports absent from the upstream host, including `DependencyGraph`, `DiagramViewer`, `ProcessDetailSidePanel`, `ProcessFlowPreview`, `useExtensionAuth`, `loadHtmlToImage`, `loadBpmnViewer` and `loadDocx`. Keep the legacy navigation groups `strategy_process` and `app_data`.
- Retain AREA’s existing UI host regressions. Add the upstream field control and helper tests plus the permission cases below. Test an unmodified 1.47 client on the new host. Package identity and signatures follow section 4.

### Costs and card licences

These are the inventory card’s costs and licence data. Extension licence entitlements are separate. Respect card and subtype visibility first. Preserve [AREA’s independent permission checks](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/services/permission_service.py) for each domain, including existing application and stakeholder grants. The SDK cannot grant access. Keep inactive extension fields, calculated fields and other locked fields read-only.

- **Costs.** Pass the effective `can_view_costs` and `can_edit_costs` separately to the existing card controls where applicable. The new SDK wrappers must deny access when the effective flags are missing. Preserve existing internal component defaults for legacy callers. Missing read authority must not reveal a value. Editing requires both authorities, subject to existing field restrictions.
- **Card licences.** Keep the [licence API](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/api/v1/card_licenses.py) and its dedicated controls. Preserve `licenses.view` and `licenses.edit` semantics through `license_permissions`, the server’s `can_edit` response and write checks. Never infer licence rights from cost flags or vice versa. A new generic field editor must not create another path to licence data.
- **Enforcement.** Verify restricted data is absent from unauthorised responses, including history, and dedicated cost and licence endpoints reject unauthorised writes. For generic card saves, keep the [mixed-field contract](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/tests/api/test_card_patch_cost_fields.py). Without cost edit authority, discard submitted cost fields on creation and preserve stored costs on update, even for empty or null attributes. Verify that permitted changes such as a new description still save. Preserve existing hidden-card responses. Unknown permissions cannot grant access. Test both card types that support licences with synthetic data.

| Effective cost rights | Effective card licence rights | Expected result for an otherwise editable card |
| --- | --- | --- |
| None | None | Neither domain visible or editable |
| View | None | Costs read-only, licences hidden |
| None | View | Costs hidden, licences read-only |
| Edit | None | Costs editable, licences hidden |
| None | Edit | Costs hidden, licences editable |
| View | Edit | Costs read-only, licences editable |
| Edit | View | Costs editable, licences read-only |
| View | View | Both read-only |
| Edit | Edit | Both editable within the existing rules |

For each domain also verify that an edit grant without effective visibility permits neither reading nor writing. Exercise existing 1.47 integration paths and the 1.48 controls without exposing new sensitive payloads.

## 6. Last Login and administrator safeguards · approved

**6.1 Session activity.** AREA currently records sign-ins. [Upstream](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/services/session_activity.py) also advances `last_login` on authenticated `/auth/me` and `/auth/refresh` requests when the previous timestamp is absent or at least five minutes old. MCP connection tokens are excluded. An open browser tab can refresh without human interaction. The [admin dashboard](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/api/v1/reports.py) uses that timestamp for enabled accounts active within 30 days and those with no recorded login or one older than 90 days. **Decision 6.1.** Adopt upstream’s session-based meaning without adding polling or a database column. Keep the existing label and include the [upstream manual clarification](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/docs/admin/users.it.md). The timestamp alone cannot prove a fresh sign-in or human interaction.

**6.2 Administrator changes · approved.** Adopt [upstream’s distinction](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/app/api/v1/users.py#L194-L206) between active and disabled administrators. AREA additionally protects the last active **permanent** administrator. Only an account with `role=admin`, `is_active=true` and `access_expires_at IS NULL` counts. Local and SSO accounts qualify on the same terms. An administrator with an expiry never counts towards this minimum, even before expiry or while awaiting hourly deactivation.

Apply the same post-change check to [individual and bulk changes](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/api/v1/users.py) and [directory role mapping at sign-in](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/backend/app/api/v1/auth.py). Prevent deletion, deactivation or demotion that would remove the last qualifying administrator. For directory mapping, retain the existing last-admin refusal and audit behaviour. Keep the existing rules for managed roles, self-actions, bulk deletion (skip the caller and active accounts), the last administrator record and the stakeholder handling in section 3. Preserve recovery of an instance already lacking a permanent administrator. Never prevent temporary access from expiring or being revoked.

[Rescue Access](../../admin/ops-api.md) is a separate, optional managed-deployment mechanism. Enabling SSO does not provision a temporary administrator. This sync neither enables Rescue Access nor introduces new accounts, schema changes or UI controls. External identity-provider access policies remain outside AREA’s control.

**Acceptance.** Keep AREA’s sign-in, session and refresh protections. Test missing timestamps, requests before and exactly at five minutes, MCP tokens and the dashboard’s existing 30/90-day rules. Verify that a disabled administrator can be deleted individually or in bulk, or demoted individually, while one permanent administrator remains. Verify both local and SSO administrators. With just one qualifying administrator, repeat removal attempts with a valid temporary administrator, an expired one still flagged active and a deactivated one. Every attempt against the last permanent administrator must fail. Confirm the directory mapping preserves that role and a second qualifying administrator allows the otherwise authorised change. Retain the stakeholder history and recalculation checks from section 3.

**Concurrency · approved.** Starting with two qualifying administrators, concurrent changes must leave at least one active permanent administrator, even when a temporary administrator exists. Test overlapping individual, bulk and directory role changes on different accounts. Counting administrators in independent transactions alone is insufficient.

## 7. Dependencies, code quality, Docker Scout and CI · approved

These decisions cover the 12 upstream commits in scope. Retain AREA’s quality thresholds and release requirements.

**Delivery order.** The numbers below group related changes. Section 7.5 defines which CI jobs run and what belongs in the PR template. Update the English manual alongside each affected feature. Before opening the PR, run `/translate` for the other nine languages. Then `docs-keeper` runs `./scripts/docs/docker-docs.sh all` and verifies affected screenshots with synthetic data on an isolated stack. Complete the pre-PR tests and reviews in the order defined in [AGENTS.md](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/AGENTS.md). Open the PR with its merge assessment and monitor the resulting CI checks. Recheck affected documentation and translations after any relevant corrections.

| Topic | Approved integration and verification |
| --- | --- |
| 7.1 Dependencies | AREA already declares Vite `^7.3.8` and locks 7.3.8. The seven changed semver entries also match AREA. Retain the fork’s lockfile. Add upstream’s explicit `setuptools>=75.0` development dependency for the offline sample extension wheel test. Keep it out of runtime dependencies. |
| 7.2 Typing and regression tests | Verify the eight mypy cases against AREA’s existing typed implementations before adopting any remaining changes. Keep the typed EOL return without adding an ignore. Preserve AREA’s map test for omitted retired cards and totals, which already avoids searching random IDs for the amount. Adapt the upstream required-field and stakeholder tests to sections 1–2. |
| 7.3 Mutation tests | Integrate [upstream’s test selection fix](https://github.com/vincentmakes/turbo-ea/commit/5cc2992f4) into [AREA’s runner](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/scripts/mutation/mutmut_scope.py). Reconsider extracted functions even when they already have some tests. Preserve changed-line selection, progress reporting and stale test cleanup. Verify PR and nightly paths, selective rechecks, cache reuse and first-run cost. |
| 7.4 Docker Scout | Apply [upstream’s warning](https://github.com/vincentmakes/turbo-ea/commit/c9145875a) only to the Scout scan step in publication and scheduled image scans. Keep credential checks, reports when available and existing blocking checks. Confirm an unavailable Scout produces a visible warning. A failed signature check or either platform’s Trivy gate must still prevent stable tags on that digest. |
| 7.5 CI and pull requests | Include changes under `scripts/extension-tools/**` and `examples/extensions/**` in backend CI selection. Check each path independently. Add upstream’s merge assessment alongside AREA’s existing PR checks and Test Plan. Keep existing CI and Sonar requirements. |
| 7.6 Documentation | Reconcile upstream manuals and translations with the approved AREA decisions. The 48-hour delay after acceptance only concerns the optional Community library. Preserve disabled external channels by default. Check all supported languages and affected links. |

**Merge rehearsal.** A three-way text comparison of 18 selected files at the pinned revisions found five conflicting files. Preserve AREA’s typed implementations in `eol.py`, `dashboard_query.py` and `dashboard_service.py` and its retired-card behaviour in `test_dashboards_places.py`. In `.github/SECURITY_PIPELINE.md`, retain the two blocking platform scans and tagging sequence and add the Scout warning.

**CI compatibility.** The [upstream Scout test](https://github.com/vincentmakes/turbo-ea/blob/c9145875a/backend/tests/services/test_scan_workflow_scout_observer.py#L76-L80) assumes one Trivy gate in each workflow. Check both `linux/amd64` and `linux/arm64` in AREA’s publish workflow, resolving the shared `&critical_scan` and `*critical_scan` settings. Keep the single scheduled gate. Assert effective exit code 1 on every gate and allow only the Scout scan to continue on error. Extend the existing CI filter test without dropping AREA’s paths.

**Project rules for the sync.** Keep AREA’s protected guidance intact until the owner authorises precise edits. Reconcile upstream changes in `CLAUDE.md`, `.claude/rules/extensions-backend.md`, `.claude/rules/extensions-ui.md` and `dev/ARCHITECTURE.md` under that rule. Maintain parity with `AGENTS.md`. The product sync takes one minor version bump in `VERSION` with a matching dated `CHANGELOG.md` entry. Recheck the target against main before release. This specification alone changes no product version and grants no publication authority.

## Feature map coverage

[Capability relationships](https://github.com/TommasoChi/turbo-ea/blob/3b5c38d8024387bc032f57f934ff3096804ff29b/.claude/rules/feature-map.md) for cards, card page, metamodel, stakeholders, quality, users, history, platform migration, settings, deployment, extensions, costs and licences. Additional platform checks follow the same contract.

| Feature | Related feature | What changes, or why nothing |
| --- | --- | --- |
| 1 Cards & inventory | 10 Costs | Approval does not edit cost items or their visibility. |
| 1 Cards & inventory | 27 Calculations | Keep calculation triggers independent of approval refusals. |
| 1 Cards & inventory | 8 Data quality & flags | Separate weighted quality from required role and built-in blockers. |
| 1 Cards & inventory | 6 Org chart & cones | Retain organisation scope and visibility checks. |
| 1 Cards & inventory | 17 Data Modeller | No changes to archive or deletion flows. |
| 1 Cards & inventory | 12 PPM / Initiatives | Initiative dates stay under PPM control. |
| 1 Cards & inventory | 29 Notifications | Do not announce a refused approval as successful. |
| 1 Cards & inventory | 42 Extensions | Preserve extension fields and lifecycle definitions. |
| 1 Cards & inventory | 4 Relations | Keep mandatory relation checks in addition to the role check. |
| 1 Cards & inventory | 9 Global search | No search ranking changes. |
| 1 Cards & inventory | 35 Audit & history | Record actual assignment changes and avoid entries for refused transitions. |
| 2 Card page | 13 BPM | Process flow approval remains separate. |
| 2 Card page | 12 PPM / Initiatives | Use the same card decision when opened from an initiative. |
| 2 Card page | 23 ADR & SoAW | Decision and work statement tabs remain independent. |
| 2 Card page | 24 Risk Register | No risk changes. |
| 2 Card page | 25 TurboLens & Compliance | No changes to compliance findings. |
| 2 Card page | 21 Reports | Dependency rendering remains unchanged. |
| 2 Card page | 10 Costs | Preserve cost visibility, editing and redaction in card and SDK controls. |
| 2 Card page | 11 Licensing | Keep the dedicated licence read and edit decisions independent of costs. |
| 2 Card page | 26 EOL | Keep EOL indicators independent. |
| 2 Card page | 8 Data quality & flags | Preserve the weighted breakdown while explaining the approval refusal. |
| 2 Card page | 27 Calculations | Keep calculated fields read-only. |
| 2 Card page | 30 Live updates | Re-evaluate current eligibility even if the page is stale. |
| 2 Card page | 4/5/7/28/29/31/35 Relations, Stakeholders, Tags, Todos, Comments, Resources, History | Use existing stakeholder assignments and preserve the other sections. |
| 2 Card page | 42 Extensions | Retain existing tabs, add the 1.48 controls and reuse field rules. |
| 3 Metamodel admin | 16 ArchiMate | Retain per-subtype mappings when saving built-in settings. |
| 3 Metamodel admin | 8 Data quality & flags | Configure the Subtype weight and use zero when absent. Rescore affected types. |
| 3 Metamodel admin | 21 Reports | Preserve filter visibility settings. |
| 3 Metamodel admin | 12 PPM / Initiatives | Keep timeline mappings and date ownership. |
| 3 Metamodel admin | 32 Web portals | Keep portal filter defaults. |
| 3 Metamodel admin | 10 Costs | Retain cost field definitions and access rules. |
| 3 Metamodel admin | 15 Catalogues & principles | Leave catalogue and principle imports unchanged. |
| 3 Metamodel admin | 6 Org chart & cones | Keep cone settings independent of the subtype requirement. |
| 3 Metamodel admin | 42 Extensions | Preserve contributed subtypes and fields on metamodel saves. |
| 13 BPM | 3 Metamodel admin | Keep BPM relation identifiers unchanged. |
| 16 ArchiMate | 3 Metamodel admin | No mapping or colour changes. |
| 25 TurboLens & Compliance | 3 Metamodel admin | Preserve existing metamodel references. |
| 40 Custom locales | 3 Metamodel admin | Localise built-in controls and refusal messages. |
| 3 Metamodel admin | 5 Stakeholders | Reuse the existing required-role switch and stored values. |
| 4 Relations | 8 Data quality & flags | Keep the scoring of applicable relations. |
| 4 Relations | 1 Cards & inventory | Lifecycle maintenance does not initiate a new approval. |
| 5 Stakeholders | 8 Data quality & flags | Rescore after changes and recheck the missing roles before approval. |
| 5 Stakeholders | 6 Org chart & cones | Preserve existing position and assignment rules. |
| 5 Stakeholders | 33 Users & auth | Preserve role permissions and validate account state and expiry. |
| 6 Org chart & cones | 1 Cards & inventory | Cone changes do not bypass visibility checks. |
| 7 Tags | 8 Data quality & flags | Preserve tag scoring and mandatory groups. |
| 8 Data quality & flags | 5 Stakeholders | Use eligible holders of unarchived required roles. |
| 8 Data quality & flags | 3 Metamodel admin | Respect configured weights, with a zero default for Subtype. |
| 9 Global search | 1 Cards & inventory | Opening a card through search grants no approval rights. |
| 10 Costs | 2 Card page | The same readiness applies from the cost panel. |
| 12 PPM / Initiatives | 1 Cards & inventory | Keep initiative writes independent of card approval. |
| 12 PPM / Initiatives | 2 Card page | The embedded page uses the shared decision. |
| 15 Catalogues & principles | 1 Cards & inventory | Existing catalogue creation defaults remain unchanged. |
| 17 Data Modeller | 1 Cards & inventory | Ordinary modelling writes do not request approval. |
| 21 Reports | 8 Data quality & flags | Reports retain the weighted score. |
| 22 Dashboards | 8 Data quality & flags | Preserve defaults. Reflect deliberate weight changes in aggregates. |
| 22 Dashboards | 1 Cards & inventory | Workspace listings keep current visibility. |
| 25 TurboLens & Compliance | 1 Cards & inventory | Ordinary card writes remain separate from approval. |
| 26 EOL | 8 Data quality & flags | Preserve flag definitions. |
| 27 Calculations | 8 Data quality & flags | Preserve rescoring after calculations. |
| 28 Surveys & Todos | 5 Stakeholders | Survey targeting keeps existing role semantics. |
| 28 Surveys & Todos | 1 Cards & inventory | Survey updates do not grant approval. |
| 28 Surveys & Todos | 8 Data quality & flags | Preserve stale-card rules. |
| 30 Live updates | 1 Cards & inventory | No new events or subscriptions. |
| 32 Web portals | 5 Stakeholders | Portal filters remain unchanged. |
| 33 Users & auth | 8 Data quality & flags | Retain the existing single rescore on user deletion and check expiry at decision time. |
| 41 AI & ServiceNow | 1 Cards & inventory | Existing integrations cannot bypass approval checks. |
| 42 Extensions | 1 Cards & inventory | Retain extension grants and prevent any approval bypass. |
| 36 Workspace transfer | 16 ArchiMate | Keep native version, viewpoint, local mapping and Enterprise Object checks on normal imports. |
| 36 Workspace transfer | 18 Diagrams | Preserve diagram kind and version checks. Community packs cannot add unauthorised sheets. |
| 36 Workspace transfer | 5 Stakeholders | Retain AREA role settings and round-trip built-in requirements and weights. Preserve explicit historical approvals under decision A. |
| 38 Excel | 1 Cards | Preserve import behaviour and existing approval boundaries. |
| 39 REST | 1 Cards | Keep existing clients compatible and document any reason payload changes. |
| 43 MCP | 1 Cards | Preserve per-row backend decisions. Show missing roles and built-ins only when authorised. Permission refusals carry no blocker details. |
| 40 Locales | 5 Stakeholders | Reuse translated role labels with the existing fallback. |
| 45 Manual | 33 Users & auth | Explain what an open browser session means for Last Login. |
| 33 Users & auth | 21 Reports | Preserve admin dashboard time windows and enabled-account filters when session activity updates the timestamp. |
| 30 Live updates | 43 MCP | Preserve stream session checks. MCP activity cannot advance Last Login. |
| 40 Custom locales | 41 AI features | The manual translation workflow leaves the runtime translation provider unchanged. |
| 43 MCP | 33 Users & auth | A token carrying `msid` must never advance Last Login. |
| 45 Manual | 8 Data quality | Explain why a high score can coexist with a blocked approval. |
| 26 EOL | 35 Audit & history | Keep EOL audit events unchanged. |
| 27 Calculations | 35 Audit & history | Preserve calculation batch history. |
| 32 Web portals | 33 Users & auth | No portal authentication changes. |
| 33 Users & auth | 40 Custom locales | Preserve language validation. |
| 37 Platform migration | 10 Costs | Retain imported cost total recomputation. |
| 37 Platform migration | 12 PPM / Initiatives | Keep existing timeline constraints. |
| 33 Users & auth | 35 Audit & history | Record each assignment removed by an actual deletion. Preserve the directory audit when the last permanent administrator is retained. Session renewal alone is not a new sign-in event. |
| 37 Platform migration | 5 Stakeholders | Record new assignments and their source. Importing assignments or a LeanIX quality seal never grants approval. |
| 37 Platform migration | 8 Data quality & flags | Rescore distinct affected cards after the pass. |
| 6 Org chart & cones | 34 Settings | Keep cone settings independent of distribution channels. |
| 12 PPM / Initiatives | 34 Settings | Preserve PPM configuration. |
| 34 Settings | 10 Costs | No fiscal-year changes or cost recomputation. |
| 34 Settings | 41 AI features | Keep AI provider settings separate. |
| 34 Settings | 29 Notifications | Preserve email configuration. No external catalogue notices by default. |
| 34 Settings | 42 Extensions | Skip disabled catalogue reachability checks and announcements. |
| 30 Live updates | 44 Deploy | No change to replication or watch registry. |
| 11 Licensing | 42 Extensions | Preserve core licensing data and grants. |
| 29 Notifications | 42 Extensions | Retain installed channel contracts. |
| 31 Documents & resources | 42 Extensions | Preserve extension-owned resource isolation. |
| 41 AI & ServiceNow | 42 Extensions | Keep extension lifecycle restrictions. |
| 42 Extensions | 36 Workspace transfer | Preserve pack preview and reject disabled origins before applying data. |
| 42 Extensions | 23 ADR & SoAW | Preserve draft decision bridge. |
| 42 Extensions | 24 Risk Register | Keep risk grants and bridge methods. |
| 42 Extensions | 28 Surveys & Todos | Preserve survey and todo events. |
| 42 Extensions | 18 Diagrams | Preserve the diagram gateway. |
| 42 Extensions | 16 ArchiMate | Retain version and permission checks. |
| 42 Extensions | 43 MCP server | Preserve existing tool contracts and grants. |
| 44 Deploy | 42 Extensions | Align backend, Compose and Helm defaults for trust and external channels. |
| 4 Relations | 10 Costs | Preserve cost redaction on relation attributes. |
| 10 Costs | 32 Web portals | Keep existing portal filtering and provider hierarchy. |
| 10 Costs | 11 Licensing | Shared spreadsheet size checks confer no permission. |
| 10 Costs | 36 Workspace transfer | Keep shared import size checks. |
| 10 Costs | 4 Relations | No change to provider candidates. |
| 11 Licensing | 10 Costs | Shared grouping must not share access decisions. |
| 12 PPM / Initiatives | 10 Costs | Preserve PPM cost restrictions and redaction. |
| 13 BPM | 10 Costs | Keep cost visibility in process maps. |
| 21 Reports | 11 Licensing | Keep licence reporting under its own authorisation. |
| 22 Dashboards | 10 Costs | Preserve per-card authorisation before aggregation. |
| 27 Calculations | 10 Costs | Keep calculated fields locked. |
| 28 Surveys & Todos | 10 Costs | Preserve cost widget access and existing write service. |
| 28 Surveys & Todos | 11 Licensing | Preserve licence widget access and existing write service. |
| 32 Web portals | 10 Costs | Keep portal cost redaction. |
| 41 AI & ServiceNow | 10 Costs | No changes to imported cost values or recalculation. |

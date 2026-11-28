# Required stakeholder roles

## Why

Application roles are becoming narrower. Stakeholder roles can grant access and authority on a
specific card. When a card has no stakeholder in an accountable role, nobody gains that authority
from the card. The creation dialog should ask who fills those roles, and data quality should point
out gaps on cards that already exist or arrive through an integration.

## Goals

- An administrator can make a stakeholder role required for a card type in the Metamodel.
- Any authorized creator can select a user for every active required role of the new card's type.
- Card creation and submitted assignments succeed or roll back together.
- An authorized user can replace a holder in one operation. An ordinary edit cannot remove the
  last eligible holder of a required role without a replacement.
- Data quality shows which required roles are missing.

## Non-goals

- An empty required role is valid on the API. Existing importers, integrations, bulk card creation,
  extension writers and MCP card creation can still create cards without stakeholders.
- The feature does not change the additive permission model, the Organization chart, or the
  activation of visibility cones. It does not bump `UI_SDK_VERSION` or `SDK_VERSION`.
- No new mandatory database constraint across cards and stakeholders. Imported and historical cards
  can have gaps, and administrators can still archive roles and deactivate accounts.

## What exists today

- `backend/app/models/stakeholder_role_definition.py` stores each type's role permissions and
  `counts_for_quality`, `is_archived` and `is_position_role`. The role editor lives in
  `frontend/src/features/admin/metamodel/StakeholderRolePanel.tsx`.
- `GET /stakeholder-roles?type_key=` is backed by live role definitions. The metamodel JSONB
  mirror can lag behind them on existing workspaces.
- `POST /cards` creates the card in `card_write_service`. Its Organization-only
  `position_responsible_user_id` is an optional exception handled in the route. No general
  stakeholder list or creator assignment is applied there today.
- `stakeholders.py` gates assignment, update and removal with the applicable
  `stakeholders.manage` or `card.manage_stakeholders` grant. Bulk operations return per-row results.
  Survey application has a separate write path. MCP `assign_stakeholders` calls the bulk endpoint.
- `data_quality.py` computes one weighted stakeholder slot. One direct assignment to an eligible
  `counts_for_quality` role currently fills it. The scoring code already loads facts by batch.
- The `StakeholderRoles` workspace-transfer sheet has an explicit column list. Startup seeding
  inserts missing built-in roles including Cost Controller without overwriting existing definitions.

## Approach

Keep role configuration on the definition row and use it in three places. The creation dialog
prompts for required assignments, one backend policy protects existing required assignments,
and the scoring batch computes gaps from direct assignments. The role flag is metamodel data.
The built-in defaults are seed and migration data. The application treats custom and built-in roles
the same after their configuration is set.

## Requirements

### 1. An administrator can configure a required role

Add a non-null boolean `stakeholder_role_definitions.is_required` with a false server default in
the next Alembic revision. Return and accept the flag through the scoped role APIs and audit changes
through the existing role audit path. Only `admin.metamodel` can modify it. The Metamodel
Stakeholders list shows a labelled Required switch on each active role's row, styled like
`FieldEditorDialog.tsx`. Archived roles are omitted from creation and scoring requirements.

| Card type | Required role keys on a new workspace and at upgrade |
| --- | --- |
| Initiative | `responsible`, `itProjectManager`, `costController`, `businessSponsor` |
| Application | `responsible`, `technicalApplicationOwner`, `businessApplicationOwner`, `costController` |
| ITComponent | `responsible`, `technicalComponentOwner`, `costController` |
| Provider | `responsible` |
| Organization | `responsible` |
| BusinessProcess | `responsible`, `processDesign`, `processOwner` |

Add `businessSponsor` on Initiative using Observer grants plus `card.view_costs`.
`technicalComponentOwner` on ITComponent and `processDesign` on BusinessProcess take the
Technical Application Owner grants on their own types. On upgrade, set the required flag on
existing definitions for the exact type and role pairs in the table in a one-time migration.
Seed the three new roles as required wherever they are missing on their built-in types, including
in an existing workspace. Fresh default seeds use the same table. Startup leaves saved flags,
permissions, labels and archived status on existing definitions intact. The migration creates no
assignments. Seed label translations and UI strings follow the existing translation workflow.

Add `is_required` to the `StakeholderRoles` transfer schema and handle it as boolean. An
explicit true or false in the bundle is transferred. Proposed compatibility rule: a legacy
row without the column preserves the flag on an existing role and uses false for a new imported
role. Cover create, update, legacy and round-trip transfer against a populated target.

### 2. The creation dialog can submit stakeholder assignments

After choosing a type, load active definitions from `GET /stakeholder-roles?type_key=` using
the existing cancelable request hooks. Reset selections on type change and use the shared person
picker and metamodel label resolver. The dialog requires one user for each required role of the
selected type. While roles are loading, keep submission disabled. If the request fails, show a
retry action before allowing submission. Ignore stale results for a previously selected type.

For Initiative only, when `itProjectManager` is required, preselect the eligible creator in the
dialog. The creator can choose a different eligible user. Clearing the selection leaves the role
unfilled and the normal dialog validation applies. Initialization must respect a later manual
choice. The API itself never assigns the creator implicitly.

`POST /cards` accepts optional `stakeholders: [{role, user_id}]`. A missing or empty list
remains valid regardless of flags. Once the actor passes the existing create checks for the
requested type and subtype, they can submit assignments for active required roles of that type
in the same transaction. The create route grants this authority only for that new card and
for one eligible holder per required role. It covers required Cost Controller and Business
Sponsor and lets the creator choose themselves. A second holder for a required role, or any
holder for an optional role, requires ordinary assignment authority. Reject the entire create
request with `403` and `stakeholder_assignment_permission_required` when it exceeds the
creator's authority. The UI offers only required roles at creation.

Resolve roles for the requested type and validate users in bulk. Reject unknown or archived
roles, ineligible users and duplicate role/user pairs without creating a partial card.
Keep the existing Organization Admin guard and `position_responsible_user_id` as a compatible
way to submit `responsible`. Merge identical
nominations and reject conflicting values for that legacy position field. Publish events and
recalculate quality through the existing service paths within the card transaction. Actual
requests remain authoritative if the UI used stale permission or role information.

Evaluate the actor's authority and all assignments before applying grants from the new card.
New proposed grants cannot authorize other entries in the request. Existing authorization on
later stakeholder additions, changes and removals continues to apply through
`stakeholders.manage` or `card.manage_stakeholders`.

### 3. Ordinary writes keep the last holder of a required role

Before a delete or a role change removes an existing direct assignment, check whether the
active required role would go from at least one eligible holder to none. An eligible holder
is a directly assigned user who is active and whose access has not expired. Report a typed
`409` conflict with the stable code `required_stakeholder_last_holder`. Use the same policy
for single requests, each applicable bulk operation (including MCP), survey application and
the self-unsubscribe path when an admin has made Observer required. Bulk keeps its existing
partial-success contract and exposes the same conflict code and status per failed operation.
Preserve dry-run parity and apply current card read and authorization checks before reporting
assignment details.

Give authorized callers and the Stakeholders UI a single operation to replace a holder with
an eligible user in the same role, even if it has only one holder. Validate and write the
replacement in the same transaction under the same lock. A failed replacement leaves the
original holder assigned. Ordinary role changes and other edits can proceed when the role
retains an eligible holder.

Serialize competing writes on the same card using an existing transaction/lock convention and
recheck after taking the lock, including when two holders are removed concurrently. Read the
current definition when enforcing the rule. `is_position_role` assignments are exempt.
Archival, user deactivation, authoritative import and rollback keep their existing behavior.
A card that already lacks a required role remains editable and can be repaired later.

### 4. A single stakeholder slot reports missing roles

Load scoped active required roles and group the eligible direct assignments for the current card
batch in a single assignment query. The existing configurable stakeholder weight is earned only
when each required role has an eligible direct holder. A gap loses that weight and leaves the
other scoring factors intact. Report missing role keys and resolved labels through the existing
quality breakdown without exposing stakeholder identities. Cards with no required definitions
keep the current `counts_for_quality` fallback. Inherited roles grant access according to the
existing cone rules and do not fill direct assignment slots.

Use the same eligibility rule for the guard and quality. A role whose only holder is deactivated
or reaches their access expiry appears missing in the quality detail. The implementation plan
must identify how existing score refresh paths handle role and assignment edits, user deactivation
and time-based expiry, including the stored score used by inventory and reports.

## Verification and handoff

- Backend tests cover the upgrade backfill, seed idempotence, live role API and compatibility,
  create-only authority for one holder per required role including cost grants, denial of an
  additional or optional holder without the ordinary grant, rollback of all submitted writes on
  invalid input, Organization compatibility,
  last-holder protection and replacement, expiry and deactivation, concurrency, transfer and the
  quality detail/query count. Update the OpenAPI snapshot for changed contracts.
- Frontend tests cover the switch, role fetch and retry, type changes, required picks, the
  editable Initiative preselection and the submission payload. The dedicated browser agent
  verifies creation and replacement on the disposable stack. Update applicable user docs and
  translations.
- Run focused tests and guards, mypy and Ruff. Mutation runs in CI. Run the review chain and
  isolated VAPT required for the permission and migration changes. Externally write only the
  explicitly authorized GitHub PR title and description.

# Required stakeholder roles

## Why

Application roles are becoming narrower. Stakeholder roles can grant access and authority on a
specific card. When a card has no stakeholder in an accountable role, nobody gains that authority
from the card. The creation dialog should ask who fills those roles, and data quality should point
out gaps on cards that already exist or arrive through an integration.

## Goals

- An administrator can make a stakeholder role required for a card type in the Metamodel.
- A person creating a card can select a user for each required role they are authorized to assign.
- Card creation and submitted assignments succeed or roll back together.
- An ordinary stakeholder edit cannot empty a populated required role.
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
prompts for authorized assignments, one backend policy protects existing required assignments,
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

| Card type | Required role keys for a newly seeded type |
| --- | --- |
| Initiative | `responsible`, `itProjectManager`, `costController`, `businessSponsor` |
| Application | `responsible`, `technicalApplicationOwner`, `businessApplicationOwner`, `costController` |
| ITComponent | `responsible`, `technicalComponentOwner`, `costController` |
| Provider | `responsible` |
| Organization | `responsible` |
| BusinessProcess | `responsible`, `processDesign`, `processOwner` |

Add `businessSponsor` on Initiative using Observer grants plus `card.view_costs`.
`technicalComponentOwner` on ITComponent and `processDesign` on BusinessProcess take the
Technical Application Owner grants on their own types. Seed only missing definitions. A restart
preserves saved flags, permissions, labels and archived status. Seed label translations and UI
strings follow the existing translation workflow. See decision 3 for upgrade treatment.

Add `is_required` to the `StakeholderRoles` transfer schema and handle it as boolean. An
explicit true or false in the bundle is transferred. Proposed compatibility rule: a legacy
row without the column preserves the flag on an existing role and uses false for a new imported
role. Cover create, update, legacy and round-trip transfer against a populated target.

### 2. The creation dialog can submit stakeholder assignments

After choosing a type, load active definitions from `GET /stakeholder-roles?type_key=` using
the existing cancelable request hooks. Reset selections on type change and use the shared person
picker and metamodel label resolver. A missing selection blocks form submission for a role the
caller can assign. Show unassignable required roles with an explanation and allow creation.
Only show or submit a user selection once the role list for the current type has loaded.

`POST /cards` accepts optional `stakeholders: [{role, user_id}]`. A missing or empty list
remains valid regardless of flags. For explicit assignments, verify the actor's create and
assignment authority before granting any role. Resolve the roles for the requested type and
validate users in bulk. Reject unknown or archived roles, ineligible users and duplicate
role/user pairs without creating a partial card. Keep the existing Organization Admin guard
and `position_responsible_user_id` as a compatible way to submit `responsible`. Merge identical
nominations and reject conflicting values for that legacy position field. Publish events and
recalculate quality through the existing service paths within the card transaction. Actual
requests remain authoritative if the UI used stale permission or role information.

Creation prompts cannot grant assignment authority. In particular, assigning Cost Controller or
Business Sponsor grants access to costs on that card. Neither a proposed assignment nor a
creator's automatic assignment can confer authority to approve other entries in that request.
See decisions 1 and 2.

### 3. Ordinary writes keep the last holder of a required role

Before a delete or a role change removes an existing direct assignment, check whether the
active required role will have a remaining direct holder. Report a typed `409` conflict with
the stable code `required_stakeholder_last_holder`. Use the same policy for single requests,
each applicable bulk operation (including MCP) and survey application. Bulk keeps its existing
partial-success contract and exposes the same conflict code and status per failed operation.
Preserve dry-run parity and the current card read and authorization checks before reporting
assignment details. A reassignment can add the replacement before removing the existing holder.

Serialize competing writes on the same card using an existing transaction/lock convention and
recheck after taking the lock, including when two holders are removed concurrently. Read the
current definition when enforcing the rule. `is_position_role` assignments are exempt.
Archival, user disactivation, authoritative import and rollback keep their existing behavior.
A card that already lacks a required role remains editable and can be repaired later.

### 4. A single stakeholder slot reports missing roles

Load scoped active required roles and group the direct assignments for the current card batch
in a single assignment query. A card fills the stakeholder slot when every required role is
represented. Report missing role keys and resolved labels through the existing quality breakdown
without exposing stakeholder identities. Cards with no required definitions keep the current
`counts_for_quality` fallback. Inherited roles grant access according to the existing cone
rules and do not fill direct assignment slots. Inspect existing invalidation paths so a role's
activation, archival or assignment changes are reflected in the stored score and its detail.
See decision 4 for the weight and whether it affects other quality factors.

## Owner decisions

1. **Assignment during creation.** Recommended: apply the same assignment authority as the
   stakeholder endpoints. For a new card, use the actor's applicable `stakeholders.manage`
   grant plus existing Organization Admin authorization. No direct card assignments exist yet
   to supply `card.manage_stakeholders`. A creator with only create permission can proceed with
   the missing roles displayed. An alternative is a separate, explicitly granted create-time
   permission with a restricted list of assignable roles. This needs a decision about which
   roles and app roles receive that permission and would widen the feature's permission surface.
2. **Creator as stakeholder.** Recommended: no automatic role in this change. The alternative
   is only Initiative → `itProjectManager` for the initiating actor, with an explicit decision
   on whether that may happen without the assignment grant. If approved, define whether it is
   enforced server-side for every eligible create call or offered in the UI as a preselection.
   A preselection still goes through the same authorization and validation as other assignments.
3. **Upgrade default.** Recommended: leave existing role definitions optional on upgrade and
   let administrators activate requirements. New workspaces get the table above. The alternative
   is a one-time backfill on these exact built-in type/role pairs, with no change to existing
   assignments. This can lower reported quality and prevent last-holder removal immediately on
   existing cards. Startup must preserve subsequent admin choices in either case.
4. **Quality weight.** Recommended: keep the current configurable Stakeholders weight,
   award it when all required roles are present, and list gaps without zeroing the score.
   The alternative is a required-completeness gate that zeros the overall score with any role
   missing, as required fields can do. That choice changes existing score interpretation.

## Verification and handoff

- Backend tests cover the migration and seed idempotence, live role API and compatibility,
  allowed and denied assignment at creation, rollback of all submitted writes on invalid input,
  Organization compatibility, protection on each ordinary write path, exemptions, concurrency,
  transfer and quality detail/query count. Update the OpenAPI snapshot for changed contracts.
- Frontend tests cover the switch, role fetch and type changes, required picks, inability to
  assign, and the submission payload. The dedicated browser agent verifies the flows on the
  disposable stack. Update applicable user docs and translations.
- Run focused tests and guards, mypy and Ruff. Mutation runs in CI. Run the review chain and
  isolated VAPT required for the permission and migration changes. Externally write only the
  explicitly authorized GitHub PR title and description.

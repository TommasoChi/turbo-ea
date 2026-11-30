# Manage Organization visibility roots

Allow an administrator to revoke a confirmed Organization root and change it to another Organization that already has no Parent, directly in Admin → Metamodel → Organization → Stakeholders.

## Behavior

- Show both confirmed and unconfirmed active, top-level Organization cards. Exclude orphaned branches and non-Organization cards. Keep pagination.
- An unconfirmed root offers Confirm root. A confirmed root offers Revoke confirmation and Change root.
- Revocation requires a confirmation explaining that inherited stakeholder permissions stop for that branch. Direct permissions, other roots, Parent links and the global visibility-cones switch stay unchanged.
- Change root opens a confirmation dialog with the standard CardPicker. It offers eligible top-level Organization cards across all pages, excluding the current root, with server-side search. Changing root revokes the old root and confirms the chosen root atomically.
- A target already confirmed is valid: retain its confirmation and revoke the old root. Never relocate a card or silently reattach an orphaned branch.
- Permissions reflect committed changes on the next request using the existing recursive Organization scope. Descendant markers remain unchanged; reconfirming the old root can restore its branch.
- Pending operations disable competing controls; failures leave the dialog available for correction/retry and never display an uncommitted state as success.
- Distinguish same-name roots by showing their UUID in both the picker and confirmation. After an ambiguous write failure or 409, reload authoritative state before allowing further actions, including on remount; retry replacement only while the source is still confirmed. A 409 alone never proves success.

## API and implementation

Extend GET `/settings/organization-visibility-cones` with `include_confirmed: bool = false` and `search: str | None = None` (maximum 200 characters). Preserve offset/limit bounds and default pending-only behavior. Each returned root adds `confirmed: bool`; the new UI requests `include_confirmed=true`. Search is case-insensitive literal matching by name. Searched requests apply the shared search ranking before pagination, with name/id tie-breakers; requests without search retain name/id ordering.

Add PATCH `/settings/organization-visibility-cones/roots/{root_id}` with a schema-first body `{confirmed: StrictBool, replacement_root_id?: UUID | null}` and status 204. A replacement is allowed only with `confirmed=false` and must differ from root_id. Unknown fields are rejected. Without a replacement, repeated confirm/revoke is an idempotent no-op. With a replacement, the source must still be confirmed, otherwise return 409 and change neither root.

The controller requires `admin.settings`; the service requires the effective Admin role (including impersonation rules). Named cards are loaded through CardReadScope in module mode; unreadable/missing cards return 404. Visible but ineligible cards return 400; malformed payloads return 422. Validate every participating card before any write. Acquire participating card row locks in ID order, refresh their values after waiting, and then validate. The service never commits or rolls back its caller's session.

The service returns the actual root changes for the controller to audit before committing, following the existing settings-controller audit pattern and its static guard. Record `updated_by` on every changed root.

Root row locks use PostgreSQL FOR NO KEY UPDATE: confirmation changes no key, so a concurrent Parent foreign-key check must remain compatible. Keep the locks until the caller commits; still revalidate roots after waiting for concurrent row writers.

Use the existing `organization_cone_state` values: `connected` for confirmation, `unconfirmed_root` for revocation. No schema migration or change to the recursive grant calculation is needed. Preserve the legacy generic card confirmation API. Persist one card.updated event with old/new changes for each changed root before the route commits. Record a readable admin audit entry for each changed root using existing audit vocabulary. Idempotent calls produce no false changes/events.

Keep root names and UUIDs in scoped card history. Instance-wide audit entries use the stable Organization root confirmation setting, and mutation-batch metadata uses a route template without card IDs. Buffer live events until the root and audit transaction commits; failed transactions deliver none. Preserve opted-in card-update subscriber notifications through the existing background delivery service after commit, with card-read filtering and no duplicate notification for an idempotent confirmation.

Use CardPicker's existing `searchSource` to adapt the paginated review endpoint into card options, formatting their display name as name plus UUID; do not extend the shared picker or fetch/filter a partial inventory list. Revalidate all IDs on submission. English keys are authored first, then the translation agent fills all supported locales.

## Verification

Backend API/service tests cover list filtering/search/pagination, confirm/revoke/idempotency, atomic replacement, rejected children/orphans/inactive/non-Organization/same-ID targets, effective-role denials, audit/events and immediate inherited permission loss/restoration. Test invalid replacements leave the source untouched. Frontend tests cover confirmed/unconfirmed rows, confirmation/cancellation, picker paging/search, mutation errors, loading/stale responses and unchanged global switch. Browser e2e uses only the disposable tea-e2e stack, never the owner's instance. Local tests are targeted and sequential; mutation testing is CI-only. VAPT is excluded by the user's instruction.

## Agent's calls

- Existing multiple roots remain supported; changing one never affects unrelated roots.
- An already confirmed replacement is accepted rather than requiring a redundant revoke/reconfirm.
- Use a dedicated settings route rather than overloading the legacy card update flag, whose false value currently means no action.

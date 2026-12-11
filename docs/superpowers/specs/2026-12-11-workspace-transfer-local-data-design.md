# Workspace transfer across environments

**Status** · Design for review, 11 December 2026. Baseline [fork 2.242.0](https://github.com/TommasoChi/turbo-ea/tree/77494b7af). The existing local implementation is a draft. Acceptance depends on the reviewed design, plan and tests.

## What an administrator should see

An administrator imports a test workspace into production. The team gets the new cards and shared reports. Production still sends mail through its own server. Anna keeps her private reports, favorites and default inventory view. If she marked CRM as a favorite in test, it does not become a favorite in production.

This policy applies to **Admin → Settings → Migration → Workspace Transfer**. The same rules govern export, preview and apply, including selective imports. A transfer never cleans up earlier imports. A favorite copied by an older release is indistinguishable from one chosen locally.

## What travels

```mermaid
flowchart TD
    W["Workspace transfer"] --> T["Export and import"]
    W --> L["Keep local, even on import from an older file"]
    T --> D["Cards, relations, costs, licenses and diagrams"]
    T --> C["Metamodel, dashboards and workspace preferences"]
    T --> R["Public and shared reports and inventory views"]
    L --> P["Card and diagram favorites, private reports and private inventory views"]
    L --> S["SSO, mail, AI connection, MCP, self-registration and secrets"]
    L --> H["ServiceNow connections, audit log and KPI history"]
```

| Data | Result |
|---|---|
| Workspace data | Transfer the metamodel, roles, user references, cards, relations, costs, licenses, diagrams, dashboards, company branding and the other currently portable module data. Retain the existing archived-card option, ownership mapping, card reference remapping and diagram publication safeguards. |
| Workspace preferences | Transfer currency, fiscal calendar, date format, locales and existing portable module options. Within AI, transfer only `enabledTypes` and `portfolioInsightsEnabled`. |
| Instance configuration | Keep the entire SSO block including directory role mappings, all email settings including the link base URL, AI provider settings, MCP switch, self-registration, credentials, extension secrets, ServiceNow connections and mappings local. Keep sweep dates, update and extension checks and announcement state local too. |
| Personal data | Omit card and diagram favorites, private saved reports and private saved inventory views. The default-view flag is personal even on a shared view. Existing items and defaults on the destination survive. |
| Shared work | Transfer public and shared saved reports and inventory views with their visibility, owner and existing content. Match people by email using the existing user importer. Preserve report recipients and each inventory recipient's edit permission. Assigned tasks still follow their assignees. |

## Approaches

Filtering only the outgoing file would leave production exposed to old files. Removing credentials alone still lets a test server replace the production email host. An administrator-selectable override would make the result depend on who runs the transfer.

Use the approved, automatic two-way policy. Reuse [upstream #1509](https://github.com/vincentmakes/turbo-ea/pull/1509) at `cb17624b7` for the settings filter and its tests. The fork adds the personal-data policy. [Fork #140](https://github.com/TommasoChi/turbo-ea/pull/140) copied favorites by matching people across installations. Remove that behavior from workspace transfer. Preserve the existing fork-specific handling of organization visibility, ArchiMate defaults, financial data, custom locales and editable content.

## Export, preview and import

1. **Export.** Filter before writing the workbook or collecting assets. Exclude both favorite sheets and the email settings row. Drop private report and view rows, their content and their sharing rows. Retain only explicit `public` or `shared` visibility. Include recipient associations for shared parents only. The manifest describes the actual sheets and counts.
2. **Preview.** Apply the same rules as import to a copy of the incoming data. Ignore legacy favorite sheets, local settings and private or unknown visibility. Show ignored rows in the existing result breakdown when their section is processed. Use a localized explanation. Preview must leave both persistent data and the live mail service untouched.
3. **Apply.** Merge portable keys into the destination, including nested AI preferences. Preserve local keys and their absence on a new installation. Apply these checks to old and manually edited bundles too. A matching private destination ID cannot be updated, made public, linked to a recipient or repaired from the incoming row.
4. **Sharing.** Preserve the existing bookmark share sheet. Add an optional `SavedReportShares` sheet with report ID and recipient email. Use the existing report share table. Only grant a share for a shared parent present in the file and on the target with the same mapped owner. Reject missing or ambiguous parents, invalid ownership and duplicate or conflicting inputs without widening access. Report unresolved recipients as conflicts. A missing shares sheet grants nothing. Repeating an import never duplicates recipients, revokes a local grant or upgrades an existing edit permission.
5. **Compatibility.** Keep the existing ZIP format version and routes. The two optional share sheets use the existing workbook mechanism. Older files may contain excluded data and may lack report recipients. The destination applies its own policy. Existing export and import permissions and the content-pack sheet allowlist continue to govern access. No database migration or production data cleanup is required.

## User interface and documentation

Keep the current export, preview and apply controls. State what stays local before download and before applying an older file. Translate the explanation and skip reason into all supported languages. Update the manual and its workspace-transfer screenshot, the [feature map](../../../.claude/rules/feature-map.md#workspace-transfer-36), the [transfer rule](../../../.claude/rules/workspace-transfer.md) and the project learning. The map and learning share the diagram above.

## Acceptance examples

| Given | Expected evidence |
|---|---|
| Production uses its own SSO groups, mail host, AI model and access switches. A test file has different values. | Export contains only portable preferences. Preview and apply of a legacy file preserve the production values and mail runtime. A new target retains its own defaults. |
| A user has different favorites on two instances, including an archived card. | Neither archived option exports favorites. An old file adds and removes none. A default view remains local. |
| A file contains private, public and shared items, plus a private item without a valid visibility value. | Only public and shared content travels. Private rows, related assets and recipient records stay local. |
| A shared report and a shared view move to a destination where people and cards have different IDs. | Remap scopes and filters, resolve owners and recipients by email, preserve view edit rights, and verify the same result on repeat import. |
| An older file omits recipients, a share names an unknown user, or the target ID belongs to a private item or another owner. | No extra access. Show conflicts for unresolved users and skip protected items. Check full and selective preview and apply. |
| The administrator has only one of the export and import permissions. | Each operation enforces its own permission. Existing API authorization tests and the normal browser flow still pass. |

## Agent's calls

- Treat a default inventory view as a personal choice. A team can share the view without changing which view opens for each user.
- Carry explicit report recipients because a shared report without recipients is unusable by its intended readers. Use additive import for missing recipient pairs, matching existing bookmark behavior. Keep the destination's rights for an existing pair.
- Keep operational switch values on the target and retain the two portable AI preferences from upstream. Preserve the existing user provisioning policy, including inactive creation of missing accounts.

## Feature map coverage

The changed operation is **36 Workspace transfer**. Reports, inventory, diagrams and settings supply records to the transfer. Their editors, runtime readers and access rules are outside this change.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 10 Costs | 36 Workspace transfer | Cost import shares the ZIP size guard. Filtering happens after that guard. Retain its limits and financial reference rules. |
| 42 Extensions | 36 Workspace transfer | Content packs reuse selective import. Apply the same local exclusions while keeping the existing content-pack allowlist. |
| 36 Workspace transfer | 36 Platform coverage | Update the transfer inventory and diagram with the personal and technical exclusions and shared recipients. |
| 36 Workspace transfer | 1 Inventory, 18 Diagrams, 21 Reports | Preserve workspace objects, skip personal items and restore eligible sharing links. Local editors and readers keep their existing visibility rules. |
| 36 Workspace transfer | 33 Users, 34 Settings, 41 AI and ServiceNow | Keep instance access and provider settings local. Continue email matching and the existing user and role import rules. |
| 36 Workspace transfer | 45 User manual | Explain the boundary in the transfer page, all ten locales and the matching screenshot. |

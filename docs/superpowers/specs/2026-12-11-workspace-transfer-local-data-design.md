# Workspace transfer across environments

**Status** · Reviewed design with the owner's decisions of 11 December 2026. Baseline [fork 2.242.0](https://github.com/TommasoChi/turbo-ea/tree/77494b7af).

## What an administrator should see

Luigi can read a sensitive report in Test because he is a developer. Importing the workspace into Production must never grant him access through the Test sharing list. If the report already exists in Production, its local access stays unchanged. A new copy starts private to its mapped owner. The owner chooses who can see it in Production.

**Admin → Settings → Migration → Workspace Transfer** and `GET /api/v1/ops/export` produce the same filtered ZIP for equivalent options. A complete recovery before an upgrade or deletion requires a database backup and any separately stored deployment files. The ZIP alone cannot restore local settings or private work. No new backup flow is added.

## What travels

```mermaid
flowchart TD
    W["Workspace transfer"] --> T["Export and import"]
    W --> L["Keep local, even on import from an older file"]
    T --> D["Cards, relations, costs, licenses and diagrams"]
    T --> C["Metamodel, dashboards and workspace preferences"]
    T --> R["Public and shared reports and inventory views: new copies are private"]
    L --> A["Visibility, recipients, edit rights, default view and OData publication"]
    L --> P["Card and diagram favorites, private reports and private inventory views"]
    L --> S["SSO, mail, AI connection, MCP, self-registration and secrets"]
    L --> H["ServiceNow connections, audit log and KPI history"]
```

| Data | Result |
|---|---|
| Workspace content | Transfer the metamodel, roles, user references, cards, relations, costs, licenses, diagrams, dashboards, branding, assigned tasks and the other currently portable module data. Keep existing archived-card options, reference remapping and diagram publication safeguards. |
| Workspace preferences | Transfer currency, fiscal calendar, date format, locales and portable module options. Within AI, transfer only `enabledTypes` and `portfolioInsightsEnabled`. |
| Instance configuration | Keep the entire SSO block including directory role mappings, all mail settings including link base URL, AI provider settings, MCP, self-registration, credentials, extension secrets, ServiceNow connections and mappings local. Keep sweep dates, update and extension checks and announcement state local too. |
| Personal choices | Omit card and diagram favorites, private saved reports and private inventory views. Existing favorites, private items and default views survive. No cleanup of earlier imports. |
| Public or shared reports and inventory views | Transfer content and owner reference. Never transfer recipients, edit permissions, publication status, default-view choices or OData activation. New copies are private, with OData and default view off. Existing copies keep all local choices. |

## Design and compatibility

Use one automatic policy on export, preview and apply, including selective imports. An export-only filter would allow an older ZIP to change production. Removing passwords alone would still let Test redirect production mail.

Reuse [upstream #1509](https://github.com/vincentmakes/turbo-ea/pull/1509) at `cb17624b7` for the settings filter and its tests. The fork additionally keeps personal choices and access local. Retire the transfer of card favorites introduced by [fork #140](https://github.com/TommasoChi/turbo-ea/pull/140). Preserve the fork's organization visibility, ArchiMate defaults, PML finances, custom locales and editable content.

1. **Export.** Select only explicitly public or shared source reports and views before collecting their content or assets. Write a private copy without source access settings. Omit favorite and sharing sheets and the email settings row. The manifest counts actual sheets and rows. The same exporter serves Admin and Ops.
2. **Preview.** Evaluate the same policy as apply without committing, changing the caller's data or touching the live mail service. Ignore legacy favorite and sharing sheets even when selected alone. Never resolve a recipient from them. Skip old private rows and missing or unknown visibility. A selected item never creates an unselected dependency.
3. **Apply.** Merge portable keys, including the two nested AI preferences, while preserving all local values and their absence on a new installation. Filter legacy and hand-edited input before applying any value. Remove encrypted `enc:` values at every depth in settings, including individual list elements, in both directions. Preserve the order of the remaining elements.
4. **Existing reports and views.** Keep the destination's content, owner, visibility, recipients, edit rights, default and OData flag. Do not repair a private row or a row belonging to a different owner. Retain the existing narrow reference repair for an unchanged eligible row of the same owner. Never report differences in visibility, recipients, edit rights, default or OData as a conflict or warning, even if the local content changed.
5. **New reports and views.** Map the owner by email using the existing user importer. Resolve exactly one destination account ignoring case. Remap card, relation and tag references in scopes, filters and queries. Create a private copy, never grant recipient access and never activate OData or make the view a default. A missing or ambiguous owner prevents creation and is a data conflict. Reject duplicate item IDs before filtering so a private row cannot be masked by a second row. Continue with unrelated valid items.
6. **Compatibility.** Keep ZIP format version `1`, routes, permissions and the content-pack allowlist. No database migration or production cleanup. Preserve the existing policy that provisions missing accounts as inactive during user import. Access decisions here concern report and view sharing. Role assignment and account provisioning remain separate.

## User interface and documentation

The owner declined mockups for this change. The existing screen and controls
provide the context for the updated copy.

Keep the existing controls. Explain the exclusions before download and before applying an older file. Include a localized skip reason. Update the transfer manual and screenshot, Ops and backup instructions, feature map entries 36 and 45, the workspace transfer rule and the project learning. The map and learning share the diagram above. Maintain the manual's supported languages.

## Acceptance examples

| Given | Expected evidence |
|---|---|
| Test and Production use different SSO groups, mail hosts, AI connections and switches. | Both exports omit local values. Legacy preview and apply preserve production settings and mail runtime. A new target retains its defaults. |
| A user has different favorites on two instances, including an archived card. | Neither archived option exports favorites. An older ZIP adds and removes none. |
| A file contains private, public and shared items, invalid visibility and mixed settings containing nested encrypted list values. | Only eligible content travels. Private assets and encrypted values stay out. Each selected row is counted once. |
| A public report and a shared view move between instances with different card and user IDs. | Resolve the owner, remap references and create private copies. No recipients, edit grants, default selection or active OData feed. |
| Luigi has access only in Test. Production already has the item, possibly edited, shared with Mario and published via OData. | Even on repeat import, production keeps Mario, its content and OData. No grant to Luigi and no access warning or conflict. Also test a private target and a different owner. |
| A selective preview or import includes only old sharing sheets, with malformed edit values or unknown recipients. | No grants, access warnings, recipient lookups or changes to unselected rows. A duplicate item ID or ambiguous owner of a new item remains a data conflict. |
| One operator has export permission only and another has import permission only. | Each operation enforces its own permission. Ops retains its own authentication and audit event. |

## Agent's calls

- Use an explicit workbook marker for a sanitized private copy of eligible content. Write safe private and off values for older readers. Unmarked legacy rows qualify only with explicit public or shared visibility. Ignore all imported access flags.
- Count excluded data once per selected row as `instance_local` without disclosing values. For mixed settings count only the portable outcome. Preserve normal already-present counts. A difference in access alone produces no diagnostic.
- Keep the existing identity and reference checks for content. Remove recipient processing entirely, including the earlier proposal for a new report-sharing sheet.

## Feature map coverage

The changed operation is **36 Workspace transfer**. Its registered incoming relationships are the first two rows. The remaining rows document the affected data and consumers.

| Feature | Related feature | What changes, or why nothing |
|---|---|---|
| 10 Costs | 36 Workspace transfer | Retain the shared ZIP size guard and financial reference rules. |
| 42 Extensions | 36 Workspace transfer | Selective imports keep the same exclusions. The content-pack allowlist stays unchanged. |
| 36 Workspace transfer | 36 Platform coverage | Document portable content and local choices in the transfer inventory and diagram. |
| 36 Workspace transfer | 1 Inventory, 18 Diagrams, 21 Reports | Exclude favorites and private content. Create private copies and preserve local access. Editors and readers stay unchanged. |
| 36 Workspace transfer | 33 Users, 34 Settings, 41 AI and ServiceNow | Keep connections local and preserve the existing user provisioning policy. Map owners by email. |
| 36 Workspace transfer | 39 REST API, OpenAPI, OData | Ops exports the same filtered bundle. Preserve local OData publication. Keep the routes and their contracts. |
| 36 Workspace transfer | 45 User manual | Explain both export paths and backup limits. Refresh the transfer screenshot and its coverage entry. |

# Workspace Transfer

Workspace Transfer (**Admin → Settings → Migration → Workspace Transfer**) moves workspace content between Turbo EA instances. Use it to promote a workspace from Test to Production while keeping each environment's own connections and access settings for saved reports and views.

![Workspace Transfer](../assets/img/en/58_workspace_transfer.png)

## What moves and what stays local

| Area | Transfers in the ZIP | Stays in each environment |
|---|---|---|
| Workspace data | Card types, cards, relations, costs, licenses, diagrams, dashboards, and supported module data and attachments | Favorites for cards and diagrams, audit log and KPI history |
| Saved reports and Inventory views | Content and owner reference for public or shared items. New copies are private, with OData disabled. | Private items, visibility, recipients, edit permissions, default view choices and OData publication |
| Users | Email, display name and role so ownership and assignments can be linked | Passwords and SSO identities |
| Workspace preferences | Currency, fiscal calendar, date format, branding, enabled languages, AI suggestion types and the portfolio insights setting | SSO and its role mappings, email, AI provider settings, MCP, self-registration, and ServiceNow connections and mappings |
| Local operations | — | Credentials, extension secrets, scheduled job markers, and update and extension notices |

Admin and Ops exports apply the same policy. When a report or view already exists on the destination, its local access stays in place. Older ZIP files follow the same exclusions on import. Follow the [backup procedure](operations.md#backups) for full recovery.

[Workspace transfer diagram](../superpowers/specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels)

## What's included

The ZIP bundle contains one Excel workbook with a sheet per domain and an `assets/` folder for files such as attachments and diagrams.

- **Metamodel** — card types and relation types, including all custom fields, subtypes, sections, and translations.
- **Configuration** — roles, per-type stakeholder roles, tag groups and tags, calculated fields, EA principles, and compliance regulations.
- **Settings** — currency, date format, login branding, enabled locales, which card types offer AI suggestions and whether portfolio insights are enabled.
- **Users** — email, display name, role, and active flag (used to re-link ownership and assignments on the target). No passwords or SSO identities.
- **Cost items** — the cost item catalogue (keys, labels, translations, archived flag) and each Application or IT Component's cost items per fiscal year.
- **License metrics and types** — the sheets `LicenseMetrics` and `LicenseTypes` (the types of each metric), and each Application or IT Component's license counts per fiscal year in `CardLicenses`. A bundle written before license metrics existed is converted on import: the metrics and the metric of each type are derived from the card data in the bundle, and the old *Licensing model* field is dropped. A bundle with the new sheets imported into an older instance is not refused, but the older instance ignores them.
- **Inventory** — every card (with its hierarchy, lifecycle, and attributes), card tags, and relations.
- **Card context** — stakeholders, document links, comments, todos, and file attachments.
- **Module data** — BPM (process diagrams, elements, flow versions, assessments), PML (status reports, planned budgets, cost items, invoice records, risks, tasks, WBS, dependencies), the GRC risk register (risks, mitigation tasks and occurrences, card links), GRC compliance findings (with the analysis runs they reference), architecture decisions (with their links to free-draw diagrams) and Statements of Architecture Work (with the pictures in their text), free-draw diagrams, web portals, and surveys.
- **Automation rules** — the [rules](automations.md) of **Admin > Automations**, with the cards, people, roles and tags they name pointed at their copies on the destination. Every rule arrives **paused**, whatever it was on the source. A rule that is already on the destination is left as it is. A rule that names something the destination does not have, or calls a host the destination does not allow, lists it among the things to fix and cannot be turned on until you fix it. The full address of a webhook travels in the file: treat the bundle accordingly.
- **Public and shared reports and inventory views** — the bundle carries their content and owner reference. New copies are private. Existing copies keep the access settings on the destination.
- **Assets** — binary file attachments, pictures in decision and SoAW text, diagram and BPMN XML, and the logo/favicon travel as separate files inside the bundle's `assets/` folder.

The **Diagrams** section also carries the saved **BO Relationship** drawing. The import keeps node positions when cards and relations receive new IDs on the target. Drafts stay in the editor's browser. Queued inventory removals stay in the original editing session.

The **StakeholderRoles** sheet carries each role's **Required** setting in `is_required`. An older bundle without that column keeps the current setting for a matching role on the destination. A newly imported role from such a bundle starts optional. Card import can leave required roles unfilled, and the quality breakdown lists those gaps afterwards.

## What's never included

Card types carry their approval requirements. Draw.io 4.0 mappings include subtype overrides, relationship direction and Access mode. Studio 3.2 viewpoints, Enterprise Objects and preferred shapes stay on the destination. An omitted mapped local subtype is preserved. Draw.io revision history and native submission receipts stay local.

Each instance keeps the following data. Imports ignore these items even when an older bundle contains them.

- **Personal choices** — favorite cards and diagrams, private saved reports and private inventory views.
- **Report and view access** — visibility, recipients, edit permissions, default view choices and OData publication stay on each instance. New views start with OData disabled.
- **Access and connections** — single sign-on and directory role mappings, self-registration, the MCP switch, the AI provider connection, all email settings including the public URL in outgoing messages, and ServiceNow connections and mappings.
- **Automations state** — the Automations settings, the allowed webhook hosts, the signing secrets, the Activity log and which cards each rule already acted on.
- **Credentials and operational state** — passwords, API keys, extension secrets, scheduled job markers, and update and extension notices.
- **TurboLens analysis results** (vendor analysis, duplicate clusters, modernization assessments, saved architecture assessments) and the dashboard's KPI history are instance-local — re-run the analyses on the target. Compliance findings are the exception and do transfer.
- **Browser-local state** never transfers: the inventory grid's ad-hoc column ordering lives in your browser's local storage, not in the database. A column layout saved in a public or shared view travels with that view.

## Exporting

1. Open **Admin → Settings → Migration → Workspace Transfer**.
2. (Optional) tick **Include archived cards** to add archived inventory to the bundle.
3. Click **Export bundle**. Your browser downloads `workspace_export_<timestamp>.zip`.

## Importing

1. On the **target** instance, open **Admin → Settings → Migration → Workspace Transfer**.
2. Under **Import workspace**, click **Choose bundle…** and select the `.zip` you exported.
3. Turbo EA parses the bundle and shows a **dry-run preview** — a per-section table of how many entities would be created, updated, skipped, or are in conflict. Nothing is written yet.
4. Review the preview, then click **Apply import**.

If the server restarts while an import is running, leave the page open while it reconnects and checks the transfer. If it reports an interruption, review the target workspace, click **Discard**, then upload the bundle again to get a fresh preview.

Import is **idempotent**: metamodel and configuration are matched by key, cards by external id or by type + hierarchy path, and users by email. Re-importing the same bundle is safe — already-present entities are skipped rather than duplicated. Existing built-in metamodel types keep their identity; only their editable schema is merged. This also holds for archived cards included in the bundle: they are recognised rather than created again.

The first import of a saved **BO Relationship** drawing can fill a target that has never saved its drawing. If the target already has a saved drawing, including one saved empty, the import keeps the target drawing and positions. Check the **References** breakdown for BOs or links the import could not resolve. If the target already has a different Master for a BO, the Relations results report the conflict and the new link keeps its CRUD settings.

### Reading the preview

- **Skipped rows.** A row can be skipped because the same data is already present or because the data stays local. Expand a section to see the reasons and any conflict or failure messages.
- **Version advisory.** The preview shows which Turbo EA version the bundle was exported from and warns when it differs from the importing instance. The warning is advisory — the import still runs — but exporting and importing on the same version is the safest path.
- **References follow the cards.** Cards, relations and tags get new internal ids on the target. Everything that refers to them — the cards and relations drawn on a diagram, a process flow's linked cards and called processes, a saved report's scope and filters, a survey's targets and answers, the tag filter of a portal or saved view, a to-do's link — is translated to the target's ids. Expand a section to see its **References** breakdown. An entry counted as *not in the bundle* points at a card that was archived or deleted on the source, and is left as it was; tick **Include archived cards** when exporting to bring archived cards and everything linked to them along.
- **Initiative finances.** The bundle carries Planned Budget, Cost Items and Actual Invoiced with their links, configured fields and Timeline mapping. A repeated import skips matching financial rows and reports differences against the target as conflicts. A row whose parent cannot be resolved is listed in the preview. Invoice amounts and document references retain their original precision and formatting. A selected import checks the budget and Cost Item links and reports rows whose required parents are missing. Legacy Cost Items without a budget remain available for assignment. The preview also reports incompatible field or Timeline mappings so they can be corrected before import.
- **Bundles from an earlier version.** A bundle exported before Turbo EA 2.158.13 does not carry internal ids. Its diagrams are relinked by card type and name, using the cards each diagram is linked to to tell apart two cards with the same name; a shape that still matches several cards is left unchanged and named in the messages. The other references in such a bundle cannot be translated, so re-export from the source on 2.158.13 or later if you can.
- **Repairing an earlier import.** If you imported a bundle with an earlier version and its diagrams now show their cards as deleted, import the same bundle again. Rows still exactly as the first import left them are repaired and counted as *Rows from an earlier import repaired*; anything edited since is left alone.

## After importing

- On a new instance, configure sign-in, email and AI connections and choose whether to enable MCP and self-registration.
- Existing accounts keep their roles. New accounts use the requested active role or fall back to Viewer. If no active fallback exists, the affected account is skipped and reported. Import preserves the destination Viewer’s system and archive status.
- Users the target does not have yet are created **deactivated**, because passwords are never transferred. The preview and the import result say how many; activate them under **Admin → Users** as needed.
- **Ownership follows the user's email address.** Check the matching account for assigned tasks and new private copies of public or shared reports and views. Each user keeps their existing favorites, private reports and private views on the destination.

## Starting over

There is no built-in "undo import." To reset a target instance and re-import from scratch, restart it once with `RESET_DB=true` (drops and re-creates all tables, then re-seeds), then set it back to `RESET_DB=false` **before** the next restart so you don't wipe the freshly imported data.

## Permissions

Workspace Transfer is gated by two dedicated permissions, both granted to administrators:

- `admin.export_workspace` — export the bundle.
- `admin.import_workspace` — preview and apply an import.

Only Admin can import changes to the Organization chart, its stakeholder assignments or position roles. Workspace Transfer carries position-role flags and the state of orphaned branches. A bundle without a position-role flag imports that role with the flag off. Importing cannot reconnect a suspended branch for visibility inheritance or change the destination's visibility-cone activation. To resume inheritance for an orphaned branch when cones are available, Admin must explicitly reattach it to a valid active parent in the chart.

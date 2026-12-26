# AREA · Sync with Turbo EA 2.249.0

**26 December 2026 · Draft.** The owner accepted the public portal decisions in §1.6, bulk Store updates in §2, publisher trust in §3, the metamodel graph in §4 and the disclosure policy in §5. The complete specification and the implementation plan each require separate approval.

| Comparison | Reference |
| --- | --- |
| AREA 2.253.0 | [Fork main at d8345fbf7](https://github.com/TommasoChi/turbo-ea/commit/d8345fbf7777239d5206c12c0d767a83c05c667c) |
| Turbo EA 2.247.2 to 2.249.0 | [Five upstream commits from 34f1a17ba through 1ea1444e1](https://github.com/vincentmakes/turbo-ea/compare/34f1a17ba...1ea1444e1) |

The upstream version identifies the source of the changes. AREA keeps its own release sequence. This draft specifies the portal, Store update, publisher trust, metamodel graph and disclosure changes.

## 1. Public portal security

### 1.1 Goal and current behaviour

A visitor should receive only the information the owner chose to publish. For example, when a portfolio hides project managers, the portal must also withhold their names from other data and filter responses.

AREA already checks publication and portal-specific SSO, enforces the configured visitor filters, excludes hidden descriptions from search and removes cost fields. The PPM and BPM handlers already check their respective views and module switches. Card-list operations and shared metadata need consistent checks too. An internal alias still influences public matches and their order.

### 1.2 Approaches

A local alias fix alone would leave the view checks incomplete. Replacing the shared services wholesale would discard AREA's restrictions on related cards and break callers that explicitly exclude descriptions. Adopt the [upstream portal changes](https://github.com/vincentmakes/turbo-ea/pull/1552) while retaining the fork's filter and permission rules. Keep one shared search implementation and a dedicated public search policy.

### 1.3 Published views and module switches

Keep publication, SSO session, domain and access checks unchanged. After access is granted, apply upstream's shared view check first in each portal data handler, including metadata. Return HTTP 404 for an incompatible view or a disabled board module. Preserve the existing sign-in gate and callback behaviour.

| Published view | Permitted data in addition to that view's metadata | Module requirement |
| --- | --- | --- |
| Card list | Configured cards and permitted relation filter options | Independent of PPM and BPM, including lists of initiatives and business processes |
| PPM portfolio | The public portfolio projection, respecting each publication option | PPM enabled |
| Process navigator | Published process map and flow | BPM enabled |

For both boards, return empty `relation_types` and `tag_groups` lists in metadata. Keep `visitor_filters` as resolved by the server, including its configured filter keys. A disabled board serves no board data or view metadata. Re-enabling the module restores access subject to publication and existing access checks. With no explicit setting, PPM defaults to disabled and BPM to enabled. Leave saved portal definitions unchanged.

### 1.4 Search and sorting

Public card lists always search the name. Search the description only when the portal displays it. An alias must never affect matches, counts, pagination or relevance. Rank public results by name alone when relevance applies. Preserve the existing sort choices and hidden-field restrictions. Internal search retains alias matching and ranking, including for callers that exclude descriptions.

### 1.5 AREA rules to preserve

- Keep the server's visitor filter allowlist, the configured field and relation visibility, and the stakeholder permissions used by administrative filter options. Keep the existing public PPM switches for project manager names, budget totals and cost aggregates.
- Exclude cost fields from public card schemas, items and filters, including `costBudget`, `costActual` and `costErp`. PPM's optional aggregates come from its dedicated cost and budget lines. Publishing those totals never makes individual cost fields public.
- Preserve the cost report's read scope on the other end of a relation, including subtype filters. Keep the reserved Application ownership filter closed when unsupported. Do not broaden an existing preset or change Provider hierarchy traversal.

### 1.6 Accepted scope and acceptance checks

Adopt the complete [2.248.1 portal correction](https://github.com/vincentmakes/turbo-ea/releases/tag/v2.248.1) and its tests. Retain the AREA protections above. No database migration, new UI, mockup or change to internal search behaviour is required for this section.

| Check | Expected outcome |
| --- | --- |
| Published views | Exercise the three views against all data categories in §1.3. Only the matching view succeeds. Both boards return empty `relation_types` and `tag_groups` while preserving `visitor_filters`. Hidden PM names remain absent. |
| Module state and access | Cover enabled, disabled and absent settings, independent card lists, unpublished portals and public and SSO access. Disabled boards withhold metadata and data. A successful sign-in never expands the published view. |
| Search | Check visible and hidden descriptions, names, aliases, totals and ordering across pages. Changing only an alias leaves the public result unchanged. Authenticated search still supports aliases. |
| AREA regressions | Check stakeholder visibility, cost fields including `costErp`, aggregate switches, restricted related cards and subtypes, reserved ownership filters, and existing report results for Running Cost, Build Cost and EOL. |
| Ongoing coverage | Keep upstream's automated test that every portal data handler performs the view check first. Run the upstream and fork tests together using isolated fixtures and fictitious data. |
| Documentation | Align the [portal manual](../../admin/web-portals.md) and its nine translations with the search and publication rules. Regenerate and compare the API contract for affected routes. |

### Agent's calls

Keep the existing `in_description` keyword for internal callers in card scope, organisation settings and PPM providers. Add independent alias control to the shared filter and rank functions. Use upstream's `public_search` as the single place to select the public policy. These are compatibility choices for the implementation plan.

## 2. Update all extensions

### 2.1 Decision and boundaries

Adopt [#1551](https://github.com/vincentmakes/turbo-ea/pull/1551) in full. Keep AREA's `EXTENSION_STORE_URL` code constant empty by default. Keep Community configuration independent and off by default. No external service is required. The existing Admin → Extensions page and its extension-management permission remain the entry point.

The owner chose upstream's user-initiated queue over retaining only individual updates. This lets an administrator review the release notes once while keeping the same checks for each package. No new bulk API, scheduled installation or change to the SDK is needed.

### 2.2 Eligibility and execution

- Show **Update all** only if a reachable Store offers at least one eligible update for an installed extension. Exclude services, new installations, Community packages and internal packages installed outside the Store. Keep their individual management flows. Exclude every extension key reserved by `LEGACY_INTERNAL_BUNDLES` from the bulk action, even when it lacks a local prefix and a Store entry uses the same key. Derive this exclusion from the existing registry.
- Include free items and packages whose entitlement is free, active or in grace. In the review dialog, separate updates that need a licence. Never start those automatically. Require confirmation before starting the queue.
- Process one extension at a time through the single-update flow, including package origin and distribution checks, signature verification, preview, licence enforcement, audit records and notifications. Keep AREA's existing rules for signed internal bundles and vendor licences.
- Skip downgrades and updates that require a licence. A preview with failed rows fails that update. Continue after a known failure. If an apply might still be running, stop the queue and mark remaining items as skipped. Never start another apply while the previous outcome is uncertain.
- Stopping or leaving the page lets the current operation finish and prevents the next one from starting. If the page stays open, refresh the catalogue on completion and show the outcome of each item, including reasons for failures and skips. Successful updates remain applied.

### 2.3 Acceptance checks

Retain the upstream page, dialog, eligibility, queue and hook tests. Verify the default AREA configuration makes no external Store requests and offers no batch action. Use a simulated Store to cover entitlement filtering, sequential processing, stop and navigation, a known failure followed by success, an uncertain apply and the final summary. Simulate a newer Store entry with a reserved internal key. It must not count towards the button, enter the queue or start a download. Confirm the individual internal-package flow still works with the Store disabled. Align the [extension manual](../../admin/extensions.md) and its translations with the disabled default.

Apply the owner's standing choice for upstream interfaces adopted unchanged. No dedicated mockup is needed for this page or dialog. A customised interface would require a separate mockup decision. Capture successful E2E screenshots on an isolated stack with fictitious data at 1600 × 1000 and, where applicable, 390 × 844. Cover the page with the Store off, eligible updates, confirmation with licence exclusions, progress, stopping, and both successful and mixed summaries. Present the screenshots for owner acceptance or explicit waiver before simplification, then recheck any corrected states.

## 3. Community publisher trust

### 3.1 Decision and defaults

Adopt the functionality and API contracts of [#1559](https://github.com/vincentmakes/turbo-ea/pull/1559) with **in-app publisher trust off by default**. Follow AREA's controller and service boundaries. Server-only trust would lose the upstream option. Enabling it by default would change who can authorise executable code on an existing installation. AREA keeps the existing server policy until the operator explicitly opts in.

| Setting | AREA default and effect |
| --- | --- |
| `EXTENSION_IN_APP_PUBLISHER_TRUST` | `false` in the backend and Compose, including an unset or empty value. Helm must produce the same effective default and allow explicit opt-in via `backend.extraEnv`. Align the environment example and deployment documentation. |
| `EXTENSION_COMMUNITY_URL` | Empty. New trust from the page requires both the switch and a configured, reachable Community catalogue. |
| `EXTENSION_STORE_URL` | Keep the empty AREA code constant. Enabling Community or publisher management never enables the Store. |
| `EXTENSION_LOCAL_PUBLIC_KEYS` | Keep operator-managed keys and named entries. They retain signing authority with the switch off and take precedence over page entries. Distribution checks still apply. |

### 3.2 Authority and installation

Keep `admin.manage_extensions` for the Extensions page, listing trusted publishers and managing installs. Adopt `admin.trust_extension_publishers` for granting and removing trust. Only the built-in Admin receives it by default. A custom role with management alone cannot change trust. As upstream specifies, the dedicated permission suffices for the trust and removal operations themselves and does not grant installation rights.

When Community is enabled and the Store is off, keep Community on **Installed**. The Store tab stays hidden. Use this path in UI hints, API error messages and the manual. With the Store enabled, retain the Community section on the Store tab.

1. For a full extension in Community, show its publisher, fingerprint and scope. Authorising a key covers the publisher's matching signed packages, beyond the selected version. Offer the server configuration instructions when in-app trust is off.
2. On confirmation, fetch the current catalogue entry again. Require a listed, non-withdrawn publisher and a matching fingerprint. Use only the catalogue key. Reject key conflicts and never silently replace a trusted key. Keep server entries authoritative and prune conflicting in-app records as upstream does.
3. Trust takes effect without a restart. Installation still requires its own normal preview and confirmation. A newer required application version permits trust alone. Installing backend code still requires the usual restart.
4. List effective publishers with their source and associated installed extensions. When the switch is off, the list contains only server entries. An authorised caller can still remove a stored page grant by publisher through the existing removal API. Do not add a control for hidden grants. Only server configuration changes can remove server keys. Audit grants, removals and upstream refusal cases. Undo an unlogged change and retain upstream cancellation and concurrent-write safeguards.

Define the publisher request and response models in `backend/app/schemas/`. The routes validate input, check permissions, call the service and return the upstream responses. Keep trust changes, audit writes, transaction handling and rollback in `backend/app/services/extensions/`. Release the database session before waiting for the catalogue. Preserve upstream status codes, error codes, response schemas and rate limits. Adapt navigation hints to the available tab.

### 3.3 Revocation, persistence and recovery

Removing a page grant immediately prevents new installs and upgrades relying on that grant. Already loaded code may run until the next backend restart. At startup, recheck signatures and mark untrusted packages as failed without loading them or deleting their data. Switching in-app trust off ignores existing page grants but retains their records subject to the conflict pruning in §3.2 and explicit removal. Re-enabling it restores eligible grants. Removing a grant is permanent until explicitly authorised again.

Keep the upstream encrypted file `data/extension_trust/publishers.json` on the persistent backend volume. No database migration. A workspace transfer or database-only restore must never grant trust. Document that a PostgreSQL dump alone cannot restore these grants. For disaster recovery of the same instance, include this file in the volume backup and recover the same `SECRET_KEY` through the operator's separate secret-management process. A fresh instance or a changed secret needs explicit reauthorisation for unavailable grants.

### 3.4 AREA compatibility and acceptance

- Preserve the exact `LEGACY_INTERNAL_BUNDLES` signer/package pairs, operator keys for internal bundles, named publisher namespaces, data-only Community packs, vendor-only licence validation and `VerifiedBundle.require_distribution()` checks on every install and upgrade path. An in-app grant never bypasses these restrictions. With Community off, block new Community and named-publisher installs and upgrades, including manual uploads, regardless of key source. This does not disable internal operator bundles or remove installed packages.
- In `backend/tests/core/test_extension_signing_tiers.py`, retain the fresh-interpreter test and rename it to reflect the opt-in policy. Change the unset expectation from `(None, True)` to `(None, False)`. Keep `""` and `"false"` disabled and `"true"`, `"YES"` and `"1"` enabled.
- Preserve the Store-off case in `ExtensionsAdmin.community.test.tsx`. With Community and in-app trust enabled and both permissions granted, verify that a Store deep link selects Installed, the administrator can grant and revoke trust there and no Store request reaches an external service.
- Run the upstream signing, trust storage, API, startup and UI tests with these adaptations. Include `backend/tests/services/test_db_session_holding.py` and verify that an audit failure undoes both a grant and a removal in separate cases. Cover independent catalogue switches, no external traffic by default, management-only and trust-only roles, legacy packages, revocation and restart. With the switch off, verify server-only listing and authorised removal of a stored page grant. After reactivation, only retained eligible grants may return.
- With isolated fixtures, compare a database-only restore with recovery of the backed-up volume and original secret. Verify no trust is gained from a workspace import or with a different secret. Never use live data or production keys.
- Retain the inherited screens without a dedicated mockup under the §2.3 convention. Check disabled, read-only, confirmation, mismatch, list and removal states using the same visual acceptance process. Align the [extension manual](../../admin/extensions.md), [author guide](../../admin/extension-authoring.md), [audit log](../../admin/audit-log.md), [operations guide](../../admin/operations.md), [glossary](../../reference/glossary.md), deployment instructions and applicable translations. Distinguish page access from the dedicated trust API permission in the manual. Regenerate the API contract for the new routes.

## 4. Metamodel graph

### 4.1 Decision and scope

Adopt the graph layout and line routing from [#1557](https://github.com/vincentmakes/turbo-ea/pull/1557) in Admin → Metamodel. The existing fixed space between layers can clip lines and labels in a crowded top layer or push them into the preceding row. Keep upstream's adaptive layout even where the drawing needs more space. A local adjustment to label coordinates alone would leave the spacing problem unresolved.

Use upstream's `graphLayout.ts`, `graphRouting.ts`, constants and tests. Resolve the conflicts in `MetamodelGraph.tsx` and `MetamodelGraph.test.tsx` by keeping the new renderer and AREA's accessible controls. The new label placement replaces AREA's middle-segment calculation. This is a presentation change only. It requires no API, database or saved model changes.

### 4.2 Rendering and AREA compatibility

- Preserve category order, custom layers, translated category names, visible types, the existing lineage convention and hover highlighting. Draw one line for each visible relation type with its arrow at the target. Avoid reserving space for hidden types or extra lineage edges.
- Connect adjacent types directly where possible. Route other same-layer links above the row, separate repeated links and stack self-loops. Allocate space for the actual runs in each gap and for arcs above each row. Route across skipped layers around nodes. Place labels on their lines and minimise collisions with nodes, labels and other lines.
- Resolve type names and relation verbs with AREA's `useTypeLabel()` and `useRelationLabel()` or their pure equivalents. Pass the whole entity, respect direction and fall back to the original display label when a translation is missing. Measure the resolved text before truncation and layout.
- Keep the amber highlight for relation labels. Use `inkOn()` on the actual opaque fill for both direct hover and highlighting via a connected node. Choose a readable stroke and arrowhead against the graph surface in each theme.
- Keep the translated SVG title, focusable nodes with button semantics and accessible names, existing test identifiers and equivalent click, Enter and Space activation. Each activation opens the intended type exactly once.
- Reuse AREA's existing `routeLdvEdges` in the Layered Dependency View (LDV) module. Preserve the shared routing code, including relation IDs, CRUD flags, added/removed markers and `effectiveCenterY` geometry. Keep the existing LDV, ArchiMate and Draw.io behaviour and formats. These fields do not introduce new graph controls.

### 4.3 Acceptance checks

Retain the upstream layout, routing and component tests and the fork's keyboard tests. Verify empty, sparse and crowded layers, multiple relations between the same types, self-links, long links, arrow direction, visibility, hover and translated category names. Test translated types and verbs and a custom type and relation without translations. Verify the accessible name uses the full resolved type label even when the visible text is shortened. Include [#1556](https://github.com/vincentmakes/turbo-ea/issues/1556) with at least four same-layer relationships at the top and a crowded lower row. Check that the drawing bounds contain all lines and labels. Run the existing relevant LDV routing and diagram geometry regression tests against AREA's shared implementation.

Test both highlight paths in both themes. Require at least 4.5:1 for label text and 3:1 for meaningful lines and arrows against their rendered backgrounds. White on `#f57c00` gives only 2.70:1. The existing `inkOn()` selects `#333333` for that fill (4.67:1).

The owner waived a dedicated mockup for this inherited layout. Use the visual acceptance process in §2.3. On the isolated test stack, take before and successful after screenshots of the same fictitious dense metamodel with custom categories, parallel relations and self-links. Check both light and dark themes, keyboard focus, contrast, readable labels, clipping and access to the full drawing when scrolling. Present the results for owner acceptance or explicit waiver before simplification.

## 5. CVE policy

### 5.1 Disclosure and CVE requests

Adopt [#1554](https://github.com/vincentmakes/turbo-ea/pull/1554) in [SECURITY.md](https://github.com/TommasoChi/turbo-ea/blob/d8345fbf7777239d5206c12c0d767a83c05c667c/SECURITY.md) with the fork's reporting channel and coordination rules. Use the latest minor line of AREA's newest release for security fixes. Remove the stale 1.x example. Keep the existing response targets, coordinated disclosure with the patch and reporter credit unless declined.

Keep [private reporting for the fork](https://github.com/TommasoChi/turbo-ea/security/advisories/new) consistent in the policy and [contributor guide](https://github.com/TommasoChi/turbo-ea/blob/d8345fbf7777239d5206c12c0d767a83c05c667c/CONTRIBUTING.md). Use private coordination for shared findings. Every confirmed product vulnerability gets an advisory. Publishing an advisory and requesting a CVE are separate decisions. Each requires explicit Owner authorisation. Agents may prepare material but must never publish an advisory or request a CVE automatically. Approval of this specification authorises neither action.

| Case | Fork policy |
| --- | --- |
| A released version in a default or documented configuration directly discloses or changes data across an enforced boundary | Request a CVE with Owner authorisation. This includes authentication, permissions, card visibility and published portal scope. |
| Inference through counts, order or response times without direct disclosure, a residual case of a previously fixed and announced weakness, or hardening without a demonstrated boundary crossing | Follow upstream's advisory-only policy for these cases. No new CVE request. |
| The same vulnerability already has an applicable CVE | Reference that identifier and document the affected AREA versions and remediation. |
| A newly discovered issue affects both projects | Coordinate privately with upstream before disclosure. Agree who requests an identifier where warranted and avoid a duplicate request. |
| Only the fork's customisations are affected | AREA owns triage, the fix and coordinated disclosure under the same criteria. |
| Only the operator's deployment configuration is affected | Follow internal security procedures. Reassess separately if a product defect is also confirmed. |

These are maintainer criteria for making requests. The numbering authority decides assignment. Keep the upstream portal guidance in the ten manuals, including internal network restrictions, SSO for non-public content and the limits of link-only access. Reconcile any imported learning with this policy. Verify the fork links and examples by inspection. Do not file a report as a test.

### 5.2 Release and dependency safeguards

The disclosure decision does not change Dependabot, CI, image scanning, review requirements or release gates. Preserve the fork's locked dependencies, including the shared updates from [#214](https://github.com/TommasoChi/turbo-ea/pull/214). The five upstream commits introduce no dependency upgrade. Keep dependency updates in their own reviewed changes.

- Keep [Dependabot](https://github.com/TommasoChi/turbo-ea/blob/d8345fbf7777239d5206c12c0d767a83c05c667c/.github/dependabot.yml) on weekly grouped `uv` version updates separately for backend and MCP, excluding major version updates. Retain the existing npm, Docker and GitHub Actions policies. A proposal only reaches a release through an accepted change to the relevant inputs.
- Keep both `pyproject.toml` files and `uv.lock` files, the npm manifest and lock, CI and pre-commit pins, and the [Dockerfile](https://github.com/TommasoChi/turbo-ea/blob/d8345fbf7777239d5206c12c0d767a83c05c667c/Dockerfile) from the current fork base. Retain `uv export --locked` and pip hash checks for Python runtime packages and `npm ci` for the frontend. The Compose and Helm change in §3 sets policy, with no change to image versions or digests.
- Compare these inputs against the final fork parent after resolving conflicts. Run `uv lock --check` and the locked production export for each Python project and check the exported versions and hashes. Reconcile subsequent fork dependency updates before merging. Do not regenerate locks merely to settle a sync conflict.
- This controls application dependencies. Base image tags can move and build tools are not all hash-pinned. Identical rebuilds are not guaranteed. Pinning further inputs would be a separate decision.

## Integration checks for the five changes

- Resolve the version and changelog conflicts using one AREA minor increment for the new features under the fork's versioning rules. Recheck the latest fork release before choosing the number. Preserve fork history and upstream ancestry.
- Match public search behaviour and assertions rather than copying duplicate test methods. Keep one hidden-description regression checking both zero total and empty items. Retain the visible-description, name and alias cases. Keep both date patches in the related-date test and import `lifecycle` once.
- Check every changed Python file with the fork's pinned Ruff after resolution. In particular, keep the fork's UTC conventions, type parameter syntax and import ordering in publisher and signature code and tests. Retain the existing quality thresholds.
- Reconcile `card-read-scope.md`, `extensions-backend.md`, `extensions-ui.md` and `public-access.md` under `.claude/rules/` with §§1–3. Obtain separate Owner approval for the precise edits to each protected file. Check the upstream portal and publisher learnings against AREA policy, especially the disabled trust default. Follow the project's Trail approval process for any replacement.
- Count groups and distinct keys from `APP_PERMISSIONS` in `backend/app/core/permissions.py`. This baseline has 31 groups and 99 keys including Automations. Adding `admin.trust_extension_publishers` gives 31 groups and 100 keys. Recheck the counts against the final fork parent and verify that only the built-in Admin gains the permission by default.
- In addition to Owner acceptance screenshots, refresh the affected manual images and page references in all ten locales. Cover `38_metamodel_graph`, `93_admin_extensions_store` and `93a_admin_extensions_installed` in `scripts/screenshots/pages.ts`. Use isolated synthetic data, a simulated Store for its tab and simulated Community with Store off for Installed. Keep external channels off by default. Check localised links and images and run the strict manual build.
- Confirm the configured defaults in the backend, Compose, Helm and documentation. Verify the combined English manual and nine translations, generated OpenAPI and the fork's protected guidance through the project review process. Keep all release, deployment and disclosure actions separate from the specification review.

## Feature map coverage

The [feature map](https://github.com/TommasoChi/turbo-ea/blob/d8345fbf7777239d5206c12c0d767a83c05c667c/.claude/rules/feature-map.md) lists the following relationships for Metamodel admin (3), Web portals (32), Users & auth (33), Settings (34), Audit (35), API (39), Extensions (42), Deploy (44) and the manual (45). API and manual work has no separate relationship rows in this baseline.

| Feature | Related feature | What changes, or why nothing |
| --- | --- | --- |
| 3 Metamodel admin | 32 Web portals | Preserve `hideInFilters` defaults in the configuration dialog. |
| 10 Costs | 32 Web portals | Preserve related-card read scope and Provider traversal in the shared evaluator. |
| 12 PPM / Initiatives | 32 Web portals | Build Cost keeps its existing filter behaviour. |
| 18 Diagrams | 32 Web portals | Published diagrams retain the shared access layer. The view check applies only to portal data. |
| 21 Reports | 32 Web portals | Portfolio reports retain their existing stakeholder filters. |
| 26 EOL | 32 Web portals | EOL uses the same filter evaluator. Visitor search policy stays confined to public lists. |
| 32 Web portals | 12 PPM / Initiatives | Require the portfolio view and active module for portfolio data and metadata. |
| 32 Web portals | 13 BPM | Require the navigator view and active module for the map, flow and metadata. |
| 32 Web portals | 5 Stakeholders | Retain permitted stakeholder filters and published name settings. |
| 32 Web portals | 33 Users & auth | Keep the SSO gate, callback, domain rules and scoped session. Check the published view after access. |
| 32 Web portals | 10 Costs | Continue stripping all cost fields. Optional PPM aggregate publication remains independent. |
| 1 Cards & inventory | 42 Extensions | Keep extension lifecycle locks and contributed fields during card writes. |
| 2 Card page | 42 Extensions | Extension tabs and header slots are unchanged. |
| 3 Metamodel admin | 42 Extensions | No change to field, subtype or section contributions. |
| 11 Licensing | 42 Extensions | Store entitlement checks do not change inventory licensing data or grants. |
| 29 Notifications | 42 Extensions | Reuse the individual update notification without changing channel APIs. |
| 31 Documents & resources | 42 Extensions | Preserve the isolation of extension-owned rows. |
| 34 Settings | 42 Extensions | Keep Store and Community independent and off by default. An unreachable Store offers no batch action. With Store off, enabled Community stays on Installed. In-app publisher trust is a separate opt-in. |
| 41 AI & ServiceNow | 42 Extensions | ServiceNow keeps the same lifecycle restrictions. |
| 42 Extensions | 1 Cards & inventory | Neither the data bridge nor card events change. |
| 42 Extensions | 36 Workspace transfer | Retain preview and existing content-pack application rules for each eligible package. A workspace import cannot grant publisher trust. |
| 42 Extensions | 23 ADR & SoAW | No change to the decisions bridge. |
| 42 Extensions | 24 Risk Register | No change to the risks bridge. |
| 42 Extensions | 28 Surveys & Todos | Preserve survey and todo operations and events. |
| 42 Extensions | 18 Diagrams | The diagram gateway is unchanged. |
| 42 Extensions | 16 ArchiMate | Keep version and access checks for native diagrams. |
| 42 Extensions | 43 MCP server | No new MCP tool or change to extension operations. |
| 5 Stakeholders | 33 Users & auth | Publisher trust is an administrative permission. Stakeholder grants for cards, costs and licences remain unchanged. |
| 47 Automations | 33 Users & auth | Keep existing automation and survey grants and recipient eligibility checks. Publisher trust grants no automation rights. |
| 33 Users & auth | 40 Custom locales | The new permission leaves user language validation unchanged. |
| 33 Users & auth | 8 Data quality & flags | User deactivation still rescores the affected cards. No change to account status handling. |
| 3 Metamodel admin | 16 ArchiMate | Keep both versions' mappings, direction and Access rules independent of graph layout. |
| 3 Metamodel admin | 8 Data quality & flags | Displaying the graph does not save a type or trigger rescoring. |
| 3 Metamodel admin | 21 Reports | Reuse LDV routing without changing report behaviour or filter defaults. |
| 3 Metamodel admin | 12 PPM / Initiatives | Keep timeline mappings and PPM filter defaults. |
| 3 Metamodel admin | 10 Costs | Drawing the graph does not edit cost field keys. |
| 3 Metamodel admin | 15 Catalogues & principles | Model editing and bulk import are unchanged. |
| 3 Metamodel admin | 5 Stakeholders | No change to role definitions or mandatory roles. |
| 3 Metamodel admin | 6 Org chart & cones | Keep visibility controls unchanged. |
| 3 Metamodel admin | 47 Automations | Retain all type, field, option, relation and role keys used by automation rules. |
| 8 Data quality & flags | 3 Metamodel admin | Field and stakeholder weights remain unchanged. |
| 13 BPM | 3 Metamodel admin | Preserve process relation keys and visibility. |
| 16 ArchiMate | 3 Metamodel admin | Retain card type colours, confirmation and independent mappings. |
| 25 TurboLens & Compliance | 3 Metamodel admin | The compliance scan reads the same regulations. |
| 40 Custom locales | 3 Metamodel admin | Preserve translated layer names. Resolve type names, accessible names and relation verbs through the existing locale helpers, with the original display labels as fallback. |
| 6 Org chart & cones | 34 Settings | No change to cone storage or settings routes. |
| 12 PPM / Initiatives | 34 Settings | Portal module checks do not change timeline or field configuration. |
| 34 Settings | 10 Costs | No fiscal-year or recalculation changes. |
| 34 Settings | 41 AI features | Publisher trust does not affect AI provider configuration. |
| 34 Settings | 29 Notifications | Existing notification delivery settings remain independent of distribution channels. |
| 47 Automations | 34 Settings | Publisher keys do not alter automation settings or webhook secrets. |
| 30 Live updates | 44 Deploy | Preserve the existing backend topology and in-process watch registry. |
| 47 Automations | 44 Deploy | No new replicas or changes to background job execution. |
| 1 Cards & inventory | 35 Audit & history | Trust events do not change card history or rollback. |
| 26 EOL | 35 Audit & history | Retain EOL product audit events. |
| 27 Calculations | 35 Audit & history | Keep calculation batches and logs unchanged. |
| 47 Automations | 35 Audit & history | Preserve automation history and security events alongside publisher events. |

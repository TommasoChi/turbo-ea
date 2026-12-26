# AREA · Sync with Turbo EA 2.249.0

**26 December 2026 · Draft.** The owner accepted the public portal decisions in §1.6. Sections 2–5 remain open. The complete specification and the implementation plan each require separate approval.

| Comparison | Reference |
| --- | --- |
| AREA 2.253.0 | [Fork main at d8345fbf7](https://github.com/TommasoChi/turbo-ea/commit/d8345fbf7777239d5206c12c0d767a83c05c667c) |
| Turbo EA 2.247.2 to 2.249.0 | [Five upstream commits from 34f1a17ba through 1ea1444e1](https://github.com/vincentmakes/turbo-ea/compare/34f1a17ba...1ea1444e1) |

The upstream version identifies the source of the changes. AREA keeps its own release sequence. This draft specifies only the public portal changes.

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

Open · [#1551](https://github.com/vincentmakes/turbo-ea/pull/1551). Decide how bulk updates interact with disabled Store access and internally managed packages.

## 3. Community publisher trust

Open · [#1559](https://github.com/vincentmakes/turbo-ea/pull/1559). Decide the default, the permission and the relationship with server-managed signing keys.

## 4. Metamodel graph

Open · [#1557](https://github.com/vincentmakes/turbo-ea/pull/1557). Review line routing, keyboard access and AREA's graph behaviour.

## 5. CVE policy

Open · [#1554](https://github.com/vincentmakes/turbo-ea/pull/1554). Compare upstream's disclosure policy with the fork's governance.

## Feature map coverage

The [feature map](../../../.claude/rules/feature-map.md) lists the following relationships for Web portals (32). Extend this table as the other topics are decided.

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

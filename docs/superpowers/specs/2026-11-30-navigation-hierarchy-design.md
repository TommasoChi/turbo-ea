# Main navigation hierarchy

**Status:** Independently reviewed; approved by the user with Customer Journey opening an Under construction page.

## Intent and agreed scope

Reduce the number of top-level entries and organize the existing features by purpose. The user requested the groups below and explicitly approved retaining all other reports in Reports, moving the general Diagrams list into Architecture, and keeping Todos as a service entry. The first group called "Application" in the request is interpreted as Business, matching its listed contents. Changes apply to desktop, compact navigation and the mobile drawer.

```text
Dashboard
Inventory
Reports
  Other existing reports, in their existing relative order
  Cost & Licensing
    Build Cost
    Running Cost
    Licensing
    End of Life
Architecture
  Business
    Value Chain
    Customer Journey (Under construction page)
    Business Process Management
    Business Diagram
  Application
    Data Modeller
    Data Flow
    Existing app_data extension entries, including What-if Analysis
    Application Diagram
  Technology
    Technology Diagram
  Diagrams
Project Management
  Project List
Governance
  Enterprise Architecture
  Risk
  Compliance
Todos
```

The Cost & Licensing group occupies the former first cost-report position; other report links, Saved Reports, TurboLens and installed report contributions remain reachable. Admin, search, create, notifications and the user menu keep their existing homes. Other installed extension entries and custom groups remain reachable under their existing permission and fallback rules.

## Approach

Use nested groups in the existing MUI navigation, pointing to existing pages. New landing pages would add an unnecessary navigation step; flattening the groups would not provide the hierarchy requested. Use click-operated, keyboard-accessible submenus on desktop and expandable nested lists on mobile. Keep the current visual theme, Material Symbols, responsive behavior, modifier-click links and permission/module filtering; add no UI library or new runtime setting.

## Destinations and behavior

- Cost links keep `/reports/build-cost`, `/reports/cost`, `/reports/licensing` and `/reports/eol`.
- Architecture links retain the current Value Chain, BPM, data modeller, data-flow placeholder and scoped diagram destinations. Customer Journey is clickable and opens `/business-architecture/customer-journey`, a translated Under construction page reusing the existing lazy-loaded ComingSoonPage. Gate that front-end route with `bpm.view` in ROUTE_PERMISSIONS and the existing BPM ModuleGate, matching its Business Process Management sibling. Do not add a backend route or actual Customer Journey functionality.
- What-if is supplied by an installed extension, not a new core page. Preserve the legacy `app_data` extension contract and put its accessible contributions after Data Flow and before Application Diagram, retaining their registration order. Preserve `strategy_process`, `reports`, `grc` and `admin` extension contracts and navigation-placement anchors; do not hardcode an extension ID or URL. No What-if entry is invented when the extension is absent.
- Preserve placement hints naming an entry that is now nested: resolve a surviving `strategy_process`, `app_data`, `technologyArchitecture` or `diagrams` anchor to its visible top-level Architecture host. Likewise, legacy `ppm` and `grc` anchors refer to their Project Management and Governance hosts. If the referenced entry/group is filtered out, retain the existing fallback to `end`; an unrelated visible Architecture child must not revive an unavailable anchor. Keep multiple contributions at one placement in registration order.
- Project List points to `/ppm`; the whole Project Management group follows the existing PPM module and route permission.
- Enterprise Architecture points to `/grc?tab=governance`, Risk to `/grc?tab=risk`, and Compliance to `/grc?tab=compliance`. These reuse the existing GRC sections, including their inner tabs and permission checks; Enterprise Architecture is the navigation label for the existing Governance section, not a new module. Keep existing GRC extension contributions reachable in this group.
- Preserve EA Delivery's existing fallback: when PPM is off and GRC is disabled or not permitted, keep EA Delivery top-level in the absent Project Management slot, after Architecture and before Governance/Todos, using the existing SoAW-or-ADR permission. Do not move its contents or redesign its pages.
- Core leaf permissions continue to derive from `ROUTE_PERMISSIONS`, including links with query strings. Do not duplicate route permissions in navigation definitions, change permission keys or bypass module flags. A group with no actionable permitted descendants disappears; nested groups never open empty menus or swallow extension routes.
- Selected styling follows descendant links recursively. Governance query links select and highlight the appropriate section; a bare `/grc` still marks the parent Governance group active without guessing a locally remembered child tab. Close all open desktop menu levels on navigation or Escape, support keyboard access to nested entries and respect RTL. Mobile navigation closes the drawer after selecting a leaf.

## Owning sources and verification

The implementation extends `frontend/src/layouts/navItems.ts` and `AppLayout.tsx`, with their adjacent tests and route-permission parity tests. The existing parity tests flatten only one level: extend their traversal recursively and normalize query-bearing links to pathnames so every nested core leaf is checked. Inspect `frontend/src/lib/extensionHost.tsx` and the extension navigation contracts before changing grouping; preserve those contracts without a backend change unless owning-source evidence proves one necessary. Do not change report calculations, GRC content or Project List behavior.

Add regression tests for the complete hierarchy and leaf order, desktop/mobile nested interaction and selection, the clickable translated Customer Journey Under construction page, route-query links, module-disabled and denied-permission pruning, and extension contributions/fallbacks. Cover direct and modifier-click navigation without broadening permissions. Run only affected frontend tests and guards, lint, accessibility and TypeScript, one selection at a time. Mutation testing remains CI-only. Verify the changed navigation with a targeted browser spec on the disposable tea-e2e stack, never the owner's instance or VAPT.

Author English strings and manual changes, then use the project translator for all nine other locales and docs-keeper for strict manual/screenshot verification before final tests. Update VERSION once for this feature and add the changelog entry. Follow the independent simplification and review sequence; do not claim any unavailable review passed. This request authorizes implementation, not a new PR, merge or deployment.

## Agent's calls for approval

- First architecture subgroup is Business; use standard English spelling for the requested labels.
- Customer Journey opens an Under construction page, as explicitly corrected by the user. Reuse the existing placeholder component, using `bpm.view` and the BPM module for this new front-end destination; Data Flow retains its existing placeholder page.
- Enterprise Architecture links to the current GRC Governance section. Existing report/module pages and their data remain unchanged.
- Put Project Management immediately before Governance, following the detailed numbered list.
- Legacy placement hints follow their visible top-level host; absent targets still fall back to the end. EA Delivery retains its top-level fallback in the Project Management slot when its normal hosts are unavailable.

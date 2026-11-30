# Navigation Hierarchy Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Implement the approved nested navigation on desktop and mobile, including a clickable Customer Journey Under construction page.

**Architecture:** Extend the existing MUI navigation tree and renderers, preserving route-derived permissions, module gates and legacy extension placement contracts. Reuse the lazy-loaded ComingSoonPage; all other leaves keep existing destinations and content.

**Tech Stack:** React, TypeScript, MUI 6, react-router, i18next, Vitest/Testing Library, Playwright.

**Spec:** `docs/superpowers/specs/2026-11-30-navigation-hierarchy-design.md`

## Global Constraints

- Primary checkout only, branch `codex/reorganize-main-menu`; no worktrees. Agents never commit or touch GitHub; the parent owns Git.
- Use project frontend-dev, translator, docs-keeper, e2e-tester and independent reviewers. No new dependency, backend route, migration or real Customer Journey functionality.
- English only in implementation; translations and strict manual checks before final targeted tests. One test selection at a time; no local mutation test or whole suite. No VAPT per the user's instruction.
- Preserve every existing report, installed extension and service entry according to the approved spec. Core permissions remain in ROUTE_PERMISSIONS.

## Review Focus

- A user sees only denied or module-disabled descendants: hide the empty group, including nested Cost & Licensing and Architecture layers (Task 1).
- A legacy extension anchor names a now-nested or filtered target: map a surviving target to its visible top-level host, otherwise retain `end`; preserve registration order (Task 1).
- PPM is off and GRC has no usable host: EA Delivery remains top-level in the Project Management slot, with its existing permission (Task 1).
- Opening Governance links or using back/forward selects the requested query tab rather than a remembered tab, and highlights the correct entry (Tasks 1, 2).
- Keyboard/RTL/mobile nested interaction closes the correct menus on Escape, selecting a leaf closes navigation, and link modifier-click behavior survives (Tasks 1, 2).

## Task 1: Nested navigation and Customer Journey page

**Owner:** frontend-dev; parent observes TDD runs. **Files:** `frontend/src/layouts/navItems.ts`, `AppLayout.tsx`, adjacent `AppLayout*.test.tsx`, `navPlacement.test.ts`, `frontend/src/App.tsx` and `App.test.tsx`, `frontend/src/lib/routePermissions.ts` and `.test.ts`, `frontend/src/lib/pageTitle.ts` and `.test.ts`, `frontend/src/features/application-architecture/ComingSoonPage.tsx` and `.test.tsx`, `frontend/src/i18n/locales/en/nav.json`. Add the exact Customer Journey route/title-key pair to ROUTE_TITLES. Inspect all literal consumers of navigation definitions and update connected helpers/tests only where necessary. Shared type changes belong in `frontend/src/types/index.ts` if a new shared interface is needed. Avoid changing extensionHost's SDK contract; if a necessary owning-source change emerges, report it before editing that additional file.

**Interfaces:** Navigation nodes support nested child groups and path leaves. Existing extension group IDs and placement hints retain their meaning through the mapping specified by the design; definitions and all render/filter/active-state consumers understand the same tree. Existing core links derive permissions through `permissionForPath`, using the pathname for query-bearing links. Customer Journey is `/business-architecture/customer-journey`, requires `bpm.view` in ROUTE_PERMISSIONS, and uses `<ModuleGate module="bpm">` with ComingSoonPage and title key `customerJourney`. Extend the placeholder with an optional translated body-key prop, defaulting to `comingSoon.body`, so Customer Journey can say "This page is under construction." without changing Data Flow's existing body. New English navigation labels follow the approved design, with Build Cost before Running Cost within Cost & Licensing.

- [x] Write failing tests first for the exact approved top-level/group/leaf order, report preservation and Customer Journey link/page. Include assertions that each new nested core leaf participates in the recursive route-permission parity scan, not only its ancestors.
- [x] Write regression assertions for all five Review Focus cases, legacy extension contributions to Business/Application/Reports/Governance and the existing Admin/custom-group fallbacks. Assert legacy hints for visible/absent targets, contribution order, no duplicate links and no invented What-if link without an extension.
- [x] Cover compact navigation at 900 px in AppLayout.branches.test.tsx: keyboard-open the icon-only Architecture button, open Business, reach Customer Journey; Escape closes all levels and restores trigger focus. Cover a bare `/grc` with Risk remembered: only the parent Governance group is active. For extension contributions A then B, assert `Architecture, A, B` for visible `after:app_data`, and preserve A then B for `start`, not merely `before` placements.
- [x] Stop and send the parent focused test names/paths. Parent runs the smallest failing selection against the previous runtime, verifies intended assertion failures, then sends GO. Do not run a parallel test job.
- [x] Implement the approved tree and nested desktop/mobile navigation, recursively deriving allowed descendants and active states. Keep modifier-click links, accessible labels/focus, Escape/arrow navigation and RTL direction. Preserve all existing module checks and EA Delivery behavior; do not redesign destination pages.
- [x] Add the lazy-loaded Customer Journey route and canonical permission/module gate. Reuse ComingSoonPage with the page-specific translated body; existing Data Flow behavior remains unchanged. Add only consumed English keys; retire any obsolete key through the translator in all locales.
- [x] Parent runs affected AppLayout test files, navPlacement, routePermissions, ComingSoonPage, App and pageTitle.test.ts. Before translation, select only the new regression names for the TDD green; defer locale parity and final related-file verification to Task 2. Run touched-file ESLint/accessibility and TypeScript once after the implementation stabilizes. Fix only branch-caused failures, never loosen a guard.

## Task 2: Documentation, translation and integrated verification

**Owner:** parent for English docs/version/screenshot configuration; translator, docs-keeper and e2e-tester for their project scopes. **Files:** `VERSION`, `CHANGELOG.md`, the navigation overview in `docs/getting-started/login.md`, affected breadcrumbs in `docs/guide/reports.md`, `docs/guide/diagrams.md`, `docs/admin/extensions.md` and other English manual pages found by an exact navigation-label search, their nine locale siblings, `scripts/screenshots/pages.ts`, affected localized screenshots and `frontend/e2e/navigation-hierarchy.spec.ts`. Check existing screenshot IDs before adding the Architecture menu capture; use an exact unique capture ID.

- [x] Bump the current minor version once for this feature (baseline 2.224.0 → 2.225.0), add a concise changelog entry, and document the hierarchy and Customer Journey placeholder. Update affected English navigation breadcrumbs throughout the manual, including Reports → Cost & Licensing → Licensing, Architecture → Application → Data Modeller and Governance extension placement descriptions. Preserve literal legacy extension contract IDs. Add the Architecture menu screenshot and regenerate existing `09_reports_menu` screenshots in all ten locales; no owner-instance capture.
- [x] Run the translator for new/changed/retired UI keys, manual siblings and localized screenshot filenames; confirm parity against origin/main. Do not rewrite whole locale JSON files.
- [x] Have docs-keeper run strict manual and image-contract checks, with targeted screenshot capture on its isolated demo stack, before final tests.
- [x] Run the Task 1 affected frontend test files and i18n guards, followed by touched-file lint/accessibility and TypeScript if source changed since their last passing run. No backend tests for an untouched backend.
- [x] Have e2e-tester cover the approved nested menus on desktop and mobile, Customer Journey click → Under construction, cost report links, Governance query links, accessible submenus and preserved service entries. Run `scripts/e2e/docker-e2e.sh all e2e/navigation-hierarchy.spec.ts` only, against tea-e2e on port18930; capture a real expanded-menu screenshot. Clean its temporary stack afterward.
- [x] Independent code-simplifier → retest its changes → code-reviewer → fixes/tests → security-reviewer → fixes/tests, respecting actual tool/permission constraints and recording incomplete reviews truthfully. Fix every finding, Minor included. A fresh agent checks matched rules; edit none without user approval.
- [x] Parent runs backend Ruff format/check and Trail check before any commit. Commit the verified feature on this branch; keep CI-only mutation scores pending until a PR is explicitly requested. No new PR, merge or deployment is authorized by this implementation request.

## Execution evidence

- Main integrated at 127dbe08f; final feature version 2.226.0.
- Targeted frontend checks verified 1,198 distinct cases across the affected selections, including nine review regressions; current-source TypeScript and Vite build passed.
- Six distinct browser cases passed on the isolated stack. The final compact keyboard regression passed in a targeted run with authentication (3 passed, 20.5 seconds); temporary stacks were removed.
- Simplification and the independent whole-branch code review completed with no open findings. Security review was explicitly waived by the user on 2026-11-30; VAPT remained excluded.
- Fresh comparison covered ten matching rule files. Factual updates were drafted for three protected rules, which remain unchanged pending explicit per-file approval.
- CI mutation scores remain pending a PR. Push is authorized; no PR, merge into main or deployment was requested for this feature.

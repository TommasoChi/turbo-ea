---
title: Why homepage dashboards use restorable widgets and separate management from data access
author: Tom
date: 2026-12-13
branch: doc/frontend-review-guidelines
id: l-0ac912bf
scope: repo
status: active
replaces: l-b83ba765
src: agent
touches:
  - backend/alembic/versions/173_dashboards.py
  - backend/app/api/v1/dashboards.py
  - backend/app/services/dashboard_defaults.py
  - backend/app/services/dashboard_service.py
  - backend/app/services/dashboard_query.py
  - backend/app/services/dashboard_kpi_service.py
  - frontend/src/features/dashboard/Dashboard.tsx
  - frontend/src/features/dashboard/DashboardGrid.tsx
  - frontend/src/features/dashboard/widgets/registry.test.ts
  - ".claude/rules/dashboards.md"
  - ".claude/rules/frontend-patterns.md"
---

## Decided

- Overview, My Workspace and Admin are seeded dashboards (migration 173_dashboards.py). Administrators wanted to remove and restore any homepage section as a widget. Keep dashboard creation, duplication, role access, visibility, ordering, reset and deletion in the homepage menu so managers can work in context.
- Users with admin.dashboards can reach even empty, hidden or restricted dashboards to edit them. Each widget still requires its own permissions. The query service applies CardReadScope and checks costs.view for cost measures.
- A configurable Chart or KPI widget lets administrators ask new questions without adding a fixed component for each one. Keep the widget registry in sync with the backend. The grid uses react-grid-layout. Follow the shared ECharts guidance in [.claude/rules/frontend-patterns.md](../../.claude/rules/frontend-patterns.md) and the [dashboard rules](../../.claude/rules/dashboards.md) for rendering and layout.
- Workspace transfer uses the dashboard key. Widget configurations store metamodel keys and filter values. Card, relation and tag IDs would break on transfer and could expose hidden data. Resolve related cards within the reader's scope at query time.
- Keep the grouped count optimization and the per-card calculation consistent. Compare their results on equivalent queries when changing aggregation.
- Daily KPI snapshots use a canonical query key. Capture a baseline on save so new KPIs can show a trend. Only unrestricted readers can see landscape-wide trends because those snapshots include cards outside a restricted reader's scope.

## Tried and ruled out

- Reusing the older snapshot startup check could leave the new snapshot table empty on upgrades when the old table already contained rows.
- Adding dashboard configuration to the workspace transfer guard's entity allowlist created a stale exception. The guard checks entity sections.
- Keep built-in names in DASHBOARD_NAMES in seed.py so translation and seed checks find them. Put the layouts in dashboard_defaults.py. Existing installations retain their saved layouts until an explicit reset or migration.

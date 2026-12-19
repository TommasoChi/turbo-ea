import type { NavItemDef } from "@/types";
export type { NavItemDef } from "@/types";

// Core leaf permissions come from ROUTE_PERMISSIONS; extensions keep their manifest permission.
export const NAV_ITEM_DEFS: NavItemDef[] = [
  { labelKey: "dashboard", icon: "dashboard", path: "/" },
  { labelKey: "inventory", icon: "inventory_2", path: "/inventory" },
  {
    labelKey: "reports", icon: "analytics", permission: "reports.ea_dashboard",
    children: [
      { labelKey: "reports.portfolio", icon: "dashboard", path: "/reports/portfolio" },
      { labelKey: "reports.flexiblePortfolio", icon: "dashboard_customize", path: "/reports/flexible-portfolio" },
      { labelKey: "reports.capabilityMap", icon: "grid_view", path: "/reports/capability-map" },
      { labelKey: "reports.lifecycle", icon: "timeline", path: "/reports/lifecycle" },
      { labelKey: "reports.dependencies", icon: "hub", path: "/reports/dependencies" },
      {
        labelKey: "reports.costLicensing", icon: "payments",
        children: [
          { labelKey: "reports.buildCost", icon: "request_quote", path: "/reports/build-cost" },
          { labelKey: "reports.cost", icon: "payments", path: "/reports/cost" },
          { labelKey: "reports.licensing", icon: "badge", path: "/reports/licensing" },
          { labelKey: "reports.endOfLife", icon: "update", path: "/reports/eol" },
        ],
      },
      { labelKey: "reports.matrix", icon: "table_chart", path: "/reports/matrix" },
      { labelKey: "reports.dataQuality", icon: "verified", path: "/reports/data-quality" },
      { labelKey: "reports.saved", icon: "bookmarks", path: "/reports/saved" },
    ],
  },
  {
    labelKey: "architecture", icon: "architecture",
    children: [
      {
        // Installed extensions still target these legacy group IDs.
        labelKey: "strategy_process", icon: "route",
        children: [
          { labelKey: "valueChain", icon: "conveyor_belt", path: "/value-chain" },
          { labelKey: "customerJourney", icon: "conversion_path", path: "/business-architecture/customer-journey" },
          { labelKey: "bpm", icon: "route", path: "/bpm" },
          { labelKey: "businessDiagram", icon: "schema", path: "/business-architecture/diagram" },
        ],
      },
      {
        labelKey: "app_data", icon: "apps",
        children: [
          { labelKey: "boRelationship", icon: "account_tree", path: "/application-architecture/bo-relationship" },
          { labelKey: "dataFlow", icon: "device_hub", path: "/application-architecture/data-flow" },
          { labelKey: "applicationDiagram", icon: "schema", path: "/application-architecture/diagram" },
        ],
      },
      {
        labelKey: "technologyArchitecture", icon: "memory",
        children: [
          { labelKey: "technologyDiagram", icon: "schema", path: "/technology-architecture/diagram" },
        ],
      },
      { labelKey: "diagrams", icon: "schema", path: "/diagrams" },
    ],
  },
  {
    labelKey: "ppm", icon: "view_timeline",
    children: [{ labelKey: "projectList", icon: "list", path: "/ppm" }],
  },
  {
    labelKey: "grc", icon: "policy",
    children: [
      { labelKey: "enterpriseArchitecture", icon: "gavel", path: "/grc?tab=governance" },
      { labelKey: "risk", icon: "warning", path: "/grc?tab=risk" },
      { labelKey: "compliance", icon: "shield", path: "/grc?tab=compliance" },
    ],
  },
  { labelKey: "todos", icon: "checklist", path: "/todos" },
];

export const NAV_ANCHORS = [
  ...NAV_ITEM_DEFS.map((item) => item.labelKey),
  "strategy_process", "app_data", "technologyArchitecture", "diagrams",
];

export const DEFAULT_NAV_PLACEMENT = "end";

/**
 * Index at which a contributed nav entry should be inserted.
 *
 * The frontend mirror of `resolve_placement` in
 * `backend/app/services/extensions/field_contributions.py` — same grammar
 * (`start` / `end` / `before:<anchor>` / `after:<anchor>`), same
 * degrade-to-default rule, so an author who has placed a field section
 * already knows how to place a nav entry.
 *
 * An anchor that is not currently in the bar is NOT an error: `bpm`, `ppm`
 * and `grc` come and go with their module flags, so a placement that names
 * one is right on some instances and unresolvable on others. It degrades to
 * the default rather than being dropped — the entry still appears, just where
 * it would have appeared without the hint.
 *
 * `order` contains current entry identities. AppLayout maps public core anchors
 * to those identities, so an extension's display label cannot impersonate one.
 */
export function resolveNavPlacement(
  order: string[],
  placement?: string | null,
  visibleHosts?: Record<string, string>,
): number {
  const spec = (placement || DEFAULT_NAV_PLACEMENT).trim();
  for (const candidate of [spec, DEFAULT_NAV_PLACEMENT]) {
    if (candidate === "start") return 0;
    if (candidate === "end") return order.length;
    const at = candidate.indexOf(":");
    const prefix = at < 0 ? candidate : candidate.slice(0, at);
    const anchorKey = at < 0 ? "" : candidate.slice(at + 1);
    const host = visibleHosts ? visibleHosts[anchorKey] : anchorKey;
    const index = host ? order.indexOf(host) : -1;
    if (index >= 0) return index + (prefix === "after" ? 1 : 0);
  }
  return order.length;
}

export const ADMIN_ITEM_DEFS: NavItemDef[] = [
  { labelKey: "admin.metamodel", icon: "settings_suggest", path: "/admin/metamodel" },
  { labelKey: "admin.usersAndRoles", icon: "group", path: "/admin/users" },
  { labelKey: "admin.surveys", icon: "assignment", path: "/admin/surveys" },
  { labelKey: "admin.automations", icon: "smart_toy", path: "/admin/automations" },
  { labelKey: "admin.extensions", icon: "extension", path: "/admin/extensions" },
  { labelKey: "admin.settings", icon: "settings", path: "/admin/settings" },
];

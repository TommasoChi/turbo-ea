import {
  useState,
  useEffect,
  useLayoutEffect,
  useCallback,
  useRef,
  useMemo,
  Fragment,
  type ReactNode,
} from "react";
import { useNavigate, useLocation, useNavigationType, Link as RouterLink } from "react-router";
import Box from "@mui/material/Box";
import AppBar from "@mui/material/AppBar";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import IconButton from "@mui/material/IconButton";
import Badge from "@mui/material/Badge";
import Button from "@mui/material/Button";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Alert from "@mui/material/Alert";
import Divider from "@mui/material/Divider";
import Snackbar from "@mui/material/Snackbar";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Drawer from "@mui/material/Drawer";
import List from "@mui/material/List";
import ListItemButton from "@mui/material/ListItemButton";
import Collapse from "@mui/material/Collapse";
import Tooltip from "@mui/material/Tooltip";
import useMediaQuery from "@mui/material/useMediaQuery";
import { alpha, darken, useTheme } from "@mui/material/styles";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import NotificationBell from "@/components/NotificationBell";
import NotificationPreferencesDialog from "@/components/NotificationPreferencesDialog";
import SponsorshipDialog from "@/components/SponsorshipDialog";
import { NAVBAR_DEFAULTS, STATUS_COLORS, brand } from "@/theme";
import { api, auth, setToken } from "@/api/client";
import { invalidateUserOptions } from "@/components/UserMultiSelect";
import { useAuthContext } from "@/hooks/AuthContext";
import ImpersonateRoleDialog from "@/features/admin/ImpersonateRoleDialog";
import { useEventStream } from "@/hooks/useEventStream";
import { useMetamodel } from "@/hooks/useMetamodel";
import { canCreateAnyCardType } from "@/components/RequirePermission";
import { useArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { useBpmEnabled } from "@/hooks/useBpmEnabled";
import { useGrcEnabled } from "@/hooks/useGrcEnabled";
import { useSponsorButtonEnabled } from "@/hooks/useSponsorButtonEnabled";
import { usePpmEnabled } from "@/hooks/usePpmEnabled";
import { useTurboLensReady } from "@/hooks/useTurboLensReady";
import { useValueChainEnabled } from "@/hooks/useValueChainEnabled";
import { useThemeMode } from "@/hooks/useThemeMode";
import { useAppTitle } from "@/hooks/useAppTitle";
import { useNavbarStyle } from "@/hooks/useNavbarStyle";
import { SUPPORTED_LOCALES, LOCALE_LABELS } from "@/i18n";
import { localeLabel, setAppLanguage } from "@/i18n/customLocales";
import { useEnabledLocales } from "@/hooks/useEnabledLocales";
import { useCustomLocales } from "@/hooks/useCustomLocales";
import SearchDialog from "@/components/SearchDialog";
import {
  getExtensionNavGroups,
  EXTENSION_NAV_GROUPS,
  getExtensionRoutesForGroup,
  useExtensionUI,
} from "@/lib/extensionHost";
import CreateCardDialog from "@/components/CreateCardDialog";
import {
  ADMIN_ITEM_DEFS,
  NAV_ITEM_DEFS,
  NAV_ANCHORS,
  resolveNavPlacement,
  type NavItemDef,
} from "@/layouts/navItems";
import { hasPermission, routePermissionsFor } from "@/components/RequirePermission";
import { canAccessPath, permissionForPath } from "@/lib/routePermissions";
import type { BadgeCounts, Card, NavItem } from "@/types";
import { isModifiedClick } from "@/lib/modifiedClick";

interface PermissionMap {
  [key: string]: boolean;
}

interface Props {
  children: ReactNode;
  user: { id: string; display_name: string; email: string | null; role: string; permissions?: PermissionMap; impersonated_role?: string | null; impersonated_role_label?: string | null };
  onLogout: () => void;
}

export default function AppLayout({ children, user, onLogout }: Props) {
  const navigate = useNavigate();
  const location = useLocation();
  const navigationType = useNavigationType();
  const { direction } = useTheme();
  const { t, i18n } = useTranslation("nav");
  const isMobile = useMediaQuery("(max-width:767px)");
  const isCompact = useMediaQuery("(max-width:1023px)");
  const isCondensed = useMediaQuery("(max-width:1279px)");
  const { bpmEnabled } = useBpmEnabled();
  const { archimateEnabled } = useArchimateEnabled();
  const { valueChainEnabled } = useValueChainEnabled();
  const { ppmEnabled } = usePpmEnabled();
  const { grcEnabled } = useGrcEnabled();
  const { sponsorButtonEnabled } = useSponsorButtonEnabled();
  const { turboLensReady } = useTurboLensReady();
  const { enabledLocales } = useEnabledLocales();
  const { customLocales } = useCustomLocales();
  const { mode, toggleMode } = useThemeMode();
  const appTitle = useAppTitle();
  const { bg: navBg, fg: navFg } = useNavbarStyle();
  // Derived translucent tints — one source (the configured text color) so the
  // whole navbar/drawer palette follows the admin-chosen colors.
  const nav = useMemo(
    () => ({
      bg: navBg,
      fg: navFg,
      fgMuted: alpha(navFg, 0.7), // inactive nav items
      fgSubtle: alpha(navFg, 0.6), // drawer search icon
      fgFaint: alpha(navFg, 0.5), // secondary text (drawer email, search placeholder)
      activeBg: alpha(navFg, 0.12), // active pill
      hoverBg: alpha(navFg, 0.1), // hover
      divider: alpha(navFg, 0.1), // drawer dividers
      fieldBg: alpha(navFg, 0.08), // drawer search field
    }),
    [navBg, navFg],
  );
  const uiExtensions = useExtensionUI();

  // License-attention banner: extension admins see when an installed
  // extension has entered its grace window or expired, driving the
  // air-gapped renewal loop (request a new license file by email).
  const [licenseAttention, setLicenseAttention] = useState<
    { key: string; entitlement_state: string }[]
  >([]);
  const canManageExtensions = !!user.permissions?.["*"] || !!user.permissions?.["admin.manage_extensions"];
  useEffect(() => {
    if (!canManageExtensions) {
      // Lost the permission (e.g. "View as role…"): a banner already shown goes too.
      setLicenseAttention([]);
      return;
    }
    let cancelled = false;
    api
      .get<{ key: string; version: string; entitlement_state: string }[]>("/extensions/status")
      .then((rows) => {
        if (cancelled) return;
        setLicenseAttention(
          rows.filter((r) => r.entitlement_state === "grace" || r.entitlement_state === "expired"),
        );
      })
      .catch(() => {
        /* endpoint absent or transient failure — no banner */
      });
    return () => {
      cancelled = true;
    };
  }, [canManageExtensions]);

  // Permission check helper
  const can = useCallback(
    (permission: string): boolean => {
      const perms = user.permissions;
      if (!perms) return false; // Fail-closed: deny if permissions haven't loaded
      if (perms["*"]) return true;
      return !!perms[permission];
    },
    [user.permissions]
  );

  // "Create card" is offered when the user can create at least ONE card type.
  // A per-card-type deny (discussion #1068) can take `inventory.create` away
  // for every type, and a per-type allow can grant it to a role that lacks it
  // globally — so the button follows the types, not the bare permission.
  const { types: metamodelTypes } = useMetamodel();
  const canCreateAnyType = useMemo(
    () => canCreateAnyCardType(user, metamodelTypes),
    [metamodelTypes, user]
  );

  const navItems = useMemo(() => {
    const coreNodes = new Set<NavItemDef>();
    const groupIds = new Map<NavItemDef, string>();
    const idFor = (def: NavItemDef) => coreNodes.has(def)
      ? `core:${def.labelKey}`
      : groupIds.get(def) ?? `extension-route:${def.path}`;
    const routePerms = routePermissionsFor(user);
    const hasPerm = (perm?: string | string[]) => !perm || hasPermission(routePerms, perm);
    const hasNavPerm = (def: NavItemDef) => {
      if (def.permission) return hasPerm(def.permission);
      // Governance keeps the former GRC host's gate without adding a fourth menu leaf.
      const path = def.path ?? (coreNodes.has(def) && def.labelKey === "grc" ? "/grc" : undefined);
      return !path || hasPerm(permissionForPath(path.split("?")[0]));
    };
    const moduleVisible = (def: NavItemDef) => {
      if (["bpm", "customerJourney"].includes(def.labelKey)) return bpmEnabled;
      if (def.labelKey === "valueChain") return valueChainEnabled;
      if (["businessDiagram", "applicationDiagram", "technologyDiagram"].includes(def.labelKey)) return archimateEnabled;
      if (["ppm", "reports.buildCost"].includes(def.labelKey)) return ppmEnabled;
      if (def.labelKey === "grc") return grcEnabled;
      return true;
    };
    const filterModules = (defs: NavItemDef[]): NavItemDef[] => defs
      .filter(moduleVisible)
      .map((def) => {
        const node = { ...def, children: def.children ? filterModules(def.children) : undefined };
        coreNodes.add(node);
        return node;
      });
    let items = filterModules(NAV_ITEM_DEFS);
    const coreHosts = new Map<string, NavItemDef>();
    const collectCoreHosts = (defs: NavItemDef[]) => {
      for (const def of defs) {
        if (!coreNodes.has(def) || !hasNavPerm(def)) continue;
        coreHosts.set(def.labelKey, def);
        collectCoreHosts(def.children ?? []);
      }
    };

    if (turboLensReady && can("turbolens.view")) {
      const turboLens = { labelKey: "turbolens", icon: "psychology", path: "/turbolens" };
      coreNodes.add(turboLens);
      items.find((item) => item.labelKey === "reports")?.children?.push(turboLens);
    }
    collectCoreHosts(items);
    if (!ppmEnabled && !coreHosts.has("grc")) {
      const at = items.findIndex((item) => item.labelKey === "architecture") + 1;
      const delivery = { labelKey: "delivery", icon: "architecture", path: "/reports/ea-delivery" };
      coreNodes.add(delivery);
      items.splice(at, 0, delivery);
    }

    for (const group of EXTENSION_NAV_GROUPS) {
      if (group === "admin") continue;
      const routes = getExtensionRoutesForGroup(group).map(({ route }) => ({
        labelKey: route.label, icon: route.icon, path: route.path, permission: route.permission,
      }));
      if (!routes.length) continue;
      const host = coreHosts.get(group);
      if (!host) {
        items.push(...routes);
        continue;
      }
      const children = host.children ?? [];
      const before = group === "reports" ? "/reports/saved" : group === "app_data" ? "/application-architecture/diagram" : undefined;
      const index = before ? children.findIndex((child) => child.path === before) : -1;
      children.splice(index < 0 ? children.length : index, 0, ...routes);
      host.children = children;
    }
    for (const { extKey, group, routes } of getExtensionNavGroups()) {
      const node = {
        labelKey: group.label, icon: group.icon, permission: group.permission,
        children: routes.map((route) => ({ labelKey: route.label, icon: route.icon, path: route.path, permission: route.permission })),
      };
      groupIds.set(node, `extension-group:${extKey}:${group.id}`);
      items.push(node);
    }

    const prune = (defs: NavItemDef[]): NavItemDef[] => defs.filter(hasNavPerm)
      .map((def) => {
        const children = def.children ? prune(def.children) : undefined;
        def.children = children?.length ? children : undefined;
        return def;
      })
      .filter((def) => def.path || def.children);
    items = prune(items);

    // Resolve legacy anchors only through descendants that actually survived filtering.
    const visibleHosts: Record<string, string> = {};
    const collectHosts = (defs: NavItemDef[], host: string) => {
      for (const def of defs) {
        if (!coreNodes.has(def)) continue;
        if (NAV_ANCHORS.includes(def.labelKey)) visibleHosts[def.labelKey] = host;
        collectHosts(def.children ?? [], host);
      }
    };
    for (const item of items) collectHosts([item], idFor(item));
    const placementTails = new Map<string, NavItemDef>();
    for (const { plugin } of uiExtensions) {
      for (const route of plugin.routes ?? []) {
        if (route.navGroup) continue;
        const entry: NavItemDef = { labelKey: route.label, icon: route.icon, path: route.path, permission: route.permission };
        if (!hasNavPerm(entry)) continue;
        const placement = route.navPlacement?.trim() || "end";
        let at = resolveNavPlacement(items.map(idFor), placement, visibleHosts);
        const previous = placementTails.get(placement);
        if (previous && (placement === "start" || placement.startsWith("after:"))) at = items.indexOf(previous) + 1;
        items.splice(at, 0, entry);
        placementTails.set(placement, entry);
      }
    }
    const resolve = (def: NavItemDef): NavItem => ({
      ...def, id: idFor(def), label: coreNodes.has(def) ? t(def.labelKey) : def.labelKey, children: def.children?.map(resolve),
    });
    return items.map(resolve);
  }, [bpmEnabled, archimateEnabled, valueChainEnabled, ppmEnabled, grcEnabled, turboLensReady, uiExtensions, can, user, t]);

  // Resolve admin item labels via i18n and filter based on permissions.
  // Extension routes that requested the "admin" nav group follow the core
  // entries, gated by the permission the extension declared on the route
  // (an `/ext/*` path is ungated in ROUTE_PERMISSIONS, so that is the only
  // gate); a user without it simply does not see the entry. Bundle labels
  // are rendered unchanged.
  const adminItems = useMemo(() => {
    const routePerms = routePermissionsFor(user);
    const core = ADMIN_ITEM_DEFS.filter((item) => canAccessPath(routePerms, item.path ?? "/")).map(
      (def) => ({ ...def, id: `core:${def.labelKey}`, label: t(def.labelKey) }),
    );
    const contributed = uiExtensions
      .flatMap(({ plugin }) => (plugin.routes ?? []).filter((r) => r.navGroup === "admin"))
      .filter((route) => !route.permission || hasPermission(user.permissions, route.permission))
      .map((route) => ({
        id: `extension-route:${route.path}`,
        labelKey: route.label,
        icon: route.icon,
        path: route.path,
        permission: route.permission,
        label: route.label,
      }));
    return [...core, ...contributed];
  }, [user, t, uiExtensions]);

  // Should the admin section be shown at all?
  const showAdmin = adminItems.length > 0;

  // A deep link the user asked for before signing in, that their role cannot
  // actually open — SsoCallback lands them here and leaves the path in router
  // state. Copied into local state so the message survives clearing that
  // state, and cleared immediately so a refresh cannot resurrect it.
  const [deniedPath, setDeniedPath] = useState<string | null>(null);
  const deniedFromState = (location.state as { deniedPath?: string } | null)?.deniedPath;
  useEffect(() => {
    if (!deniedFromState) return;
    setDeniedPath(deniedFromState);
    navigate(location.pathname + location.search, { replace: true, state: null });
  }, [deniedFromState, location.pathname, location.search, navigate]);

  // Reference Catalogue links, gated by the same table as their routes.
  const canOpen = useCallback(
    (path: string) => canAccessPath(routePermissionsFor(user), path),
    [user],
  );
  const canOpenAnyCatalogue =
    canOpen("/capability-catalogue") ||
    canOpen("/process-catalogue") ||
    canOpen("/value-stream-catalogue") ||
    canOpen("/principles-catalogue");

  const [userMenu, setUserMenu] = useState<HTMLElement | null>(null);
  const [navMenus, setNavMenus] = useState<{ el: HTMLElement; key: string }[]>([]);
  const pendingMenuFocus = useRef<HTMLElement | null>(null);
  useLayoutEffect(() => {
    const anchor = pendingMenuFocus.current;
    pendingMenuFocus.current = null;
    if (anchor?.isConnected) anchor.focus();
  }, [navMenus]);
  const closeNavMenus = () => setNavMenus([]);
  const openNavMenu = (el: HTMLElement, item: NavItem) => setNavMenus([{ el, key: item.id }]);
  const [searchDialogOpen, setSearchDialogOpen] = useState(false);
  const [impersonateDialogOpen, setImpersonateDialogOpen] = useState(false);
  const [stopImpersonatingBusy, setStopImpersonatingBusy] = useState(false);
  const { refreshUser } = useAuthContext();
  const handleStopImpersonating = useCallback(async () => {
    if (stopImpersonatingBusy) return;
    setStopImpersonatingBusy(true);
    try {
      const { access_token } = await auth.stopImpersonating();
      setToken(access_token);
      invalidateUserOptions();
      await refreshUser();
    } catch {
      // Best-effort — refreshUser will surface the real state on next poll.
    } finally {
      setStopImpersonatingBusy(false);
    }
  }, [refreshUser, stopImpersonatingBusy]);
  // Inline Create dialog mounted in the layout so the Create button works
  // from any route without navigating to /inventory first.
  const [createOpen, setCreateOpen] = useState(false);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const previousPathname = useRef(location.pathname);
  useEffect(() => {
    const pathnameChanged = previousPathname.current !== location.pathname;
    previousPathname.current = location.pathname;
    // Pages normalize their local query state with REPLACE after loading.
    if (!pathnameChanged && navigationType === "REPLACE") return;
    setNavMenus([]);
    setDrawerOpen(false);
  }, [location.key, location.pathname, navigationType]);
  // Keyed by group label — a single boolean expanded every group together.
  const [drawerGroupOpen, setDrawerGroupOpen] = useState<Record<string, boolean>>({});
  const [drawerAdminOpen, setDrawerAdminOpen] = useState(false);
  const [notifPrefsOpen, setNotifPrefsOpen] = useState(false);
  const [sponsorshipOpen, setSponsorshipOpen] = useState(false);
  const [langMenu, setLangMenu] = useState<HTMLElement | null>(null);
  // Reference Catalogues menu section starts collapsed by default — there are
  // now three catalogue links (capability, process, value stream) plus
  // principles, and most users only visit the section occasionally. Open
  // state is persisted in localStorage so frequent users only need to expand
  // once.
  const [refCatExpanded, setRefCatExpanded] = useState<boolean>(() => {
    try {
      return localStorage.getItem("refCatExpanded") === "true";
    } catch {
      return false;
    }
  });
  const toggleRefCat = useCallback(() => {
    setRefCatExpanded((prev) => {
      const next = !prev;
      try {
        localStorage.setItem("refCatExpanded", String(next));
      } catch {
        // localStorage may be disabled — best-effort persistence
      }
      return next;
    });
  }, []);
  const [badgeCounts, setBadgeCounts] = useState<BadgeCounts>({ open_todos: 0, pending_surveys: 0 });

  const handleLanguageChange = useCallback(
    async (locale: string) => {
      setLangMenu(null);
      setUserMenu(null);
      void setAppLanguage(locale);
      try {
        await api.patch(`/users/${user.id}`, { locale });
      } catch {
        // best-effort persistence
      }
    },
    [user.id],
  );

  const fetchBadgeCounts = useCallback(async () => {
    try {
      const res = await api.get<BadgeCounts>("/notifications/badge-counts");
      setBadgeCounts(res);
    } catch {
      // ignore
    }
  }, []);

  // Debounced badge refresh — coalesces rapid SSE events into one API call
  const badgeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const debouncedBadgeRefresh = useCallback(() => {
    if (badgeTimerRef.current) clearTimeout(badgeTimerRef.current);
    badgeTimerRef.current = setTimeout(() => fetchBadgeCounts(), 500);
  }, [fetchBadgeCounts]);

  // Refresh badge counts on relevant real-time events (debounced)
  useEventStream(
    useCallback(
      (event: Record<string, unknown>) => {
        const evt = event.event as string | undefined;
        if (
          evt === "notification.created" ||
          evt === "todo.created" ||
          evt === "todo.updated" ||
          evt === "todo.deleted" ||
          evt === "survey.sent" ||
          evt === "survey.responded"
        ) {
          debouncedBadgeRefresh();
        }
      },
      [debouncedBadgeRefresh],
    ),
    // Same reasoning as the bell: events missed while the stream was down are
    // gone, so re-read the counts on reconnect instead of waiting for the next
    // navigation.
    debouncedBadgeRefresh,
  );

  // Read on load, and again on every navigation (covers completing a todo,
  // responding to a survey).
  useEffect(() => {
    fetchBadgeCounts();
  }, [location.pathname, fetchBadgeCounts]);

  // Global Cmd/Ctrl+K keyboard shortcut to open search. A key something
  // closer already handled is left alone: an editable rich-text editor takes
  // Ctrl/Cmd+K for its link dialog (ProseMirror prevents the default of every
  // key it handles, before this bubble-phase listener runs).
  useEffect(() => {
    const handler = (e: KeyboardEvent) => {
      if (e.defaultPrevented) return;
      if ((e.metaKey || e.ctrlKey) && e.key === "k") {
        e.preventDefault();
        setSearchDialogOpen(true);
      }
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, []);

  const isActive = (path?: string) => {
    if (!path) return false;
    const target = new URL(path, window.location.origin);
    const matchesPath = location.pathname === target.pathname ||
      (target.pathname !== "/" && location.pathname.startsWith(`${target.pathname}/`));
    return matchesPath && [...target.searchParams].every(([key, value]) =>
      new URLSearchParams(location.search).get(key) === value);
  };
  const isItemActive = (item: NavItem): boolean =>
    isActive(item.path) || (item.id === "core:grc" && isActive("/grc")) ||
    !!item.children?.some(isItemActive);

  // A nav label may carry a literal "\n" (e.g. "Organization &\nProcess" —
  // a long group label that wraps to two lines in the top-bar dropdown
  // trigger) — a raw "\n" in a text node is collapsed by the browser
  // regardless of `white-space`, so it must be split and rendered with an
  // explicit <br/>, which nowrap still honors (nowrap only suppresses
  // automatic wrapping at whitespace, not forced breaks). Must use a
  // Fragment, not a <span>, per line: the desktop nav Button is
  // display:inline-flex, and wrapping each line in its own <span> turns
  // every line into a separate flex item laid out side-by-side in a row
  // (flex items ignore <br/>'s normal inline line-break behavior) — the
  // label rendered as "Organization &Process" on one line, no space, no
  // break. Bare text + <br/> siblings collapse into a single anonymous
  // flex item per the CSS flexbox spec, so <br/> behaves normally again.
  const renderMultilineLabel = (label: string) =>
    label.split("\n").map((part, i, arr) => (
      <Fragment key={i}>
        {part}
        {i < arr.length - 1 && <br />}
      </Fragment>
    ));

  const navBtnSx = (active: boolean) => ({
    color: active ? nav.fg : nav.fgMuted,
    textTransform: "none" as const,
    fontWeight: active ? 700 : 500,
    fontSize: isCondensed ? "0.75rem" : "0.85rem",
    minWidth: 0,
    flexShrink: 0,
    px: isCondensed ? 0.75 : 1.5,
    whiteSpace: "nowrap" as const,
    borderRadius: 1,
    bgcolor: active ? nav.activeBg : "transparent",
    "&:hover": { bgcolor: nav.hoverBg },
  });

  const drawerNav = (path?: string) => {
    if (path) navigate(path);
    setDrawerOpen(false);
  };

  const hasBadge = (path?: string) =>
    path === "/todos" && (badgeCounts.open_todos > 0 || badgeCounts.pending_surveys > 0);

  // ── Mobile drawer ───────────────────────────────────────────────────────

  const renderDrawerItem = (item: NavItem, parent = ""): ReactNode => {
    const key = `${parent}/${item.id}`;
    const active = isItemActive(item);
    if (item.children) return <Box key={key}>
      <ListItemButton
        aria-label={item.label}
        aria-expanded={!!drawerGroupOpen[key]}
        aria-current={active ? "page" : undefined}
        onClick={() => setDrawerGroupOpen((current) => ({ ...current, [key]: !current[key] }))}
        sx={{ borderRadius: 1, color: active ? nav.fg : nav.fgMuted, bgcolor: active ? nav.activeBg : "transparent" }}
      >
        <ListItemIcon sx={{ minWidth: 36, color: "inherit" }}>
          <MaterialSymbol icon={item.icon} size={20} color="inherit" />
        </ListItemIcon>
        <ListItemText primary={renderMultilineLabel(item.label)} />
        <MaterialSymbol icon={drawerGroupOpen[key] ? "expand_less" : "expand_more"} size={18} color="inherit" />
      </ListItemButton>
      <Collapse in={!!drawerGroupOpen[key]} unmountOnExit>
        <List disablePadding sx={{ paddingInlineStart: 2 }}>
          {item.children.map((child) => renderDrawerItem(child, key))}
        </List>
      </Collapse>
    </Box>;
    return <ListItemButton
      key={key}
      component={RouterLink}
      to={item.path!}
      selected={active}
      aria-current={active ? "page" : undefined}
      onClick={(event) => { if (!isModifiedClick(event)) drawerNav(); }}
      sx={{ borderRadius: 1, color: active ? nav.fg : nav.fgMuted, "&.Mui-selected": { color: nav.fg, bgcolor: nav.activeBg } }}
    >
      <ListItemIcon sx={{ minWidth: 36, color: "inherit" }}>
        <Badge color="error" variant="dot" invisible={!hasBadge(item.path)}>
          <MaterialSymbol icon={item.icon} size={20} color="inherit" />
        </Badge>
      </ListItemIcon>
      <ListItemText primary={item.label} />
    </ListItemButton>;
  };

  const renderDrawer = () => (
    <Drawer
      anchor="left"
      open={drawerOpen}
      onClose={() => setDrawerOpen(false)}
      PaperProps={{ sx: { width: 280, bgcolor: nav.bg } }}
    >
      {/* Brand header */}
      <Box
        sx={{ display: "flex", alignItems: "center", p: 2, cursor: "pointer" }}
        onClick={() => drawerNav("/")}
      >
        <img
          src="/api/v1/settings/logo"
          alt={appTitle}
          style={{ height: 45, maxWidth: 200, objectFit: "contain" }}
        />
      </Box>
      <Divider sx={{ borderColor: nav.divider }} />

      {/* Search button */}
      <Box sx={{ px: 2, py: 1.5 }}>
        <ListItemButton
          onClick={() => {
            setDrawerOpen(false);
            setSearchDialogOpen(true);
          }}
          sx={{
            borderRadius: 1,
            bgcolor: nav.fieldBg,
            color: nav.fgFaint,
            py: 0.75,
            px: 1.5,
            gap: 1,
          }}
        >
          <MaterialSymbol icon="search" size={20} color={nav.fgSubtle} />
          <Typography variant="body2" sx={{ flex: 1 }}>
            {t("search.placeholder")}
          </Typography>
        </ListItemButton>
      </Box>

      <List sx={{ px: 1 }}>
        {navItems.map((item) => renderDrawerItem(item))}

        {showAdmin && (
          <>
            <Divider sx={{ my: 1, borderColor: nav.divider }} />

            {/* Admin section */}
            <ListItemButton
              onClick={() => setDrawerAdminOpen((p) => !p)}
              sx={{
                borderRadius: 1,
                color: adminItems.some((item) => isActive(item.path)) ? nav.fg : nav.fgMuted,
              }}
            >
              <ListItemIcon sx={{ minWidth: 36, color: "inherit" }}>
                <MaterialSymbol icon="admin_panel_settings" size={20} color="inherit" />
              </ListItemIcon>
              <ListItemText primary={t("admin")} />
              <MaterialSymbol
                icon={drawerAdminOpen ? "expand_less" : "expand_more"}
                size={18}
                color="inherit"
              />
            </ListItemButton>
            <Collapse in={drawerAdminOpen}>
              <List disablePadding sx={{ pl: 2 }}>
                {adminItems.map((item) => (
                  <ListItemButton
                    key={item.id}
                    selected={isActive(item.path)}
                    onClick={() => item.path && drawerNav(item.path)}
                    sx={{ borderRadius: 1, color: nav.fgMuted, "&.Mui-selected": { color: nav.fg, bgcolor: nav.activeBg } }}
                  >
                    <ListItemIcon sx={{ minWidth: 32, color: "inherit" }}>
                      <MaterialSymbol icon={item.icon} size={18} color="inherit" />
                    </ListItemIcon>
                    <ListItemText primary={item.label} primaryTypographyProps={{ fontSize: "0.85rem" }} />
                  </ListItemButton>
                ))}
              </List>
            </Collapse>
          </>
        )}

        {canCreateAnyType && (
          <>
            <Divider sx={{ my: 1, borderColor: nav.divider }} />

            {/* Create */}
            <ListItemButton
              onClick={() => {
                setDrawerOpen(false);
                setCreateOpen(true);
              }}
              sx={{ borderRadius: 1, color: nav.fgMuted }}
            >
              <ListItemIcon sx={{ minWidth: 36, color: "inherit" }}>
                <MaterialSymbol icon="add" size={20} color="inherit" />
              </ListItemIcon>
              <ListItemText primary={t("createCard")} />
            </ListItemButton>
          </>
        )}
      </List>

      {/* User info at bottom */}
      <Box sx={{ mt: "auto", p: 2 }}>
        <Divider sx={{ mb: 1.5, borderColor: nav.divider }} />
        <Typography variant="body2" sx={{ color: nav.fg, fontWeight: 600 }}>
          {user.display_name}
        </Typography>
        <Typography variant="caption" sx={{ color: nav.fgFaint }}>
          {user.email}
        </Typography>
        <Button
          fullWidth
          size="small"
          sx={{ mt: 1, color: nav.fgMuted, textTransform: "none", justifyContent: "flex-start" }}
          startIcon={<MaterialSymbol icon="logout" size={18} />}
          onClick={() => { setDrawerOpen(false); onLogout(); }}
        >
          {t("common:actions.logout")}
        </Button>
      </Box>
    </Drawer>
  );

  return (
    <Box sx={{ display: "flex", flexDirection: "column", minHeight: "100vh" }}>
      <AppBar
        position="fixed"
        sx={{ bgcolor: nav.bg }}
        elevation={0}
      >
        <Toolbar sx={{ gap: 0.5 }}>
          {/* Hamburger (mobile) */}
          {isMobile && (
            <IconButton
              sx={{ color: nav.fg, mr: 0.5 }}
              onClick={() => setDrawerOpen(true)}
            >
              <MaterialSymbol icon="menu" size={24} />
            </IconButton>
          )}

          {/* Brand */}
          <Box
            component={RouterLink}
            to="/"
            sx={{
              display: "flex",
              alignItems: "center",
              mr: isMobile ? 0 : isCondensed ? 1.5 : 3,
              cursor: "pointer",
              textDecoration: "none",
            }}
          >
            <img
              src="/api/v1/settings/logo"
              alt={appTitle}
              style={{ height: 45, maxWidth: 200, objectFit: "contain" }}
            />
          </Box>

          {/* Desktop / tablet nav items */}
          {!isMobile && (
            <Box
              sx={{
                display: "flex",
                alignItems: "center",
                gap: 0.5,
                // Shrinkable + scrollable: with enough installed extensions the
                // nav used to push the notification bell and user menu off the
                // right edge (everything else in the toolbar is flexShrink: 0).
                minWidth: 0,
                overflowX: "auto",
                scrollbarWidth: "none",
                "&::-webkit-scrollbar": { display: "none" },
              }}
            >
              {navItems.map((item) =>
                item.children ? (
                  isCompact ? (
                    <Tooltip key={item.id} title={item.label}>
                      <IconButton
                        size="small"
                        sx={{ color: isItemActive(item) ? nav.fg : nav.fgMuted }}
                        aria-label={item.label}
                        aria-haspopup="menu"
                        aria-expanded={navMenus[0]?.key === item.id}
                        aria-current={isItemActive(item) ? "page" : undefined}
                        onClick={(e) => openNavMenu(e.currentTarget, item)}
                      >
                        <MaterialSymbol icon={item.icon} size={20} />
                      </IconButton>
                    </Tooltip>
                  ) : (
                    <Button
                      key={item.id}
                      size="small"
                      startIcon={<MaterialSymbol icon={item.icon} size={18} />}
                      endIcon={<MaterialSymbol icon="expand_more" size={16} />}
                      sx={navBtnSx(isItemActive(item))}
                      aria-label={item.label}
                        aria-haspopup="menu"
                        aria-expanded={navMenus[0]?.key === item.id}
                        aria-current={isItemActive(item) ? "page" : undefined}
                        onClick={(e) => openNavMenu(e.currentTarget, item)}
                    >
                      {renderMultilineLabel(item.label)}
                    </Button>
                  )
                ) : isCompact ? (
                  <Tooltip key={item.id} title={item.label}>
                    <IconButton
                      size="small"
                      sx={{
                        color: isActive(item.path) ? nav.fg : nav.fgMuted,
                        bgcolor: isActive(item.path) ? nav.activeBg : "transparent",
                      }}
                      // Render as a real anchor so Ctrl/Cmd+Click and middle-click
                      // open in a new tab natively.
                      {...(item.path ? { component: RouterLink, to: item.path } : {})}
                    >
                      <Badge color="error" variant="dot" invisible={!hasBadge(item.path)}>
                        <MaterialSymbol icon={item.icon} size={20} />
                      </Badge>
                    </IconButton>
                  </Tooltip>
                ) : (
                  <Button
                    key={item.id}
                    size="small"
                    startIcon={
                      <Badge color="error" variant="dot" invisible={!hasBadge(item.path)}>
                        <MaterialSymbol icon={item.icon} size={18} />
                      </Badge>
                    }
                    sx={navBtnSx(isActive(item.path))}
                    {...(item.path ? { component: RouterLink, to: item.path } : {})}
                  >
                    {item.label}
                  </Button>
                ),
              )}

            </Box>
          )}

          {navMenus.map((menu, level) => {
            const item = navMenus.slice(0, level + 1).reduce<NavItem | undefined>(
              (parent, entry, index) => (index === 0 ? navItems : parent?.children)?.find((node) => node.id === entry.key),
              undefined,
            );
            if (!item?.children) return null;
            const openChild = (el: HTMLElement, child: NavItem) =>
              setNavMenus((current) => [...current.slice(0, level + 1), { el, key: child.id }]);
            return <Menu
              key={navMenus.slice(0, level + 1).map((entry) => entry.key).join("/")}
              anchorEl={menu.el}
              open
              onClose={closeNavMenus}
              disableRestoreFocus={level > 0}
              anchorOrigin={{ vertical: level ? "top" : "bottom", horizontal: direction === "rtl" ? "left" : "right" }}
              transformOrigin={{ vertical: "top", horizontal: direction === "rtl" ? "right" : "left" }}
              MenuListProps={{
                "aria-label": item.label,
                onKeyDown: (event) => {
                  if (level && event.key === (direction === "rtl" ? "ArrowRight" : "ArrowLeft")) {
                    event.preventDefault();
                    event.stopPropagation();
                    pendingMenuFocus.current = menu.el;
                    setNavMenus((current) => current.slice(0, level));
                  }
                },
              }}
            >
              {item.children.flatMap((child, index) => [
                index > 0 && (child.path === "/reports/saved" || child.path === "/turbolens")
                  ? <Divider key={`divider-${child.path}`} sx={{ my: 0.5 }} />
                  : null,
                <MenuItem
                key={child.id}
                {...(child.children ? { "aria-haspopup": "menu" as const, "aria-expanded": navMenus[level + 1]?.key === child.id } : { component: RouterLink, to: child.path! })}
                selected={isItemActive(child)}
                onClick={(event) => {
                  if (child.children) openChild(event.currentTarget, child);
                  else if (!isModifiedClick(event)) closeNavMenus();
                }}
                onKeyDown={(event) => {
                  if (child.children && event.key === (direction === "rtl" ? "ArrowLeft" : "ArrowRight")) {
                    event.preventDefault();
                    event.stopPropagation();
                    openChild(event.currentTarget, child);
                  }
                }}
              >
                <ListItemIcon><MaterialSymbol icon={child.icon} size={18} /></ListItemIcon>
                <ListItemText>{child.label}</ListItemText>
                {child.children && <MaterialSymbol icon={direction === "rtl" ? "chevron_left" : "chevron_right"} size={18} />}
              </MenuItem>])}
            </Menu>;
          })}

          <Box sx={{ flex: 1 }} />

          {/* Search icon button */}
          {!isMobile && (
            <Tooltip title={t("search.tooltip", { shortcut: /Mac|iPod|iPhone|iPad/.test(navigator.platform) ? "\u2318K" : "Ctrl+K" })}>
              <IconButton
                sx={{ color: nav.fgMuted }}
                onClick={() => setSearchDialogOpen(true)}
              >
                <MaterialSymbol icon="search" size={22} />
              </IconButton>
            </Tooltip>
          )}

          {/* Create button — icon-only on mobile */}
          {canCreateAnyType && (
            isMobile ? (
              <Tooltip title={t("create")}>
                <IconButton
                  sx={{ color: nav.fg }}
                  onClick={() => setCreateOpen(true)}
                >
                  <MaterialSymbol icon="add_circle" size={24} />
                </IconButton>
              </Tooltip>
            ) : (
              <Button
                variant="contained"
                size="small"
                startIcon={<MaterialSymbol icon="add" size={18} />}
                sx={{ ml: 1.5, px: 2, textTransform: "none", flexShrink: 0 }}
                onClick={() => setCreateOpen(true)}
              >
                {t("create")}
              </Button>
            )
          )}

          {/* Notification bell */}
          <NotificationBell userId={user.id} color={nav.fg} />

          {/* User menu */}
          <IconButton
            sx={{ ml: isMobile ? 0 : 1, color: nav.fg, flexShrink: 0 }}
            onClick={(e) => setUserMenu(e.currentTarget)}
          >
            <MaterialSymbol icon="account_circle" size={28} />
          </IconButton>
          <Menu
            anchorEl={userMenu}
            open={!!userMenu}
            onClose={() => setUserMenu(null)}
          >
            <MenuItem disabled>
              <Typography variant="body2">{user.display_name}</Typography>
            </MenuItem>
            <MenuItem disabled>
              <Typography variant="caption" color="text.secondary">
                {user.email}
              </Typography>
            </MenuItem>
            <Box
              sx={{
                display: "flex",
                alignItems: "center",
                justifyContent: "space-between",
                gap: 1,
                px: 2,
                py: 0.75,
              }}
            >
              <Typography variant="caption" color="text.secondary" sx={{ fontSize: "0.72rem" }}>
                v{__APP_VERSION__}
              </Typography>
              {sponsorButtonEnabled && (
                <Button
                  size="small"
                  startIcon={<MaterialSymbol icon="volunteer_activism" size={16} />}
                  onClick={(e) => {
                    e.stopPropagation();
                    setUserMenu(null);
                    setSponsorshipOpen(true);
                  }}
                  sx={{
                    background: `linear-gradient(135deg, ${brand.sponsorFrom}, ${brand.sponsorTo})`,
                    color: "common.white",
                    textTransform: "none",
                    px: 1.25,
                    py: 0.25,
                    minHeight: 0,
                    fontSize: "0.72rem",
                    "&:hover": {
                      background: `linear-gradient(135deg, ${brand.sponsorFrom}, ${brand.sponsorTo})`,
                      filter: "brightness(0.95)",
                    },
                  }}
                >
                  {t("userMenu.sponsorship")}
                </Button>
              )}
            </Box>
            <Divider />
            <MenuItem
              onClick={() => {
                setUserMenu(null);
                setNotifPrefsOpen(true);
              }}
            >
              <ListItemIcon>
                <MaterialSymbol icon="notifications_active" size={18} />
              </ListItemIcon>
              <ListItemText>{t("userMenu.notificationSettings")}</ListItemText>
            </MenuItem>
            <MenuItem onClick={toggleMode}>
              <ListItemIcon>
                <MaterialSymbol icon={mode === "dark" ? "light_mode" : "dark_mode"} size={18} />
              </ListItemIcon>
              <ListItemText>{mode === "dark" ? t("userMenu.lightMode") : t("userMenu.darkMode")}</ListItemText>
            </MenuItem>
            <MenuItem onClick={(e) => setLangMenu(e.currentTarget)}>
              <ListItemIcon>
                <MaterialSymbol icon="translate" size={18} />
              </ListItemIcon>
              <ListItemText>{t("userMenu.language")}</ListItemText>
              <Typography variant="caption" color="text.secondary" sx={{ ml: 1 }}>
                {localeLabel(i18n.language, LOCALE_LABELS.en)}
              </Typography>
            </MenuItem>
            <MenuItem
              component="a"
              href="https://docs.turbo-ea.org/"
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => setUserMenu(null)}
            >
              <ListItemIcon>
                <MaterialSymbol icon="menu_book" size={18} />
              </ListItemIcon>
              <ListItemText>{t("userMenu.userManual")}</ListItemText>
            </MenuItem>
            {canOpenAnyCatalogue && <Divider />}
            {canOpenAnyCatalogue && (
              <MenuItem
                onClick={toggleRefCat}
                sx={{ minHeight: 32 }}
                aria-expanded={refCatExpanded}
              >
                <ListItemIcon>
                  <MaterialSymbol icon="library_books" size={18} />
                </ListItemIcon>
                <ListItemText
                  primaryTypographyProps={{
                    variant: "caption",
                    fontWeight: 700,
                    textTransform: "uppercase",
                    letterSpacing: 0.5,
                  }}
                >
                  {t("userMenu.referenceCatalogues")}
                </ListItemText>
                <MaterialSymbol
                  icon={refCatExpanded ? "expand_less" : "expand_more"}
                  size={18}
                />
              </MenuItem>
            )}
            <Collapse in={refCatExpanded} timeout="auto" unmountOnExit>
              {canOpen("/capability-catalogue") && (
                <MenuItem
                  component={RouterLink}
                  to="/capability-catalogue"
                  onClick={() => setUserMenu(null)}
                  sx={{ pl: 3 }}
                >
                  <ListItemIcon>
                    <MaterialSymbol icon="account_tree" size={18} />
                  </ListItemIcon>
                  <ListItemText>{t("userMenu.capabilityCatalogue")}</ListItemText>
                </MenuItem>
              )}
              {canOpen("/process-catalogue") && (
                <MenuItem
                  component={RouterLink}
                  to="/process-catalogue"
                  onClick={() => setUserMenu(null)}
                  sx={{ pl: 3 }}
                >
                  <ListItemIcon>
                    <MaterialSymbol icon="route" size={18} />
                  </ListItemIcon>
                  <ListItemText>{t("userMenu.processCatalogue")}</ListItemText>
                </MenuItem>
              )}
              {canOpen("/value-stream-catalogue") && (
                <MenuItem
                  component={RouterLink}
                  to="/value-stream-catalogue"
                  onClick={() => setUserMenu(null)}
                  sx={{ pl: 3 }}
                >
                  <ListItemIcon>
                    <MaterialSymbol icon="alt_route" size={18} />
                  </ListItemIcon>
                  <ListItemText>{t("userMenu.valueStreamCatalogue")}</ListItemText>
                </MenuItem>
              )}
              {canOpen("/principles-catalogue") && (
                <MenuItem
                  component={RouterLink}
                  to="/principles-catalogue"
                  onClick={() => setUserMenu(null)}
                  sx={{ pl: 3 }}
                >
                  <ListItemIcon>
                    <MaterialSymbol icon="bookmark_star" size={18} />
                  </ListItemIcon>
                  <ListItemText>{t("userMenu.principlesCatalogue")}</ListItemText>
                </MenuItem>
              )}
            </Collapse>
            {showAdmin && <Divider />}
            {showAdmin && (
              <MenuItem disabled sx={{ opacity: 0.7, minHeight: 32 }}>
                <ListItemIcon>
                  <MaterialSymbol icon="admin_panel_settings" size={18} />
                </ListItemIcon>
                <ListItemText primaryTypographyProps={{ variant: "caption", fontWeight: 700, textTransform: "uppercase", letterSpacing: 0.5 }}>{t("admin")}</ListItemText>
              </MenuItem>
            )}
            {showAdmin && adminItems.map((item) => (
              <MenuItem
                key={item.id}
                selected={isActive(item.path)}
                {...(item.path ? { component: RouterLink, to: item.path } : {})}
                onClick={() => setUserMenu(null)}
                sx={{ pl: 3 }}
              >
                <ListItemIcon>
                  <MaterialSymbol icon={item.icon} size={18} />
                </ListItemIcon>
                <ListItemText>{item.label}</ListItemText>
              </MenuItem>
            ))}
            {can("admin.impersonate") && !user.impersonated_role && <Divider />}
            {can("admin.impersonate") && !user.impersonated_role && (
              <MenuItem
                onClick={() => {
                  setUserMenu(null);
                  setImpersonateDialogOpen(true);
                }}
              >
                <ListItemIcon>
                  <MaterialSymbol icon="switch_account" size={18} />
                </ListItemIcon>
                <ListItemText>{t("userMenu.viewAsRole")}</ListItemText>
              </MenuItem>
            )}
            <Divider />
            <MenuItem
              onClick={() => {
                setUserMenu(null);
                onLogout();
              }}
            >
              <ListItemIcon>
                <MaterialSymbol icon="logout" size={18} />
              </ListItemIcon>
              <ListItemText>{t("common:actions.logout")}</ListItemText>
            </MenuItem>
          </Menu>
        </Toolbar>
      </AppBar>

      {/* Search dialog */}
      <SearchDialog open={searchDialogOpen} onClose={() => setSearchDialogOpen(false)} />

      {/* Create card dialog — global so the top-nav Create button works from
          any route without first navigating to /inventory. CreateCardDialog
          handles routing to /cards/{newId} on success. */}
      {canCreateAnyType && (
        <CreateCardDialog
          open={createOpen}
          onClose={() => setCreateOpen(false)}
          onCreate={async (data) => {
            const card = await api.post<Card>("/cards", data);
            return card.id;
          }}
        />
      )}

      {/* Notification preferences dialog */}
      <NotificationPreferencesDialog
        open={notifPrefsOpen}
        onClose={() => setNotifPrefsOpen(false)}
      />

      {/* Sponsorship dialog */}
      <SponsorshipDialog open={sponsorshipOpen} onClose={() => setSponsorshipOpen(false)} />

      {/* Language submenu */}
      <Menu
        anchorEl={langMenu}
        open={!!langMenu}
        onClose={() => setLangMenu(null)}
      >
        {SUPPORTED_LOCALES.filter((l) => enabledLocales.includes(l)).map((locale) => (
          <MenuItem
            key={locale}
            selected={i18n.language === locale}
            onClick={() => handleLanguageChange(locale)}
          >
            <ListItemText>{localeLabel(locale)}</ListItemText>
          </MenuItem>
        ))}
        {customLocales.map(({ code }) => (
          <MenuItem
            key={code}
            selected={i18n.language === code}
            onClick={() => handleLanguageChange(code)}
          >
            <ListItemText>{localeLabel(code)}</ListItemText>
          </MenuItem>
        ))}
      </Menu>

      {/* Mobile drawer */}
      {isMobile && renderDrawer()}

      {/* Role-impersonation picker (mounted globally so the user-menu
          entry can open it from any route). */}
      <ImpersonateRoleDialog
        open={impersonateDialogOpen}
        onClose={() => setImpersonateDialogOpen(false)}
        onSuccess={refreshUser}
      />

      {/* Main content */}
      <Box
        component="main"
        className="app-main-content"
        sx={{
          flexGrow: 1,
          bgcolor: "background.default",
          minHeight: "100vh",
          pt: "64px",
        }}
      >
        {user.impersonated_role && (
          <Box
            sx={{
              position: "sticky",
              top: 64,
              zIndex: 1099,
              bgcolor: STATUS_COLORS.warning,
              color: NAVBAR_DEFAULTS.bg,
              px: 2,
              py: 1,
              display: "flex",
              alignItems: "center",
              gap: 1.5,
              borderBottom: (theme) => `1px solid ${alpha(theme.palette.common.black, 0.12)}`,
              boxShadow: 1,
            }}
            role="status"
            aria-live="polite"
          >
            <MaterialSymbol icon="visibility" size={20} />
            <Typography variant="body2" sx={{ flexGrow: 1, fontWeight: 600 }}>
              {t("impersonation.banner", {
                role: user.impersonated_role_label || user.impersonated_role,
              })}
            </Typography>
            <Button
              size="small"
              variant="contained"
              color="inherit"
              onClick={handleStopImpersonating}
              disabled={stopImpersonatingBusy}
              sx={{
                bgcolor: NAVBAR_DEFAULTS.bg,
                color: NAVBAR_DEFAULTS.fg,
                "&:hover": { bgcolor: darken(NAVBAR_DEFAULTS.bg, 0.5) },
                textTransform: "none",
                fontWeight: 600,
              }}
            >
              {t("impersonation.stop")}
            </Button>
          </Box>
        )}
        {licenseAttention.length > 0 && (
          <Box
            sx={{
              px: 2,
              py: 1,
              bgcolor: "warning.main",
              color: "warning.contrastText",
              display: "flex",
              alignItems: "center",
              gap: 1,
              flexWrap: "wrap",
            }}
          >
            <MaterialSymbol icon="license" size={18} />
            <Typography variant="body2">
              {t("extensionLicense.banner", {
                defaultValue:
                  "Extension license attention needed: {{keys}}. Request a renewed license file and apply it under Admin → Extensions.",
                keys: licenseAttention
                  .map((r) => `${r.key} (${r.entitlement_state})`)
                  .join(", "),
              })}
            </Typography>
            <Button
              size="small"
              color="inherit"
              sx={{ ml: "auto" }}
              onClick={() => navigate("/admin/extensions")}
            >
              {t("extensionLicense.manage", { defaultValue: "Manage" })}
            </Button>
          </Box>
        )}
        <Box sx={{ p: { xs: 1.5, sm: 3 } }}>{children}</Box>
      </Box>
      <Snackbar
        open={!!deniedPath}
        autoHideDuration={6000}
        onClose={() => setDeniedPath(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        <Alert
          severity="info"
          variant="filled"
          onClose={() => setDeniedPath(null)}
          sx={{ width: "100%" }}
        >
          {t("common:accessDenied.redirectedToDashboard")}
        </Alert>
      </Snackbar>
    </Box>
  );
}

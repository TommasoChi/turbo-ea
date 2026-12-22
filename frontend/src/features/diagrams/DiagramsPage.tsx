import { useState, useEffect, useCallback, useMemo, useRef } from "react";
import { useNavigate } from "react-router";
import { Trans, useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Alert from "@mui/material/Alert";
import Typography from "@mui/material/Typography";
import MuiCard from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import CardActionArea from "@mui/material/CardActionArea";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import Dialog from "@mui/material/Dialog";
import DialogTitle from "@mui/material/DialogTitle";
import DialogContent from "@mui/material/DialogContent";
import DialogActions from "@mui/material/DialogActions";
import TextField from "@mui/material/TextField";
import InputAdornment from "@mui/material/InputAdornment";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import Chip from "@mui/material/Chip";
import Checkbox from "@mui/material/Checkbox";
import Collapse from "@mui/material/Collapse";
import Menu from "@mui/material/Menu";
import Autocomplete from "@mui/material/Autocomplete";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Drawer from "@mui/material/Drawer";
import useMediaQuery from "@mui/material/useMediaQuery";
import { alpha, useTheme } from "@mui/material/styles";
import MaterialSymbol from "@/components/MaterialSymbol";
import { FAVORITE_COLOR, STATUS_COLORS, brand, ARCHIMATE_DIAGRAM_COLOR } from "@/theme/tokens";
import OriginChip from "@/components/OriginChip";
import ShareDiagramDialog from "./ShareDiagramDialog";
import { useAuthContext } from "@/hooks/AuthContext";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useTypeLabel } from "@/hooks/useResolveLabel";
import { useDateFormat } from "@/hooks/useDateFormat";
import { api, ApiError } from "@/api/client";
import { getNativeDiagram } from "@/api/diagrams";
import { useLatestRequest } from "@/hooks/useLatestRequest";
import { versionError } from "@/features/archimate/versionError";
import FilteredArchimateView from "@/features/archimate/FilteredArchimateView";
import { listViewpoints } from "@/api/archimateViewpoints";
import type { ViewpointTab } from "@/api/diagrams";
import { hasPermission } from "@/components/RequirePermission";
import { useDiagramAccess } from "./useDiagramAccess";
import { ARCHIMATE_STUDIO_LIST } from "@/lib/routePermissions";
import type { ArchimateViewpoint, Card, DiagramSummary, DiagramGalleryRow, DiagramGroup, FilteredArchimateView as Projection, NativeVersion } from "@/types";
import CreateDiagramDialog from "./CreateDiagramDialog";
import NativeDiagramEditDialog from "./NativeDiagramEditDialog";
import ManageGroupsDialog from "./ManageGroupsDialog";
import AssignGroupsDialog from "./AssignGroupsDialog";
import DiagramsFilterSidebar, {
  type DiagramScope,
  type DiagramTypeFilter,
  DEFAULT_TYPE_FILTER,
  SIDEBAR_MIN_WIDTH,
  SIDEBAR_MAX_WIDTH,
} from "./DiagramsFilterSidebar";

type SortKey = "updated_at" | "created_at" | "name";

const DIAGRAM_ICON = "schema";
const ARCHIMATE_DIAGRAM_ICON = "hub";

/** The nav label each layer's scoped entry point uses (nav.json), reused for
 *  this page's own heading when it opens pre-scoped to that layer. */
const LAYER_TITLE_KEY: Record<ViewpointTab, string> = {
  business: "businessDiagram",
  application: "applicationDiagram",
  technology: "technologyDiagram",
};

interface Props {
  /** Set by the Business/Application & Data/Technology Architecture nav
   *  entries (App.tsx) -- opens straight onto that layer's ArchiMate
   *  diagrams instead of the unscoped "All diagrams" view, and scopes the
   *  create dialog's viewpoint picker to the same layer. DrawIO has no
   *  layer concept, so it stays reachable from here too (switch the Type
   *  filter), just not what this entry point opens on. */
  initialLayer?: ViewpointTab;
}

function FilteredProfileChip({ projection, identity }: {
  projection: { version: NativeVersion; identity: string } | null;
  identity: string;
}) {
  const { t } = useTranslation("archimate");
  if (projection?.identity !== identity || !projection.version) return null;
  return <Chip size="small" color="info" label={t("archimate:version.readOnly", { version: projection.version })} />;
}

export default function DiagramsPage({ initialLayer }: Props) {
  const { t } = useTranslation(["diagrams", "nav", "common", "archimate"]);
  const navigate = useNavigate();
  const theme = useTheme();
  const isMobile = useMediaQuery(theme.breakpoints.down("md"));
  const { formatDate } = useDateFormat();
  const { types: metamodelTypes } = useMetamodel();
  const typeLabel = useTypeLabel();
  const [diagrams, setDiagrams] = useState<DiagramGalleryRow[]>([]);
  const [groups, setGroups] = useState<DiagramGroup[]>([]);
  const [viewerId, setViewerId] = useState<string | null>(null);
  const [projection, setProjection] = useState<{ view: Projection; version: NativeVersion; identity: string } | null>(null);
  const [viewerError, setViewerError] = useState<string | false>(false);
  const [verifiedList, setVerifiedList] = useState<string | null>(null);
  const nativeEpoch = useRef(0);
  const { run: runViewer, cancel: cancelViewer } = useLatestRequest();
  const { run: runList } = useLatestRequest();

  // Filter sidebar: temporary drawer on mobile, inline collapsible rail on desktop
  // (mirrors the inventory sidebar). Collapse state + width persist across visits.
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(
    () => localStorage.getItem("diagrams_sidebar_collapsed") === "1",
  );
  const [sidebarWidth, setSidebarWidth] = useState(() => {
    const stored = Number(localStorage.getItem("diagrams_sidebar_width"));
    return stored >= SIDEBAR_MIN_WIDTH && stored <= SIDEBAR_MAX_WIDTH ? stored : 240;
  });
  const toggleSidebarCollapse = () => {
    setSidebarCollapsed((v) => {
      const next = !v;
      localStorage.setItem("diagrams_sidebar_collapsed", next ? "1" : "0");
      return next;
    });
  };
  const changeSidebarWidth = (w: number) => {
    setSidebarWidth(w);
    localStorage.setItem("diagrams_sidebar_width", String(w));
  };

  // Sidebar + search + sort state
  const [scope, setScope] = useState<DiagramScope>({ kind: "all" });
  // The page's own domain scope (below) enforces `initialLayer`; the sidebar's generic Layer
  // dropdown is a separate, finer 8-value ArchiMate taxonomy filter the user may still narrow
  // with on top of it, so it starts unset here rather than pre-seeded to `initialLayer` -- seeding
  // it would make the two compete on the exact same field and hide a viewpoint whose own `layer`
  // classification differs from a domain it is nonetheless tagged under (e.g. "Layered", layer
  // "other", tagged under all three domains).
  const [typeFilter, setTypeFilter] = useState<DiagramTypeFilter>(() =>
    initialLayer ? { kind: "archimate", layer: null, viewpointKey: null } : DEFAULT_TYPE_FILTER,
  );
  const [viewpoints, setViewpoints] = useState<ArchimateViewpoint[]>([]);
  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [sortBy, setSortBy] = useState<SortKey>("updated_at");
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set());

  // Cards for linking
  const [allCards, setAllCards] = useState<Card[]>([]);

  // Dialogs
  const [createOpen, setCreateOpen] = useState(false);
  const [manageOpen, setManageOpen] = useState(false);
  const [assignOpen, setAssignOpen] = useState(false);
  const [assignDiagram, setAssignDiagram] = useState<DiagramSummary | null>(null);

  const [editOpen, setEditOpen] = useState(false);
  const [editFailed, setEditFailed] = useState(false);
  const editGeneration = useRef(0);
  const [editDiagram, setEditDiagram] = useState<DiagramGalleryRow | null>(null);
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");
  const [editCardIds, setEditCardIds] = useState<string[]>([]);

  const [deleteOpen, setDeleteOpen] = useState(false);
  const [deleteDiagram, setDeleteDiagram] = useState<DiagramGalleryRow | null>(null);

  const [menuAnchor, setMenuAnchor] = useState<HTMLElement | null>(null);
  const [menuDiagram, setMenuDiagram] = useState<DiagramGalleryRow | null>(null);
  const [shareTarget, setShareTarget] = useState<{
    kind?: DiagramGalleryRow["kind"];
    id: string;
    name: string;
    is_published: boolean;
    public_slug: string | null;
    access_mode: "public" | "sso";
    allowed_email_domains: string[];
  } | null>(null);
  const { user } = useAuthContext();
  const { canCreateDrawio, canCreate, canEdit } = useDiagramAccess(user?.permissions);
  const permissionIdentity = JSON.stringify([user?.id, user?.role, user?.impersonated_role, user?.permissions, user?.type_permissions]);
  const permissionIdentityRef = useRef(permissionIdentity);
  permissionIdentityRef.current = permissionIdentity;
  const listKey = JSON.stringify([permissionIdentity, scope, typeFilter, search, sortBy]);
  const listKeyRef = useRef(listKey);
  listKeyRef.current = listKey;
  const verifiedListRef = useRef(verifiedList);
  verifiedListRef.current = verifiedList;
  const diagramsRef = useRef(diagrams);
  diagramsRef.current = diagrams;
  const heldNativeRows = useRef({ menuDiagram, editDiagram, deleteDiagram, assignDiagram, shareTarget });
  heldNativeRows.current = { menuDiagram, editDiagram, deleteDiagram, assignDiagram, shareTarget };

  const invalidateNativeActions = useCallback(() => {
    nativeEpoch.current += 1;
    const held = heldNativeRows.current;
    if (held.menuDiagram?.kind === "archimate") {
      setMenuAnchor(null);
      setMenuDiagram(null);
    }
    if (held.editDiagram?.kind === "archimate") {
      setEditOpen(false);
      setEditDiagram(null);
      setEditName("");
      setEditDesc("");
      setEditCardIds([]);
    }
    if (held.deleteDiagram?.kind === "archimate") {
      setDeleteOpen(false);
      setDeleteDiagram(null);
    }
    if (held.assignDiagram?.kind === "archimate") {
      setAssignOpen(false);
      setAssignDiagram(null);
    }
    if (held.shareTarget?.kind === "archimate") setShareTarget(null);
  }, []);
  const currentRow = (row: DiagramGalleryRow) => {
    if (row.kind !== "archimate") return row;
    if (verifiedListRef.current !== listKeyRef.current) return null;
    const current = diagramsRef.current.find(({ id }) => id === row.id);
    return current?.native_access === "filtered" ? null : current ?? null;
  };
  const nativeOperationCurrent = useCallback((row: { kind?: string } | null) => {
    const epoch = nativeEpoch.current;
    const key = listKeyRef.current;
    return () => row?.kind !== "archimate" || (epoch === nativeEpoch.current && key === listKeyRef.current && verifiedListRef.current === key);
  }, []);
  const nativeSurfaceVisible = (row: { kind?: string } | null) => row?.kind !== "archimate" || verifiedList === listKey;
  // Publishing is its own authority — a user who may edit diagrams is not
  // thereby allowed to expose one outside the instance.
  const canPublish = Boolean(
    user?.permissions?.["*"] || user?.permissions?.["diagrams.publish"],
  );
  // Same "can see some ArchiMate diagram" gate as the Architecture Studio list
  // route -- no point offering a filter option that would always 403.
  const showArchimateFilter = hasPermission(user?.permissions, ARCHIMATE_STUDIO_LIST);

  const typeMap = Object.fromEntries(metamodelTypes.map((mt) => [mt.key, mt]));

  // Debounce the search box.
  useEffect(() => {
    const h = setTimeout(() => setSearch(searchInput.trim()), 300);
    return () => clearTimeout(h);
  }, [searchInput]);

  const loadDiagrams = useCallback(() => {
    if (listKey !== listKeyRef.current) return;
    verifiedListRef.current = null;
    setVerifiedList(null);
    invalidateNativeActions();
    const params = new URLSearchParams();
    if (scope.kind === "mine") params.set("mine", "true");
    if (scope.kind === "favorites") params.set("favorites", "true");
    if (scope.kind === "group") params.set("group_id", scope.id);
    params.set("kind", typeFilter.kind);
    if (typeFilter.kind === "archimate" && typeFilter.viewpointKey) {
      params.set("viewpoint_key", typeFilter.viewpointKey);
    }
    if (search) params.set("search", search);
    params.set("sort_by", sortBy);
    const qs = params.toString();
    void runList(async ({ signal, isCurrent }) => {
      const rows = await api.get<DiagramGalleryRow[]>(`/diagrams?${qs}`, { signal }).catch(() => []);
      if (!isCurrent() || listKey !== listKeyRef.current) return;
      setDiagrams(rows);
      setVerifiedList(listKey);
    });
  }, [scope, typeFilter, search, sortBy, runList, listKey, invalidateNativeActions]);

  const closeViewer = () => {
    cancelViewer();
    setViewerId(null);
    setProjection(null);
    setViewerError(false);
  };
  const dismissStaleViewer = (refresh: boolean) => {
    closeViewer();
    if (refresh) loadDiagrams();
  };
  const viewerFailure = (error: unknown, isCurrent: () => boolean, refresh: boolean) => {
    if (!isCurrent()) return;
    if (error instanceof ApiError && [403, 404].includes(error.status)) {
      dismissStaleViewer(refresh);
      return;
    }
    setViewerError(versionError(error, t) ?? t("archimate:restricted.verifyFailed"));
  };
  const openFiltered = (id: string, refreshListOnExit = true) => {
    setViewerId(id);
    setProjection(null);
    setViewerError(false);
    void runViewer(async ({ signal, isCurrent }) => {
      const current = () => isCurrent() && permissionIdentity === permissionIdentityRef.current;
      let detail;
      try {
        detail = await getNativeDiagram(id, { signal }).then((doc) => {
          if (doc.kind === "archimate" && doc.native_access === "filtered" && doc.archimate_version !== "3.2") {
            throw new ApiError("Unsupported native profile", 422, "archimate_version_unavailable");
          }
          return doc;
        });
      } catch (error) {
        viewerFailure(error, current, refreshListOnExit);
        return;
      }
      if (!current()) return;
      if (detail?.kind === "archimate" && detail.native_access === "filtered") {
        setProjection({ view: detail.filtered_view, version: detail.archimate_version, identity: permissionIdentity });
        return;
      }
      dismissStaleViewer(refreshListOnExit);
    });
  };
  const viewerRecheck = useRef(() => {});
  viewerRecheck.current = () => { if (viewerId) openFiltered(viewerId, false); };
  const listRecheck = useRef(loadDiagrams);
  listRecheck.current = loadDiagrams;
  const previousViewerIdentity = useRef(permissionIdentity);
  useEffect(() => {
    if (previousViewerIdentity.current === permissionIdentity) return;
    previousViewerIdentity.current = permissionIdentity;
    viewerRecheck.current();
  }, [permissionIdentity]);
  useEffect(() => {
    const visible = () => {
      if (document.visibilityState !== "visible") return;
      listRecheck.current();
      viewerRecheck.current();
    };
    document.addEventListener("visibilitychange", visible);
    return () => document.removeEventListener("visibilitychange", visible);
  }, []);

  const loadGroups = useCallback(() => {
    api
      .get<DiagramGroup[]>("/diagram-groups")
      .then(setGroups)
      .catch(() => {});
  }, []);

  useEffect(() => {
    loadDiagrams();
  }, [loadDiagrams]);

  useEffect(() => {
    loadGroups();
    api
      .get<{ items: Card[] }>("/cards?page_size=500")
      .then((res) => setAllCards(res.items))
      .catch(() => {});
  }, [loadGroups]);

  // Only fetched for someone who could ever use the ArchiMate type filter --
  // for everyone else it would just 403.
  useEffect(() => {
    if (!showArchimateFilter) return;
    listViewpoints()
      .then(setViewpoints)
      .catch(() => setViewpoints([]));
  }, [showArchimateFilter]);

  const toggleFavorite = useCallback(
    async (d: DiagramGalleryRow, e: React.MouseEvent) => {
      e.stopPropagation();
      const current = nativeOperationCurrent(d);
      const next = !d.is_favorite;
      // Optimistic update
      setDiagrams((prev) =>
        prev.map((x) => (x.id === d.id ? { ...x, is_favorite: next } : x)),
      );
      try {
        if (next) await api.post(`/diagrams/${d.id}/favorite`);
        else await api.delete(`/diagrams/${d.id}/favorite`);
      } catch {
        if (!current()) return;
        // Revert on failure
        setDiagrams((prev) =>
          prev.map((x) => (x.id === d.id ? { ...x, is_favorite: !next } : x)),
        );
        return;
      }
      // When viewing the Favorites scope, an un-favorite should drop the card.
      if (current() && scope.kind === "favorites" && !next) loadDiagrams();
    },
    [scope, loadDiagrams, nativeOperationCurrent],
  );

  const openEdit = (d: DiagramGalleryRow) => {
    const row = currentRow(d);
    if (!row) return;
    setEditDiagram(row);
    setEditName(row.name);
    setEditDesc(row.description || "");
    setEditCardIds(row.card_ids || []);
    editGeneration.current += 1;
    setEditFailed(false);
    setEditOpen(true);
    setMenuAnchor(null);
  };

  const handleEdit = async () => {
    if (!editDiagram || !editName.trim() || !currentRow(editDiagram)) return;
    const current = nativeOperationCurrent(editDiagram);
    const generation = editGeneration.current;
    setEditFailed(false);
    try {
      await api.patch(`/diagrams/${editDiagram.id}`, {
        name: editName.trim(),
        description: editDesc.trim() || null,
        card_ids: editCardIds,
      });
      if (!current()) return;
      setEditOpen(false);
      setEditDiagram(null);
      loadDiagrams();
    } catch {
      if (generation === editGeneration.current) setEditFailed(true);
    }
  };

  const openDelete = (d: DiagramGalleryRow) => {
    const row = currentRow(d);
    if (!row) return;
    setDeleteDiagram(row);
    setDeleteOpen(true);
    setMenuAnchor(null);
  };

  const handleDelete = async () => {
    if (!deleteDiagram || !currentRow(deleteDiagram)) return;
    const current = nativeOperationCurrent(deleteDiagram);
    await api.delete(`/diagrams/${deleteDiagram.id}`);
    if (!current()) return;
    setDeleteOpen(false);
    setDeleteDiagram(null);
    loadDiagrams();
  };

  const openAssign = (d: DiagramGalleryRow) => {
    const row = currentRow(d);
    if (!row || row.native_access === "filtered" || !row.card_ids || row.card_count === undefined) return;
    setAssignDiagram({ ...row, card_ids: row.card_ids, card_count: row.card_count });
    setAssignOpen(true);
    setMenuAnchor(null);
  };

  const openMenu = (e: React.MouseEvent<HTMLElement>, d: DiagramGalleryRow) => {
    e.stopPropagation();
    const row = currentRow(d);
    if (!row) return;
    setMenuAnchor(e.currentTarget);
    setMenuDiagram(row);
  };

  const fmtDate = (iso?: string) => (iso ? formatDate(iso) : "");

  const toggleCollapse = (key: string) =>
    setCollapsed((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });

  // Neither filter has a backend param (the sidebar already has the whole catalog to cascade
  // from) -- both are applied here, client-side, against the viewpoint catalog. Skipped once a
  // specific viewpoint is chosen (the server already scoped `diagrams` to exactly that one).
  const visibleDiagrams = useMemo(() => {
    let result = diagrams.filter((d) => d.kind !== "archimate" || verifiedList === listKey);
    if (typeFilter.kind !== "archimate" || typeFilter.viewpointKey) return result;
    if (initialLayer) {
      // The page's own permanent scope: every tab a viewpoint is tagged under (`domains`), not
      // just its single `layer` classification -- a viewpoint can genuinely belong to more than
      // one architecture domain.
      const domainsByViewpoint = new Map(viewpoints.map((v) => [v.key, v.domains]));
      result = result.filter((d) =>
        (domainsByViewpoint.get(d.viewpoint_key ?? "") ?? []).includes(initialLayer),
      );
    }
    if (typeFilter.layer) {
      const layerByViewpoint = new Map(viewpoints.map((v) => [v.key, v.layer]));
      result = result.filter((d) => layerByViewpoint.get(d.viewpoint_key ?? "") === typeFilter.layer);
    }
    return result;
  }, [diagrams, viewpoints, typeFilter, initialLayer, verifiedList, listKey]);

  // Group diagrams by group for the grouped view (only when not filtered to a
  // single group). Multi-group diagrams appear under each of their groups.
  const grouped = useMemo(() => {
    const out: { key: string; label: string; color?: string | null; items: DiagramGalleryRow[] }[] =
      [];
    for (const g of groups) {
      const items = visibleDiagrams.filter((d) => (d.group_ids || []).includes(g.id));
      if (items.length) out.push({ key: g.id, label: g.name, color: g.color, items });
    }
    const ungrouped = visibleDiagrams.filter((d) => !(d.group_ids || []).length);
    if (ungrouped.length)
      out.push({ key: "__ungrouped", label: t("gallery.ungrouped"), items: ungrouped });
    return out;
  }, [visibleDiagrams, groups, t]);

  const openDiagram = (d: DiagramGalleryRow) => {
    if (d.kind === "archimate" && d.native_access === "filtered") {
      openFiltered(d.id);
      return;
    }
    void navigate(d.kind === "archimate" ? `/admin/architectureStudio/${d.id}` : `/diagrams/${d.id}`);
  };

  const renderCardMenu = (d: DiagramGalleryRow) => {
    if (d.native_access === "filtered" || (!canEdit(d) && !canPublish)) return null;
    return <IconButton
      size="small"
      sx={{
        position: "absolute",
        top: 2,
        right: 2,
        bgcolor: alpha(theme.palette.background.paper, 0.85),
        "&:hover": { bgcolor: alpha(theme.palette.background.paper, 0.95) },
      }}
      onClick={(e) => openMenu(e, d)}
    >
      <MaterialSymbol icon="more_vert" size={16} />
    </IconButton>;
  };
  const renderCard = (d: DiagramGalleryRow) => (
    <MuiCard key={d.id} sx={{ position: "relative" }}>
      <CardActionArea onClick={() => openDiagram(d)}>
        {/* Thumbnail */}
        <Box
          sx={{
            height: 104,
            overflow: "hidden",
            bgcolor: "action.hover",
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            borderBottom: 1,
            borderColor: "divider",
          }}
        >
          {d.thumbnail ? (
            <img
              src={
                d.thumbnail.startsWith("data:")
                  ? d.thumbnail
                  : `data:image/svg+xml;base64,${btoa(unescape(encodeURIComponent(d.thumbnail)))}`
              }
              alt={d.name}
              style={{ maxWidth: "100%", maxHeight: "100%", objectFit: "contain" }}
            />
          ) : (
            <MaterialSymbol
              icon={d.kind === "archimate" ? ARCHIMATE_DIAGRAM_ICON : DIAGRAM_ICON}
              size={36}
              color={theme.palette.action.disabled}
            />
          )}
        </Box>

        <CardContent sx={{ p: 1.25, "&:last-child": { pb: 1.25 } }}>
          <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, mb: 0.25 }}>
            <MaterialSymbol
              icon={d.kind === "archimate" ? ARCHIMATE_DIAGRAM_ICON : DIAGRAM_ICON}
              size={18}
              color={d.kind === "archimate" ? ARCHIMATE_DIAGRAM_COLOR : brand.primary}
            />
            <Typography variant="body2" fontWeight={600} noWrap sx={{ flex: 1 }}>
              {d.name}
            </Typography>
          </Box>
          <Box
            sx={{
              display: "flex",
              alignItems: "center",
              gap: 0.5,
              flexWrap: "wrap",
              minHeight: 20,
            }}
          >
            {!!d.card_count && (
              <Chip
                size="small"
                label={d.card_count}
                icon={<MaterialSymbol icon="widgets" size={12} />}
                variant="outlined"
                sx={{ height: 20, "& .MuiChip-label": { px: 0.5, fontSize: 11 } }}
              />
            )}
            <Typography variant="caption" color="text.secondary" noWrap sx={{ ml: "auto" }}>
              {d.created_by_name ? `${t("gallery.byAuthor", { name: d.created_by_name })} · ` : ""}
              {fmtDate(d.updated_at)}
            </Typography>
            <OriginChip origin={d.created_via} name={d.created_by_name} at={d.created_at} />
          </Box>
        </CardContent>
      </CardActionArea>

      {/* Favorite star */}
      <Tooltip title={d.is_favorite ? t("gallery.favorite.remove") : t("gallery.favorite.add")}>
        <IconButton
          size="small"
          onClick={(e) => toggleFavorite(d, e)}
          sx={{
            position: "absolute",
            top: 2,
            left: 2,
            bgcolor: alpha(theme.palette.background.paper, 0.85),
            "&:hover": { bgcolor: alpha(theme.palette.background.paper, 0.95) },
          }}
        >
          <MaterialSymbol
            icon="star"
            size={16}
            color={d.is_favorite ? FAVORITE_COLOR : STATUS_COLORS.neutral}
            style={d.is_favorite ? { fontVariationSettings: "'FILL' 1" } : undefined}
          />
        </IconButton>
      </Tooltip>

      {/* More menu */}
      {renderCardMenu(d)}
    </MuiCard>
  );

  const cardGrid = (items: DiagramGalleryRow[]) => (
    <Box
      sx={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))",
        gap: 1.5,
      }}
    >
      {items.map(renderCard)}
    </Box>
  );

  const showGrouped = scope.kind !== "group";
  const assignCurrent = nativeOperationCurrent(assignDiagram);
  const openShare = async () => {
    if (!menuDiagram) return;
    const row = currentRow(menuDiagram);
    if (!row) return;
    const current = nativeOperationCurrent(row);
    setMenuAnchor(null);
    // The summary row does not carry publish state; fetch the
    // diagram so the dialog opens on the real current values.
    try {
      const full = await api.get<{
        id: string;
        name: string;
        is_published: boolean;
        public_slug: string | null;
        access_mode: "public" | "sso";
        allowed_email_domains: string[];
        native_access?: "full" | "filtered";
      }>(`/diagrams/${menuDiagram.id}`);
      if (!current() || full.native_access === "filtered") return;
      setShareTarget({
        kind: row.kind,
        id: full.id,
        name: full.name,
        is_published: full.is_published,
        public_slug: full.public_slug,
        access_mode: full.access_mode,
        allowed_email_domains: full.allowed_email_domains || [],
      });
    } catch {
      // Non-fatal — the menu simply closes.
    }
  };
  const renderMenu = () => (
    <>
      {menuDiagram && nativeSurfaceVisible(menuDiagram) && <Menu anchorEl={menuAnchor} open={!!menuAnchor} onClose={() => setMenuAnchor(null)}>
        <MenuItem
          onClick={() => {
            if (currentRow(menuDiagram)) openDiagram(menuDiagram);
            setMenuAnchor(null);
          }}
        >
          <ListItemIcon>
            <MaterialSymbol icon="open_in_new" size={18} />
          </ListItemIcon>
          <ListItemText>{t("gallery.menu.open")}</ListItemText>
        </MenuItem>
        {canEdit(menuDiagram) && (<MenuItem
          onClick={() => {
            if (menuDiagram) openEdit(menuDiagram);
          }}
        >
          <ListItemIcon>
            <MaterialSymbol icon="edit" size={18} />
          </ListItemIcon>
          <ListItemText>{t("gallery.menu.renameEdit")}</ListItemText>
        </MenuItem>)}
        {canCreateDrawio && canEdit(menuDiagram) && (<MenuItem
          onClick={() => {
            if (menuDiagram) openAssign(menuDiagram);
          }}
        >
          <ListItemIcon>
            <MaterialSymbol icon="folder" size={18} />
          </ListItemIcon>
          <ListItemText>{t("gallery.menu.addToGroups")}</ListItemText>
        </MenuItem>)}
        {canPublish && (
          <MenuItem
            onClick={openShare}
          >
            <ListItemIcon>
              <MaterialSymbol icon="share" size={18} />
            </ListItemIcon>
            <ListItemText>{t("gallery.menu.share")}</ListItemText>
          </MenuItem>
        )}
        {canEdit(menuDiagram) && (<MenuItem
          onClick={() => {
            if (menuDiagram) openDelete(menuDiagram);
          }}
          sx={{ color: "error.main" }}
        >
          <ListItemIcon>
            <MaterialSymbol icon="delete" size={18} color={theme.palette.error.main} />
          </ListItemIcon>
          <ListItemText>{t("common:actions.delete")}</ListItemText>
        </MenuItem>)}
      </Menu>}
    </>
  );

  const renderGroups = () => (
    <>
      <ManageGroupsDialog
        open={manageOpen}
        onClose={() => setManageOpen(false)}
        groups={groups}
        onChanged={() => {
          loadGroups();
          loadDiagrams();
        }}
      />

      {assignDiagram && nativeSurfaceVisible(assignDiagram) && <AssignGroupsDialog
        open={assignOpen}
        onClose={() => setAssignOpen(false)}
        diagram={assignDiagram}
        groups={groups}
        onSaved={(groupIds) => {
          if (!assignCurrent()) return;
          // The PUT is authoritative for this diagram's group_ids, so update
          // the gallery in place immediately (same pattern as the favorite
          // toggle) — the group and diagram appear without a refresh.
          if (assignDiagram) {
            setDiagrams((prev) =>
              prev.map((d) =>
                d.id === assignDiagram.id ? { ...d, group_ids: groupIds } : d,
              ),
            );
          }
          // Refresh the group list for updated counts and any inline-created group.
          loadGroups();
        }}
        onGroupsChanged={() => { if (assignCurrent()) loadGroups(); }}
      />}
    </>
  );

  const renderDialogs = () => (
    <>
      {renderMenu()}
      {shareTarget && nativeSurfaceVisible(shareTarget) && (
        <ShareDiagramDialog
          open
          diagramId={shareTarget.id}
          diagramName={shareTarget.name}
          initial={{
            is_published: shareTarget.is_published,
            public_slug: shareTarget.public_slug,
            access_mode: shareTarget.access_mode,
            allowed_email_domains: shareTarget.allowed_email_domains,
          }}
          onClose={() => setShareTarget(null)}
        />
      )}

      <CreateDiagramDialog
        open={createOpen && canCreate}
        onClose={() => setCreateOpen(false)}
        archimateTab={initialLayer ?? null}
      />

      {canCreateDrawio && renderGroups()}

      {/* Edit Dialog */}
      <Dialog open={viewerId !== null} onClose={closeViewer} maxWidth="lg" fullWidth>
        <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap" }}>
          {t("archimate:restricted.title")}
          <FilteredProfileChip projection={projection} identity={permissionIdentity} />
        </DialogTitle>
        <DialogContent>
          {viewerError && <Alert severity="warning" action={<Button color="inherit" onClick={() => { if (viewerId) openFiltered(viewerId); }}>{t("archimate:errors.retry")}</Button>}>{viewerError}</Alert>}
          {projection?.identity === permissionIdentity && <FilteredArchimateView view={projection.view} />}
        </DialogContent>
        <DialogActions><Button onClick={closeViewer}>{t("common:actions.close")}</Button></DialogActions>
      </Dialog>
      {editOpen && editDiagram?.kind === "archimate" && nativeSurfaceVisible(editDiagram) && <NativeDiagramEditDialog key={editDiagram.id} diagramId={editDiagram.id} onClose={() => { setEditOpen(false); setEditDiagram(null); }} onSaved={() => { setEditOpen(false); setEditDiagram(null); loadDiagrams(); }} onInvalidate={() => { loadDiagrams(); }} />}
      {canCreateDrawio && editDiagram && editDiagram.kind !== "archimate" && nativeSurfaceVisible(editDiagram) && <Dialog open={editOpen} onClose={() => setEditOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>{t("gallery.editDiagram")}</DialogTitle>
        <DialogContent>
          {editFailed && <Alert severity="error">{t("common:errors.generic")}</Alert>}
          <TextField
            fullWidth
            label={t("common:labels.name")}
            value={editName}
            onChange={(e) => setEditName(e.target.value)}
            sx={{ mt: 1, mb: 2 }}
            autoFocus
            onKeyDown={(e) => {
              if (e.key === "Enter" && editName.trim()) void handleEdit();
            }}
          />
          <TextField
            fullWidth
            label={t("common:labels.description")}
            value={editDesc}
            onChange={(e) => setEditDesc(e.target.value)}
            multiline
            rows={3}
            sx={{ mb: 2 }}
          />
          <Autocomplete
            multiple
            options={allCards}
            getOptionLabel={(opt) => opt.name}
            groupBy={(opt) => typeLabel(typeMap[opt.type]) || opt.type}
            value={allCards.filter((c) => editCardIds.includes(c.id))}
            onChange={(_, newVal) => setEditCardIds(newVal.map((v) => v.id))}
            disableCloseOnSelect
            renderOption={(props, option, { selected }) => (
              <li {...props} key={option.id}>
                <Checkbox size="small" checked={selected} sx={{ mr: 1 }} />
                <MaterialSymbol
                  icon={typeMap[option.type]?.icon || "apps"}
                  size={18}
                  color={typeMap[option.type]?.color}
                />
                <Box component="span" sx={{ ml: 0.5 }}>
                  {option.name}
                </Box>
              </li>
            )}
            renderInput={(params) => (
              <TextField
                {...params}
                label={t("gallery.linkedCards")}
                helperText={t("gallery.linkedCardsHelperText")}
              />
            )}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setEditOpen(false)}>{t("common:actions.cancel")}</Button>
          <Button variant="contained" onClick={handleEdit} disabled={!editName.trim()}>
            {t("common:actions.save")}
          </Button>
        </DialogActions>
      </Dialog>}

      {/* Delete Confirmation */}
      {deleteDiagram && canEdit(deleteDiagram) && nativeSurfaceVisible(deleteDiagram) && <Dialog open={deleteOpen} onClose={() => setDeleteOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>{t("gallery.delete.title")}</DialogTitle>
        <DialogContent>
          <Typography>
            <Trans
              i18nKey="gallery.delete.confirm"
              ns="diagrams"
              values={{ name: deleteDiagram?.name }}
              components={{ strong: <strong /> }}
            />
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setDeleteOpen(false)}>{t("common:actions.cancel")}</Button>
          <Button variant="contained" color="error" onClick={handleDelete}>
            {t("common:actions.delete")}
          </Button>
        </DialogActions>
      </Dialog>}
    </>
  );

  const openGroups = () => {
    setFiltersOpen(false);
    setManageOpen(true);
  };
  const onManageGroups = canCreateDrawio ? openGroups : undefined;
  const emptyLabel = () => {
    if (search || scope.kind !== "all" || typeFilter.kind !== "all") return t("gallery.noResults");
    return t(canCreate ? "gallery.empty" : "gallery.emptyViewer");
  };

  return (
    <Box sx={{ display: "flex", height: "calc(100vh - 64px)", m: { xs: -1.5, sm: -3 } }}>
      {/* Sidebar — temporary Drawer on mobile, inline collapsible rail on desktop */}
      {isMobile ? (
        <Drawer
          open={filtersOpen}
          onClose={() => setFiltersOpen(false)}
          PaperProps={{ sx: { width: 300 } }}
        >
          <DiagramsFilterSidebar
            scope={scope}
            onScopeChange={setScope}
            groups={groups}
            onManageGroups={onManageGroups}
            collapsed={false}
            onToggleCollapse={() => setFiltersOpen(false)}
            width={300}
            onWidthChange={() => {}}
            onAfterChange={() => setFiltersOpen(false)}
            typeFilter={typeFilter}
            onTypeFilterChange={setTypeFilter}
            showArchimateFilter={showArchimateFilter}
            viewpoints={viewpoints}
          />
        </Drawer>
      ) : (
        <DiagramsFilterSidebar
          scope={scope}
          onScopeChange={setScope}
          groups={groups}
          onManageGroups={onManageGroups}
          collapsed={sidebarCollapsed}
          onToggleCollapse={toggleSidebarCollapse}
          width={sidebarWidth}
          onWidthChange={changeSidebarWidth}
          typeFilter={typeFilter}
          onTypeFilterChange={setTypeFilter}
          showArchimateFilter={showArchimateFilter}
          viewpoints={viewpoints}
        />
      )}

      <Box sx={{ flex: 1, minWidth: 0, overflow: "auto", p: { xs: 1.5, sm: 2 } }}>
        {/* Header */}
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mb: 2, flexWrap: "wrap" }}>
          {isMobile && (
            <Tooltip title={t("gallery.filters")}>
              <IconButton onClick={() => setFiltersOpen(true)} size="small">
                <MaterialSymbol icon="filter_list" size={22} />
              </IconButton>
            </Tooltip>
          )}
          <Typography variant="h5" fontWeight={600}>
            {initialLayer ? t(`nav:${LAYER_TITLE_KEY[initialLayer]}`) : t("page.title")}
          </Typography>
          <Chip label={`${visibleDiagrams.length}`} size="small" />
          <TextField
            size="small"
            placeholder={t("gallery.search.placeholder")}
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
            sx={{ flexGrow: 1, flexBasis: { xs: "100%", sm: 320 }, minWidth: { sm: 280 } }}
            InputProps={{
              startAdornment: (
                <InputAdornment position="start">
                  <MaterialSymbol icon="search" size={18} />
                </InputAdornment>
              ),
              endAdornment: searchInput ? (
                <InputAdornment position="end">
                  <IconButton size="small" onClick={() => setSearchInput("")}>
                    <MaterialSymbol icon="close" size={16} />
                  </IconButton>
                </InputAdornment>
              ) : undefined,
            }}
          />
          <Select
            size="small"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as SortKey)}
            sx={{ minWidth: 170 }}
          >
            <MenuItem value="updated_at">{t("gallery.sort.updated")}</MenuItem>
            <MenuItem value="created_at">{t("gallery.sort.created")}</MenuItem>
            <MenuItem value="name">{t("gallery.sort.name")}</MenuItem>
          </Select>
          {canCreate && (<Button
            variant="contained"
            startIcon={<MaterialSymbol icon="add" size={18} />}
            onClick={() => setCreateOpen(true)}
            sx={{ textTransform: "none" }}
          >
            {t("gallery.newDiagram")}
          </Button>)}
        </Box>

        {/* Empty state */}
        {visibleDiagrams.length === 0 && (
          <Typography color="text.secondary" sx={{ textAlign: "center", py: 6 }}>
            {emptyLabel()}
          </Typography>
        )}

        {/* Grouped by group */}
        {visibleDiagrams.length > 0 && showGrouped && (
          <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
            {grouped.map((g) => (
              <Box key={g.key}>
                <Box
                  onClick={() => toggleCollapse(g.key)}
                  sx={{
                    display: "flex",
                    alignItems: "center",
                    gap: 1,
                    cursor: "pointer",
                    mb: 1,
                    userSelect: "none",
                  }}
                >
                  <MaterialSymbol
                    icon={collapsed.has(g.key) ? "chevron_right" : "expand_more"}
                    size={20}
                  />
                  {g.color && (
                    <Box
                      sx={{ width: 12, height: 12, borderRadius: "3px", bgcolor: g.color }}
                    />
                  )}
                  <Typography variant="subtitle2" fontWeight={600}>
                    {g.label}
                  </Typography>
                  <Chip size="small" label={g.items.length} />
                </Box>
                <Collapse in={!collapsed.has(g.key)}>{cardGrid(g.items)}</Collapse>
              </Box>
            ))}
          </Box>
        )}

        {/* Flat (single group selected) */}
        {visibleDiagrams.length > 0 && !showGrouped && cardGrid(visibleDiagrams)}
      </Box>

      {renderDialogs()}
    </Box>
  );
}

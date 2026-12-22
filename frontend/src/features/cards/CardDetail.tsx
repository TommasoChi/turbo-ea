import { useOptionalAuthUser } from "@/hooks/AuthContext";
import { useState, useCallback, useEffect, useLayoutEffect, useMemo, useRef } from "react";
import type { KeyboardEvent, SetStateAction } from "react";
import { useParams, useNavigate, useSearchParams } from "react-router";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import Divider from "@mui/material/Divider";
import Snackbar from "@mui/material/Snackbar";
import Fab from "@mui/material/Fab";
import Fade from "@mui/material/Fade";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Alert from "@mui/material/Alert";
import LinearProgress from "@mui/material/LinearProgress";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import useMediaQuery from "@mui/material/useMediaQuery";
import { alpha, useTheme } from "@mui/material/styles";
import type { SxProps, Theme } from "@mui/material/styles";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import CardLogoMenu from "@/components/CardLogoMenu";
import CardLogoAvatar from "@/components/CardLogoAvatar";
import ApprovalStatusBadge from "@/components/ApprovalStatusBadge";
import LifecycleBadge from "@/components/LifecycleBadge";
import AiSuggestPanel, { type AiApplyPayload } from "@/components/AiSuggestPanel";
import { applyAiSuggestion } from "@/features/cards/applyAiSuggestion";
import { hiddenFieldKeys } from "@/features/cards/sectionConfig";
import ArchiveDeleteDialog from "@/features/cards/ArchiveDeleteDialog";
import RestoreDialog from "@/features/cards/RestoreDialog";
import { useMetamodel } from "@/hooks/useMetamodel";
import { usePageSubject } from "@/hooks/usePageTitle";
import { useCardSubtypeLabel } from "@/hooks/useCardSubtypeLabel";
import { useTypeLabel, useSubtypeLabel } from "@/hooks/useResolveLabel";
import { useAiStatus, aiSuggestEnabledFor } from "@/hooks/useAiStatus";
import { useArchiveRetentionDays } from "@/hooks/useArchiveRetentionDays";
import { useReadableColor } from "@/hooks/useReadableColor";
import { useApiQuery } from "@/hooks/useApiQuery";
import { approvalErrorBlock, isAccessDenied } from "@/lib/approvalBlock";
import { useApprovalReasons } from "@/features/cards/approvalReasons";
import { api, ApiError } from "@/api/client";
import { CardIdPill, DataQualityPill } from "@/features/cards/sections";
import type { DataQualityJumpTarget } from "@/features/cards/dataQualityJump";
import { GainFlight } from "@/features/cards/gamification/GainFlight";
import {
  STICKY_SCORE_BAR_HEIGHT,
  StickyScoreBar,
} from "@/features/cards/gamification/StickyScoreBar";
import { useHeaderOffscreen } from "@/features/cards/gamification/useHeaderOffscreen";
import {
  isLiveCardUpdate,
  useSaveOrigin,
  useScoreGain,
} from "@/features/cards/gamification/useScoreGain";
import { DataQualityBreakdownHost } from "@/features/cards/sections/DataQualityBreakdownHost";
import { DATA_QUALITY_PANEL_WIDTH } from "@/features/cards/sections/DataQualityBreakdownPanel";
import { useDataQualityPanelOpen } from "@/lib/dataQualityPanel";
import {
  SECTION_SCROLL_MARGIN_TOP,
  SECTION_SCROLL_MARGIN_VAR,
} from "@/features/cards/dataQualityJump";
import { useGamificationEnabled } from "@/hooks/useGamificationEnabled";
import OriginChip from "@/components/OriginChip";
import CardDetailContent from "@/features/cards/CardDetailContent";
import { CLOSED_CARD_PERMISSIONS, DEFAULT_CARD_PERMISSIONS } from "@/features/cards/defaultPermissions";
import { useUnsavedChangesGuard } from "@/hooks/useUnsavedChangesGuard";
import { useLatestRequest } from "@/hooks/useLatestRequest";
import type {
  ApprovalAction,
  ApprovalBlockers,
  ApprovalReadiness,
  Card,
  CardEffectivePermissions,
  AiSuggestResponse,
  LiveCardUpdates,
} from "@/types";
import { FAVORITE_COLOR, SEVERITY_COLORS, WARNING_STRONG_COLOR } from "@/theme/tokens";

// Stryker disable all: static layout styles, jsdom has no layout
const SX = {
  skippedAlert: { mb: 2 },
} satisfies Record<string, SxProps<Theme>>;
// Stryker restore all

// ── Main Detail Page ────────────────────────────────────────────
export default function CardDetail() {
  const { t } = useTranslation(["cards", "common", "validation"]);
  const { i18n } = useTranslation();
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const theme = useTheme();
  const readable = useReadableColor();
  const isMobile = useMediaQuery(theme.breakpoints.down("sm"));
  const { getType } = useMetamodel();
  const { archiveRetentionDays } = useArchiveRetentionDays();
  const typeLabel = useTypeLabel();
  const stLabel = useSubtypeLabel();
  const resolveSubtypeLabel = useCardSubtypeLabel();
  const user = useOptionalAuthUser();
  const identity = `${user?.id ?? ""}:${user?.role ?? ""}:${user?.impersonated_role ?? ""}`;
  const organizationAdmin = (user?.impersonated_role ?? user?.role) === "admin";
  // Use the route and actor to scope requests, but compare server IDs to each
  // other: a route may spell the same UUID with different case or hyphens.
  const scope = useMemo(() => ({ id, identity }), [id, identity]);
  const [loaded, setLoaded] = useState<{ scope: typeof scope; card: Card }>();
  const card = loaded?.scope === scope ? loaded.card : null;
  const setCard = useCallback((update: SetStateAction<Card | null>) => {
    setLoaded((current) => {
      if (current?.scope !== scope) return current;
      const next = typeof update === "function" ? update(current.card) : update;
      return next?.id === current.card.id ? { scope, card: next } : current;
    });
  }, [scope]);
  // The card content's live-update handle: every write of the card this page
  // makes and stores goes through `ownWrite`, so a live re-read in flight can
  // never land after it with the card as it was before.
  const liveRef = useRef<LiveCardUpdates | null>(null);
  const ownWrite = <T,>(write: () => Promise<T>): Promise<T> =>
    liveRef.current ? liveRef.current.ownWrite(write) : write();
  // Browser tab title; falls back to the route's «Card» label while loading,
  // and follows an inline rename without a reload.
  usePageSubject(card?.name);
  const [initialTab, setInitialTab] = useState<number | string>(0);
  const [initialSubTab, setInitialSubTab] = useState<number | undefined>(undefined);
  const [error, setError] = useState("");
  const [loadedPermissions, setLoadedPermissions] = useState<{
    id: string;
    identity: string;
    effective: CardEffectivePermissions["effective"];
    inheritedRoles?: CardEffectivePermissions["inherited_stakeholder_roles"];
  } | null>(null);
  const matchingPermissions = loadedPermissions && loadedPermissions.id === id && loadedPermissions.identity === identity
    ? loadedPermissions.effective
    : null;
  const perms = card?.type === "Organization" && !organizationAdmin
    ? {
        ...CLOSED_CARD_PERMISSIONS,
        can_view: matchingPermissions?.can_view ?? true,
        can_view_costs: matchingPermissions?.can_view_costs ?? false,
      }
    : matchingPermissions ?? (card?.type === "Organization" ? CLOSED_CARD_PERMISSIONS : DEFAULT_CARD_PERMISSIONS);
  const [archiveDialogOpen, setArchiveDialogOpen] = useState(false);
  // A data-quality jump from the pill (#1334), tied to the card it was asked
  // on so it never replays on the next card this view shows.
  const [focusTarget, setFocusTarget] = useState<{
    cardId: string;
    target: DataQualityJumpTarget;
    nonce: number;
  } | null>(null);
  const jumpNonce = useRef(0);
  // Bumped on every switch to another card: a request that settles after
  // the switch must not write that card's state over the new one. A counter,
  // not an id comparison — the route may spell the UUID differently (upper
  // case, no hyphens) from the canonical id the server returns.
  const cardEpochRef = useRef(0);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [restoreDialogOpen, setRestoreDialogOpen] = useState(false);
  const [actionsMenuAnchor, setActionsMenuAnchor] = useState<HTMLElement | null>(null);
  const [snack, setSnack] = useState("");

  // Custom logo (discussion #1024). The menu itself lives in CardLogoMenu,
  // shared with the Inventory grid's Logo column.
  const [logoMenuAnchor, setLogoMenuAnchor] = useState<HTMLElement | null>(null);
  // A failed logo action is shown above the tabs; the card stays on screen.
  const [logoError, setLogoError] = useState("");

  // Favorite star
  const [isFavorite, setIsFavorite] = useState(false);
  const [favoriteSaving, setFavoriteSaving] = useState(false);

  // Observer self-assignment (one-click "Observe this card")
  const [isObserver, setIsObserver] = useState(false);
  const [observerRoleAvailable, setObserverRoleAvailable] = useState(false);
  const [observeSaving, setObserveSaving] = useState(false);
  const { run: runObserve, cancel: cancelObserve } = useLatestRequest();
  useLayoutEffect(() => {
    setObserveSaving(false);
    setSnack("");
    return cancelObserve;
  }, [id, identity, cancelObserve]);

  // Inline title editing. The alias rides along with the name: it IS a name —
  // the internal one a company calls the thing by — so the two are edited
  // together and saved in one PATCH, which is also one history entry and one
  // approval break rather than two (#1108).
  const [editingName, setEditingName] = useState(false);
  const [nameDraft, setNameDraft] = useState("");
  const [aliasDraft, setAliasDraft] = useState("");
  const [nameSaving, setNameSaving] = useState(false);
  const [nameError, setNameError] = useState<string | null>(null);

  // Warn before leaving the page with unsaved edits (#843). Sections report
  // their dirty state up through CardDetailContent; combine that with the
  // inline title edit for the page-level unsaved-changes flag.
  const [sectionsDirty, setSectionsDirty] = useState(false);
  const titleDirty =
    editingName &&
    (nameDraft !== (card?.name ?? "") || aliasDraft !== (card?.alias ?? ""));
  // Once the card is deleted its unsaved edits have nowhere to go, so the
  // page leaves without asking — declining the prompt used to strand the user
  // on the page of a card that no longer exists.
  const [deleted, setDeleted] = useState(false);
  useUnsavedChangesGuard(
    !deleted && (sectionsDirty || titleDirty),
    t("cards:detail.unsavedLeaveConfirm"),
  );
  // A layout effect, so the navigation lands before the guard's own passive
  // cleanup runs: that cleanup steps back over its history sentinel while the
  // URL is still this card's, which would race the push.
  useLayoutEffect(() => {
    if (deleted) void navigate("/inventory");
  }, [deleted, navigate]);

  // Inline subtype editing
  const [subtypeAnchor, setSubtypeAnchor] = useState<HTMLElement | null>(null);
  const [subtypeSaving, setSubtypeSaving] = useState(false);
  // A failed subtype save is shown above the tabs; the card stays on screen.
  const [subtypeError, setSubtypeError] = useState("");

  // PPM auto-computed fields (for Initiative cards with PPM budget/cost lines)
  const [ppmHasBudget, setPpmHasBudget] = useState(false);
  const [ppmHasCosts, setPpmHasCosts] = useState(false);

  // AI suggestions state
  const { aiStatus } = useAiStatus();
  const [aiResponse, setAiResponse] = useState<AiSuggestResponse | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [aiError, setAiError] = useState("");
  // The description of an applied suggestion was saved but the card type
  // refused the other suggested values: the server's reason, shown once.
  const [aiSkippedReason, setAiSkippedReason] = useState("");
  // Any other failed approve / reject / reset — the badge fires the action and
  // forgets it, so a failure nobody catches here would be shown to no one.
  const [approvalError, setApprovalError] = useState("");
  const [approvalBlock, setApprovalBlock] = useState<ApprovalBlockers | null>(null);
  // What blocks approval before the click (#1494): asked afresh every time
  // the approval menu opens, and tied to the card it was asked on, because
  // this page stays mounted when the route moves to another card. Never on an
  // approved card: it stays approved, and the requirements apply only at the
  // moment of approving, so listing what it lacks would read as a doubt.
  const [readinessAsk, setReadinessAsk] = useState<{ cardId: string; nonce: number } | null>(
    null,
  );
  const readinessArmed =
    !!card &&
    card.approval_status !== "APPROVED" &&
    readinessAsk?.cardId === card.id &&
    card.approval_actions?.includes("approve");
  const readinessQuery = useApiQuery<ApprovalReadiness>(
    readinessArmed ? `/cards/${card.id}/approval-readiness` : null,
    { refetchKey: readinessAsk?.nonce, keepPreviousData: false },
  );
  // Pending checks and transient errors leave the decision to the server.
  // A 403 or 404 withdraws every action because the card is no longer readable.
  const readiness = readinessArmed ? readinessQuery.data : undefined;
  const inaccessible = readinessArmed && isAccessDenied(readinessQuery.error);
  const approvalActions = inaccessible ? undefined : card?.approval_actions;
  const approvalReasons = useApprovalReasons(card?.type);

  // Gamified data quality (admin toggle): the gain (or loss) each save plays,
  // flying between the section it came from and the score, and the sticky
  // score bar shown while the header row is scrolled away.
  const gamification = useGamificationEnabled();
  const [saveOrigin, reportSaveOrigin] = useSaveOrigin();
  // A live re-read (somebody else changed the card) moves the baseline silently.
  const scoreGain = useScoreGain(
    card?.id,
    card?.data_quality,
    gamification,
    saveOrigin,
    isLiveCardUpdate(card),
  );
  const [headerEl, setHeaderEl] = useState<HTMLElement | null>(null);
  const headerOffscreen = useHeaderOffscreen(gamification ? headerEl : null);
  const barOpen = headerOffscreen;
  // The full data-quality breakdown (everyone, not only TurboRPG): a click on
  // the score opens it and it stays open, remembered per browser, until the
  // reader closes it. Docked beside the page from `md` up, a drawer below.
  // Read synchronously, so a remembered panel never flashes up as a drawer
  // on a wide window's first render.
  const [breakdownOpen, setBreakdownOpen] = useDataQualityPanelOpen();
  const panelFits = useMediaQuery(theme.breakpoints.up("md"), { noSsr: true });
  const panelDocked = breakdownOpen && panelFits;
  const openBreakdown = () => setBreakdownOpen(true);
  const closeBreakdown = () => setBreakdownOpen(false);
  // Where the orb lands: the pill, or the sticky bar's figure while it is open.
  const [pillEl, setPillEl] = useState<HTMLElement | null>(null);
  const [stickyFigureEl, setStickyFigureEl] = useState<HTMLElement | null>(null);
  const [impactNonce, setImpactNonce] = useState<number | null>(null);

  const [showScrollTop, setShowScrollTop] = useState(false);
  useEffect(() => {
    const onScroll = () => setShowScrollTop(window.scrollY > 300);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // Fetch effective permissions for this card
  useEffect(() => {
    if (!id) return;
    let current = true;
    setLoadedPermissions(null);
    api
      .get<CardEffectivePermissions>(`/cards/${id}/my-permissions`)
      .then((res) => {
        if (current) setLoadedPermissions({ id, identity, effective: res.effective, inheritedRoles: res.inherited_stakeholder_roles });
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [id, identity]);

  // Fetch PPM cost existence for Initiative cards
  useEffect(() => {
    if (!card || card.type !== "Initiative") {
      setPpmHasBudget(false);
      setPpmHasCosts(false);
      return;
    }
    api
      .get<{ has_budget_lines: boolean; has_cost_lines: boolean }>(
        `/ppm/initiatives/${card.id}/has-costs`,
      )
      .then((res) => {
        setPpmHasBudget(res.has_budget_lines);
        setPpmHasCosts(res.has_cost_lines);
      })
      .catch(() => {}); // PPM not enabled or no permission — keep defaults
  }, [card?.id, card?.type]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!id) return;
    let current = true;
    setApprovalError("");
    setApprovalBlock(null);
    setReadinessAsk(null);
    setSubtypeError("");
    setLogoError("");
    // A suggestion, its failure or its warning belonged to the previous card.
    cardEpochRef.current += 1;
    setAiResponse(null);
    setAiError("");
    setAiLoading(false);
    setAiSkippedReason("");
    // Read tab from URL search params: a tab key (?tab=resources) or, for
    // older links, an index (?tab=1&subtab=1). CardDetailContent resolves it.
    const urlTab = searchParams.get("tab");
    const urlSubTab = searchParams.get("subtab");
    if (urlTab) {
      setInitialTab(urlTab);
      // Clear the query params so they don't persist on navigation
      setSearchParams({}, { replace: true });
    } else {
      setInitialTab(0);
    }
    if (urlSubTab) {
      setInitialSubTab(Number.parseInt(urlSubTab, 10) || 0);
    } else {
      setInitialSubTab(undefined);
    }
    api
      .get<Card>(`/cards/${id}`)
      .then((response) => {
        if (!current) return;
        setLoaded({ scope, card: response });
      })
      .catch((e) => { if (current) setError(e.message); });

    // Check whether the current user has favorited this card.
    api
      .get<{ id: string; card_id: string }[]>("/favorites")
      .then((favs) => setIsFavorite(favs.some((f) => f.card_id === id)))
      .catch(() => setIsFavorite(false));

    return () => { current = false; };
  }, [id, scope]); // eslint-disable-line react-hooks/exhaustive-deps

  const canLoadObserveStatus = Boolean(
    id && card?.id === id &&
    (card.type !== "Organization" || (organizationAdmin && matchingPermissions?.can_self_observe)),
  );
  useEffect(() => {
    setIsObserver(false);
    setObserverRoleAvailable(false);
    if (!canLoadObserveStatus) return;
    let current = true;
    api.get<{ is_observer: boolean; observer_role_available: boolean }>(`/cards/${id}/me/observe`)
      .then((r) => {
        if (current) {
          setIsObserver(r.is_observer);
          setObserverRoleAvailable(r.observer_role_available);
        }
      }).catch(() => {});
    return () => {
      current = false;
    };
  }, [id, identity, canLoadObserveStatus]);

  const toggleFavorite = async () => {
    if (!id || favoriteSaving) return;
    setFavoriteSaving(true);
    try {
      if (isFavorite) {
        await api.delete(`/favorites/${id}`);
        setIsFavorite(false);
      } else {
        await api.post(`/favorites/${id}`, undefined);
        setIsFavorite(true);
      }
    } catch {
      // best effort
    } finally {
      setFavoriteSaving(false);
    }
  };

  const toggleObserve = async () => {
    if (!id || observeSaving) return;
    setObserveSaving(true);
    await runObserve(async ({ signal, isCurrent }) => {
      try {
        if (isObserver) {
          await api.delete(`/cards/${id}/me/observe`);
          if (!isCurrent()) return;
          setIsObserver(false);
          setSnack(t("cards:actions.observeRemoved"));
        } else {
          await api.post(`/cards/${id}/me/observe`, undefined);
          if (!isCurrent()) return;
          setIsObserver(true);
          setSnack(t("cards:actions.observeAdded"));
        }
        const updated = await api.get<Card>(`/cards/${id}`, { signal });
        if (!isCurrent()) return;
        reportSaveOrigin("card-tab-stakeholders");
        setCard(updated);
      } catch (err) {
        if (
          isCurrent() &&
          err instanceof ApiError &&
          err.status === 409 &&
          typeof err.detail === "object" &&
          err.detail !== null &&
          "code" in err.detail &&
          err.detail.code === "required_stakeholder_last_holder"
        ) {
          setSnack(t("cards:stakeholders.requiredLastHolder"));
        }
      } finally {
        if (isCurrent()) setObserveSaving(false);
      }
    });
  };

  const ppmAutoFieldKeys = useMemo(() => {
    const keys: string[] = [];
    if (ppmHasBudget) keys.push("costBudget");
    if (ppmHasCosts) keys.push("costActual");
    return keys;
  }, [ppmHasBudget, ppmHasCosts]);

  if (error) return <Alert severity="error">{error}</Alert>;
  if (!card)
    return (
      <Box sx={{ p: 4 }}>
        <LinearProgress />
      </Box>
    );

  const typeConfig = getType(card.type);
  // The type colour written as text on the page: lifted in the dark theme,
  // where a deep one (Business Capability navy) sinks into the paper.
  const typeAccent = typeConfig?.color ? readable(typeConfig.color) : "text.secondary";

  const subtypeLabel = resolveSubtypeLabel(card.type, card.subtype);
  const hasSubtypes = !!(typeConfig?.subtypes && typeConfig.subtypes.length > 0);
  const isArchived = card.status === "ARCHIVED";
  const canEditSubtype = hasSubtypes && perms.can_edit && !isArchived;
  const canEditLogo = !!typeConfig?.allow_card_logo && perms.can_edit && !isArchived;

  const handleApprovalAction = async (action: ApprovalAction) => {
    if (!approvalActions?.includes(action)) return;
    const epoch = cardEpochRef.current;
    try {
      await ownWrite(() => api.post(`/cards/${card.id}/approval-status?action=${action}`));
      if (epoch !== cardEpochRef.current) return;
      const newStatus = { approve: "APPROVED", reject: "REJECTED", reset: "DRAFT" }[action];
      // Functional: a live re-read may have replaced the card meanwhile.
      setCard((prev) => (prev ? { ...prev, approval_status: newStatus } : prev));
      setApprovalBlock(null);
      setApprovalError("");
      setReadinessAsk(null);
    } catch (err) {
      if (epoch !== cardEpochRef.current) return;
      reportApprovalFailure(err);
    }
  };

  function reportApprovalFailure(err: unknown) {
    const blockers = approvalErrorBlock(err);
    setApprovalBlock(blockers);
    if (blockers) {
      setApprovalError("");
      return;
    }
    if (isAccessDenied(err)) {
      setCard((prev) => prev ? { ...prev, approval_actions: [] } : prev);
      setApprovalError(t(err.status === 403 ? "approval.revoked" : "approval.unavailable"));
      return;
    }
    setApprovalError(err instanceof Error ? err.message : t("common:errors.generic"));
  }

  // ── Inline title editing ─────────────────────────────────────
  const beginEditName = () => {
    setNameDraft(card.name);
    setAliasDraft(card.alias ?? "");
    setNameError(null);
    setEditingName(true);
  };

  const cancelEditName = () => {
    setEditingName(false);
    setNameError(null);
  };

  /** Enter saves, Escape cancels — from either field of the title editor. */
  const titleKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Enter") {
      e.preventDefault();
      void saveName();
    } else if (e.key === "Escape") {
      e.preventDefault();
      cancelEditName();
    }
  };

  const saveName = async () => {
    const trimmed = nameDraft.trim();
    if (!trimmed) {
      setNameError(t("validation:required"));
      return;
    }
    // An emptied box clears the column — the card and the grid are where
    // clearing an alias is unambiguous, which is why the Excel importer
    // deliberately treats an empty cell as "leave it alone" instead.
    const alias = aliasDraft.trim() || null;
    if (trimmed === card.name && alias === (card.alias ?? null)) {
      setEditingName(false);
      return;
    }
    setNameSaving(true);
    setNameError(null);
    try {
      const updated = await ownWrite(() =>
        api.patch<Card>(`/cards/${card.id}`, {
          name: trimmed,
          alias,
        }),
      );
      setCard(updated);
      setEditingName(false);
    } catch (err) {
      setNameError(err instanceof ApiError ? err.message : String(err));
    } finally {
      setNameSaving(false);
    }
  };

  // ── Inline subtype editing ───────────────────────────────────
  const saveSubtype = async (next: string | null) => {
    const current = card.subtype || null;
    if (next === current) {
      setSubtypeAnchor(null);
      return;
    }
    setSubtypeSaving(true);
    setSubtypeError("");
    try {
      const updated = await ownWrite(() =>
        api.patch<Card>(`/cards/${card.id}`, {
          subtype: next,
        }),
      );
      setCard(updated);
    } catch (err) {
      setSubtypeError(err instanceof Error ? err.message : t("common:errors.generic"));
    } finally {
      setSubtypeSaving(false);
      setSubtypeAnchor(null);
    }
  };

  // ── Archive / Restore / Delete ───────────────────────────────
  const handleArchiveConfirmed = async () => {
    // The dialog already issued the API call; just refresh the card.
    setArchiveDialogOpen(false);
    try {
      const refreshed = await ownWrite(() => api.get<Card>(`/cards/${card.id}`));
      setCard(refreshed);
    } catch {
      void navigate("/inventory");
    }
  };

  const handleRestoreConfirmed = (primary: Card) => {
    setRestoreDialogOpen(false);
    // The dialog wrote it: a live re-read in flight read the card before.
    liveRef.current?.supersede();
    setCard(primary);
  };

  const handleDeleteConfirmed = () => {
    setDeleteDialogOpen(false);
    setDeleted(true);
  };

  // ── AI suggestions ──────────────────────────────────────────
  const aiEnabled = aiSuggestEnabledFor(aiStatus, card.type);

  const handleAiSuggest = async () => {
    const epoch = cardEpochRef.current;
    setAiError("");
    setAiResponse(null);
    setAiSkippedReason("");
    setAiLoading(true);
    try {
      const res = await api.post<AiSuggestResponse>("/ai/suggest", {
        type_key: card.type,
        subtype: card.subtype || undefined,
        name: card.name,
        locale: i18n.language,
      });
      if (cardEpochRef.current === epoch) setAiResponse(res);
    } catch (e: unknown) {
      if (cardEpochRef.current === epoch) setAiError(e instanceof Error ? e.message : String(e));
    } finally {
      if (cardEpochRef.current === epoch) setAiLoading(false);
    }
  };

  // A rejection propagates to the panel, which shows it and stays open.
  const handleAiApply = async (payload: AiApplyPayload) => {
    const epoch = cardEpochRef.current;
    const result = await ownWrite(() => applyAiSuggestion(card, payload));
    if (cardEpochRef.current !== epoch) return;
    setCard(result.card);
    setAiResponse(null);
    setAiSkippedReason(result.skippedFields ? result.reason : "");
  };

  // archiveRetentionDays === 0 means "keep indefinitely" — no purge countdown.
  const daysUntilPurge =
    card.archived_at && archiveRetentionDays > 0
      ? Math.max(
          0,
          archiveRetentionDays -
            Math.floor((Date.now() - new Date(card.archived_at).getTime()) / 86400000),
        )
      : null;

  // Opens the tab and scrolls to where a data-quality slot is filled; shared by
  // the breakdown panel and drawer.
  const jumpTo = (target: DataQualityJumpTarget) =>
    setFocusTarget({ cardId: card.id, target, nonce: ++jumpNonce.current });

  // Approve is disabled, with its reasons in the menu, only on a definite
  // "no" from the server for this card.
  const blockedReasons =
    readiness && !readiness.can_approve
      ? approvalReasons(readiness.blockers).map((r) => {
          const jump = r.jump;
          return {
            key: r.key,
            label: r.label,
            // The score shortfall opens the breakdown; a reason with nowhere to
            // go (a mandatory Subtype, set from the header chip) only closes
            // the menu.
            onClick: jump
              ? () => jumpTo(jump)
              : r.key === "data_quality"
                ? openBreakdown
                : undefined,
          };
        })
      : undefined;
  const shownBlock = approvalBlock ? approvalReasons(approvalBlock) : [];

  return (
    // The frame keeps the docked breakdown panel's width free, so the page
    // column centres in what is left.
    <Box
      data-testid="card-detail-page-frame"
      sx={{ pr: panelDocked ? `${DATA_QUALITY_PANEL_WIDTH}px` : 0 }}
    >
      <Box
        data-testid="card-detail-page"
        sx={{
          maxWidth: 960,
          mx: "auto",
          // With the sticky score bar in play, a jumped-to section needs room
          // under it as well as under the app bar.
          ...(gamification && {
            [SECTION_SCROLL_MARGIN_VAR]: `${SECTION_SCROLL_MARGIN_TOP + STICKY_SCORE_BAR_HEIGHT}px`,
          }),
        }}
      >
        {/* ── Header ── */}
        <Box
          ref={setHeaderEl}
          sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: { xs: 1, sm: 2 }, mb: 3 }}
        >
          <IconButton onClick={() => navigate(-1)} sx={{ mr: { xs: -0.5, sm: 0 } }}>
            <MaterialSymbol icon="arrow_back" size={24} />
          </IconButton>
          {typeConfig && (
            <Tooltip title={canEditLogo ? t("cards:logo.edit") : ""}>
              <Box
                onClick={canEditLogo ? (e) => setLogoMenuAnchor(e.currentTarget) : undefined}
                sx={{
                  position: "relative",
                  cursor: canEditLogo ? "pointer" : "default",
                  // The affordance is the hover, so the tile stays quiet until
                  // the pointer is on it.
                  "&:hover .card-logo-edit": { opacity: canEditLogo ? 1 : 0 },
                }}
              >
                <CardLogoAvatar
                  cardId={card.id}
                  logoUpdatedAt={card.logo_updated_at}
                  typeIcon={typeConfig.icon}
                  typeColor={typeConfig.color}
                  size={isMobile ? 32 : 40}
                />
                {canEditLogo && (
                  <Box
                    className="card-logo-edit"
                    sx={{
                      position: "absolute",
                      inset: 0,
                      borderRadius: 2,
                      bgcolor: alpha(theme.palette.common.black, 0.45),
                      color: "common.white",
                      display: "flex",
                      alignItems: "center",
                      justifyContent: "center",
                      opacity: 0,
                      transition: "opacity 120ms",
                    }}
                  >
                    <MaterialSymbol icon="photo_camera" size={isMobile ? 16 : 20} color={theme.palette.common.white} />
                  </Box>
                )}
              </Box>
            </Tooltip>
          )}
          <Box sx={{ flex: 1, minWidth: 0 }}>
            {editingName ? (
              <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
                <Box sx={{ display: "flex", alignItems: "flex-start", gap: 0.5 }}>
                  <TextField
                    autoFocus
                    fullWidth
                    size="small"
                    label={t("common:labels.name")}
                    value={nameDraft}
                    onChange={(e) => setNameDraft(e.target.value)}
                    onKeyDown={titleKeyDown}
                    disabled={nameSaving}
                    error={!!nameError}
                    helperText={nameError ?? undefined}
                    InputProps={{
                      sx: {
                        fontSize: isMobile ? "1.25rem" : "1.5rem",
                        fontWeight: 700,
                      },
                    }}
                  />
                  <IconButton
                    size="small"
                    onClick={saveName}
                    disabled={nameSaving}
                    aria-label={t("common:actions.save")}
                  >
                    <MaterialSymbol icon="check" size={20} />
                  </IconButton>
                  <IconButton
                    size="small"
                    onClick={cancelEditName}
                    disabled={nameSaving}
                    aria-label={t("common:actions.cancel")}
                  >
                    <MaterialSymbol icon="close" size={20} />
                  </IconButton>
                </Box>
                <TextField
                  fullWidth
                  size="small"
                  label={t("common:labels.alias")}
                  placeholder={t("cards:detail.aliasPlaceholder")}
                  value={aliasDraft}
                  onChange={(e) => setAliasDraft(e.target.value)}
                  onKeyDown={titleKeyDown}
                  disabled={nameSaving}
                  // The buttons above act on both fields, so the alias row keeps
                  // their width free rather than growing under them.
                  sx={{ pr: { sm: 9 } }}
                />
              </Box>
            ) : (
              <Box
                sx={{
                  display: "flex",
                  alignItems: "center",
                  gap: 0.5,
                  "&:hover .edit-name-btn": { opacity: 1 },
                }}
              >
                <Typography variant={isMobile ? "h6" : "h5"} fontWeight={700} noWrap>
                  {card.name}
                </Typography>
                {perms.can_edit && !isArchived && (
                  <Tooltip title={t("common:actions.edit")}>
                    <IconButton
                      size="small"
                      className="edit-name-btn"
                      onClick={beginEditName}
                      aria-label={t("common:actions.edit")}
                      sx={{
                        opacity: { xs: 1, sm: 0 },
                        transition: "opacity 0.15s",
                        flexShrink: 0,
                      }}
                    >
                      <MaterialSymbol icon="edit" size={16} />
                    </IconButton>
                  </Tooltip>
                )}
              </Box>
            )}
            {/* The card's other name, under the one it is filed under. Rendered
                only when set, so a card without an alias looks exactly as it
                always did (#1108). */}
            {!editingName && card.alias && (
              <Tooltip title={t("common:labels.alias")}>
                <Typography
                  variant="body2"
                  color="text.secondary"
                  noWrap
                  data-testid="card-alias"
                >
                  {card.alias}
                </Typography>
              </Tooltip>
            )}
            <Box sx={{ display: "flex", alignItems: "center", gap: 0.75, flexWrap: "wrap", rowGap: 0.5 }}>
              <Typography
                variant="body2"
                sx={{ color: typeAccent }}
              >
                {typeLabel(typeConfig) || card.type}
              </Typography>
              {(hasSubtypes || subtypeLabel) && (
                <>
                  <Typography
                    variant="body2"
                    aria-hidden
                    sx={{ color: typeAccent, opacity: 0.7 }}
                  >
                    ·
                  </Typography>
                  {canEditSubtype ? (
                    <>
                      <Tooltip title={t("cards:subtype.editTooltip")}>
                        <Box
                          component="button"
                          type="button"
                          onClick={(e) => setSubtypeAnchor(e.currentTarget as HTMLElement)}
                          disabled={subtypeSaving}
                          sx={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 0.25,
                            background: "transparent",
                            border: "none",
                            cursor: "pointer",
                            p: 0,
                            font: "inherit",
                            color: typeAccent,
                            "&:hover": { opacity: 0.8 },
                          }}
                        >
                          <Typography variant="body2" component="span" color="inherit">
                            {subtypeLabel || t("cards:subtype.empty")}
                          </Typography>
                          <MaterialSymbol icon="arrow_drop_down" size={16} />
                        </Box>
                      </Tooltip>
                      <Menu
                        anchorEl={subtypeAnchor}
                        open={Boolean(subtypeAnchor)}
                        onClose={() => setSubtypeAnchor(null)}
                      >
                        <MenuItem
                          selected={!card.subtype}
                          onClick={() => saveSubtype(null)}
                        >
                          <em>{t("common:labels.none")}</em>
                        </MenuItem>
                        {(typeConfig?.subtypes ?? []).map((st) => (
                          <MenuItem
                            key={st.key}
                            selected={card.subtype === st.key}
                            onClick={() => saveSubtype(st.key)}
                          >
                            {stLabel(st)}
                          </MenuItem>
                        ))}
                      </Menu>
                    </>
                  ) : (
                    subtypeLabel && (
                      <Typography
                        variant="body2"
                        sx={{ color: typeAccent }}
                      >
                        {subtypeLabel}
                      </Typography>
                    )
                  )}
                </>
              )}
              {card.reference && (
                <CardIdPill reference={card.reference} typeColor={typeConfig?.color} />
              )}
              <OriginChip
                origin={card.created_via}
                name={card.created_by_name}
                at={card.created_at}
              />
            </Box>
          </Box>
          {/* Badges + overflow menu — wrap to second row on mobile */}
          <Box sx={{ display: "flex", alignItems: "center", gap: 1, width: { xs: "100%", sm: "auto" }, justifyContent: { xs: "flex-end", sm: "flex-start" } }}>
            <DataQualityPill
              value={card.data_quality}
              revision={saveOrigin?.nonce}
              cardId={card.id}
              cardType={card.type}
              onOpenBreakdown={openBreakdown}
              breakdownOpen={breakdownOpen}
              animate={gamification}
              gain={scoreGain}
              impactNonce={impactNonce}
              onRootRef={setPillEl}
            />
            <LifecycleBadge lifecycle={card.lifecycle} />
            <ApprovalStatusBadge
              status={card.approval_status}
              key={card.id}
              actions={approvalActions}
              onAction={handleApprovalAction}
              onMenuOpen={() =>
                // Stryker disable next-line ArithmeticOperator: the nonce only has to differ from the last one, so counting down re-runs the readiness query identically
                setReadinessAsk((prev) => ({ cardId: card.id, nonce: (prev?.nonce ?? 0) + 1 }))
              }
              approveDisabled={!!blockedReasons}
              blockedReasons={blockedReasons}
              onMoreReasons={() => readiness && setApprovalBlock(readiness.blockers)}
            />
            <Tooltip title={t("detail.actions.moreActions")}>
              <IconButton
                size="small"
                onClick={(e) => setActionsMenuAnchor(e.currentTarget)}
                aria-label={t("detail.actions.moreActions")}
              >
                <MaterialSymbol icon="more_vert" size={20} />
              </IconButton>
            </Tooltip>
            <Menu
              anchorEl={actionsMenuAnchor}
              open={!!actionsMenuAnchor}
              onClose={() => setActionsMenuAnchor(null)}
            >
              <MenuItem
                onClick={() => {
                  setActionsMenuAnchor(null);
                  window.open(`/cards/${card.id}`, "_blank", "noopener,noreferrer");
                }}
              >
                <ListItemIcon>
                  <MaterialSymbol icon="open_in_new" size={20} />
                </ListItemIcon>
                <ListItemText>{t("common:actions.openInNewTab")}</ListItemText>
              </MenuItem>
              <MenuItem
                onClick={async () => {
                  setActionsMenuAnchor(null);
                  const url = `${window.location.origin}/cards/${card.id}`;
                  try {
                    await navigator.clipboard.writeText(url);
                    setSnack(t("common:actions.linkCopied"));
                  } catch {
                    // Clipboard API unavailable (older browsers, insecure
                    // contexts) — fall back to a manual-copy prompt.
                    window.prompt(t("common:actions.copyManually"), url);
                  }
                }}
              >
                <ListItemIcon>
                  <MaterialSymbol icon="link" size={20} />
                </ListItemIcon>
                <ListItemText>{t("common:actions.copyLink")}</ListItemText>
              </MenuItem>
              <Divider />
              <MenuItem
                onClick={() => {
                  setActionsMenuAnchor(null);
                  void toggleFavorite();
                }}
                disabled={favoriteSaving}
              >
                <ListItemIcon>
                  <MaterialSymbol
                    icon="cards_star"
                    size={20}
                    color={isFavorite ? FAVORITE_COLOR : theme.palette.grey[400]}
                  />
                </ListItemIcon>
                <ListItemText>
                  {isFavorite
                    ? t("cards:actions.removeFromFavorites")
                    : t("cards:actions.addToFavorites")}
                </ListItemText>
              </MenuItem>
              {(card.type !== "Organization" || (loadedPermissions && organizationAdmin && loadedPermissions.id === id && loadedPermissions.identity === identity && loadedPermissions.effective.can_self_observe)) && (observerRoleAvailable || isObserver) && (
                <MenuItem
                  onClick={() => {
                    setActionsMenuAnchor(null);
                    void toggleObserve();
                  }}
                  disabled={observeSaving}
                >
                  <ListItemIcon>
                    <MaterialSymbol
                      icon={isObserver ? "visibility" : "visibility_off"}
                      size={20}
                      color={isObserver ? theme.palette.primary.main : theme.palette.grey[400]}
                    />
                  </ListItemIcon>
                  <ListItemText>
                    {isObserver
                      ? t("cards:actions.stopObserving")
                      : t("cards:actions.observe")}
                  </ListItemText>
                </MenuItem>
              )}
              {!isArchived && perms.can_archive && (
                <MenuItem onClick={() => { setActionsMenuAnchor(null); setArchiveDialogOpen(true); }}>
                  <ListItemIcon>
                    <MaterialSymbol icon="archive" size={20} color={WARNING_STRONG_COLOR} />
                  </ListItemIcon>
                  <ListItemText>{t("common:actions.archive")}</ListItemText>
                </MenuItem>
              )}
              {!isArchived && perms.can_delete && (
                <MenuItem onClick={() => { setActionsMenuAnchor(null); setDeleteDialogOpen(true); }}>
                  <ListItemIcon>
                    <MaterialSymbol icon="delete_forever" size={20} color={SEVERITY_COLORS.critical} />
                  </ListItemIcon>
                  <ListItemText>{t("common:actions.delete")}</ListItemText>
                </MenuItem>
              )}
            </Menu>
          </Box>
        </Box>

        {/* ── Archive dialog (with children + related strategies) ── */}
        <ArchiveDeleteDialog
          open={archiveDialogOpen}
          mode="archive"
          scope="single"
          cardId={card.id}
          cardName={card.name}
          onClose={() => setArchiveDialogOpen(false)}
          onConfirmed={handleArchiveConfirmed}
        />

        {/* ── Delete dialog (with children + related strategies) ── */}
        <ArchiveDeleteDialog
          open={deleteDialogOpen}
          mode="delete"
          scope="single"
          cardId={card.id}
          cardName={card.name}
          onClose={() => setDeleteDialogOpen(false)}
          onConfirmed={handleDeleteConfirmed}
        />

        {/* ── Restore dialog with cascade-restore checkboxes ── */}
        <RestoreDialog
          open={restoreDialogOpen}
          cardId={card.id}
          cardName={card.name}
          onClose={() => setRestoreDialogOpen(false)}
          onConfirmed={handleRestoreConfirmed}
        />

        {/* ── Custom logo: hidden file picker, menu and brand-icon dialog ── */}
        <CardLogoMenu
          cardId={card.id}
          hasLogo={!!card.logo_updated_at}
          anchorEl={logoMenuAnchor}
          onClose={() => setLogoMenuAnchor(null)}
          onChanged={(_id, logoUpdatedAt) => {
            setLogoError("");
            liveRef.current?.supersede();
            setCard((prev) => (prev ? { ...prev, logo_updated_at: logoUpdatedAt } : prev));
          }}
          onNotify={setSnack}
          onError={setLogoError}
        />

        <Snackbar
          open={!!snack}
          autoHideDuration={3000}
          onClose={() => setSnack("")}
          message={snack}
          anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
        />

        <CardDetailContent
          key={card.id}
          card={card}
          perms={perms}
          inheritedRoles={loadedPermissions && loadedPermissions.id === id && loadedPermissions.identity === identity ? loadedPermissions.inheritedRoles : undefined}
          showPpmSummary
          pauseLiveUpdates={editingName}
          liveUpdatesRef={liveRef}
          onCardUpdate={setCard}
          onSaveOrigin={reportSaveOrigin}
          onDirtyChange={setSectionsDirty}
          focusTarget={focusTarget?.cardId === card.id ? focusTarget : null}
          initialTab={initialTab}
          initialSubTab={initialSubTab}
          autoFieldKeys={ppmAutoFieldKeys}
          onAiSuggest={
            aiEnabled && perms.can_edit && !isArchived && !aiResponse
              ? handleAiSuggest
              : undefined
          }
          aiBusy={aiLoading}
          beforeTabs={
            <>
              {/* Archived banner */}
              {isArchived && (
                <Alert
                  severity="warning"
                  sx={{ mb: 2 }}
                  action={
                    <Box sx={{ display: "flex", gap: 1 }}>
                      {perms.can_archive && (
                        <Button size="small" color="inherit" onClick={() => setRestoreDialogOpen(true)} startIcon={<MaterialSymbol icon="restore" size={18} />}>
                          {t("common:actions.restore")}
                        </Button>
                      )}
                      {perms.can_delete && (
                        <Button size="small" color="error" onClick={() => setDeleteDialogOpen(true)} startIcon={<MaterialSymbol icon="delete_forever" size={18} />}>
                          {t("common:actions.delete")}
                        </Button>
                      )}
                    </Box>
                  }
                >
                  {t("detail.archivedBanner")}
                  {daysUntilPurge !== null && ` ${t("detail.purgeWarning", { count: daysUntilPurge })}`}
                  {archiveRetentionDays === 0 && ` ${t("detail.archivedIndefinite")}`}
                </Alert>
              )}

              {/* Subtype save failed */}
              {subtypeError && (
                // Stryker disable next-line ObjectLiteral: spacing is presentation
                <Alert severity="error" sx={{ mb: 2 }} onClose={() => setSubtypeError("")}>
                  {subtypeError}
                </Alert>
              )}

              {/* Logo upload / icon / removal failed */}
              {logoError && (
                // Stryker disable next-line ObjectLiteral: spacing is presentation
                <Alert severity="error" sx={{ mb: 2 }} onClose={() => setLogoError("")}>
                  {logoError}
                </Alert>
              )}

              {inaccessible && <Alert severity="error" sx={{ mb: 2 }}>{t("approval.unavailable")}</Alert>}
              {card.type === "Organization" && approvalActions?.length === 1 && approvalActions.includes("approve") && (
                <Alert severity="info" sx={{ mb: 2 }}>
                  {t("approval.organizationResponsible")}
                </Alert>
              )}

              {/* Approval transition failed for any other reason */}
              {approvalError && (
                // Stryker disable next-line ObjectLiteral: spacing is presentation
                <Alert severity="error" sx={{ mb: 2 }} onClose={() => setApprovalError("")}>
                  {approvalError}
                </Alert>
              )}

              {/* Approval blocked: what the server says stands in the way */}
              {shownBlock.length > 0 && (
                <Alert
                  severity="warning"
                  sx={{ mb: 2 }}
                  onClose={() => setApprovalBlock(null)}
                >
                  <Typography variant="subtitle2" sx={{ mb: 0.5, fontWeight: 600 }}>
                    {t("approval.blockedTitle")}
                  </Typography>
                  <Box component="ul" sx={{ m: 0, pl: 2 }}>
                    {shownBlock.map((r) => (
                      <li key={r.key}>{r.label}</li>
                    ))}
                  </Box>
                </Alert>
              )}

              {/* AI suggestion applied without the values the card type refused */}
              {aiSkippedReason && (
                <Alert severity="warning" sx={SX.skippedAlert} onClose={() => setAiSkippedReason("")}>
                  {t("common:ai.fieldsSkipped", { reason: aiSkippedReason })}
                </Alert>
              )}

              {/* AI Suggestion Panel */}
              {(aiLoading || aiError || aiResponse) && (
                <AiSuggestPanel
                  response={aiResponse}
                  loading={aiLoading}
                  error={aiError}
                  onApply={handleAiApply}
                  onDismiss={() => {
                    setAiResponse(null);
                    setAiError("");
                  }}
                  fieldsSchema={typeConfig?.fields_schema}
                  hiddenFields={hiddenFieldKeys(typeConfig?.subtypes, card.subtype, {}, [])}
                />
              )}
            </>
          }
        />
        {gamification && (
          <StickyScoreBar
            open={barOpen}
            rightInset={panelDocked ? DATA_QUALITY_PANEL_WIDTH : 0}
            name={card.name}
            value={card.data_quality}
            gain={scoreGain}
            impactNonce={impactNonce}
            onFigureRef={setStickyFigureEl}
            onOpenBreakdown={openBreakdown}
            breakdownOpen={breakdownOpen}
          />
        )}
        {breakdownOpen && (
          <DataQualityBreakdownHost
            cardId={card.id}
            cardType={card.type}
            value={card.data_quality}
            revision={saveOrigin?.nonce}
            onJump={jumpTo}
            onClose={closeBreakdown}
            docked={panelFits}
          />
        )}
        {gamification && scoreGain?.originAnchor && (
          <GainFlight
            key={scoreGain.nonce}
            gain={scoreGain}
            targetEl={barOpen ? stickyFigureEl : pillEl}
            onImpact={setImpactNonce}
          />
        )}
        <Fade in={showScrollTop}>
          <Fab
            size="small"
            aria-label={t("detail.backToTop")}
            onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
            sx={{
              position: "fixed",
              bottom: 24,
              right: 24 + (panelDocked ? DATA_QUALITY_PANEL_WIDTH : 0),
              zIndex: 200,
            }}
          >
            <MaterialSymbol icon="arrow_upward" size={20} />
          </Fab>
        </Fade>
      </Box>
    </Box>
  );
}

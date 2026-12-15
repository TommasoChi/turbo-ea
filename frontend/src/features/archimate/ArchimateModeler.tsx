/**
 * ArchimateModeler — the React shell around the ArchiMate engine (a diagram-js diagram).
 *
 * Loads `GET /diagrams/{id}` (Exchange XML 3.1 in `data.xml`), autosaves 3 s after the last change and
 * on the Save button, and keeps `card_ids` equal to the cards the diagram links to, as the DrawIO
 * editor does. Mirrors the DrawIO rule: the ONLY place a card is created is the create-card dialog's
 * submit; dropping or deleting a shape never creates or deletes a card.
 *
 * A failed save is never silent: the error stays on screen with a Retry, the diagram stays dirty and
 * the browser warns before the tab closes.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { useTheme } from "@mui/material/styles";
import useMediaQuery from "@mui/material/useMediaQuery";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Chip from "@mui/material/Chip";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import Divider from "@mui/material/Divider";
import Snackbar from "@mui/material/Snackbar";
import Typography from "@mui/material/Typography";
import CardDetailSidePanel from "@/components/CardDetailSidePanel";
import MaterialSymbol from "@/components/MaterialSymbol";
import { DiagramCanvasToolbar, DiagramDisplayMenu, DiagramEditorHeader, DiagramGridTool, DiagramSyncButton, DiagramTool } from "@/components/DiagramEditorToolbar";
import ColorBySelector from "@/features/diagrams/ColorBySelector";
import { buildColorMap, colorKeyForCard, type ViewSource } from "@/features/diagrams/viewSource";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useDiagramDotGrid } from "@/hooks/useDiagramDotGrid";
import { useFieldLabel, useOptionLabel, useTypeLabel, useRelationLabel } from "@/hooks/useResolveLabel";
import { useLatestRequest } from "@/hooks/useLatestRequest";
import { fetchInventoryState } from "@/features/diagrams/staleCheck";
import { getViewpoint } from "@/api/archimateViewpoints";
import { api, ApiError } from "@/api/client";
import { getNativeDiagram } from "@/api/diagrams";
import { useNativeSaveQueue } from "./sync/useNativeSaveQueue";
import { useArchimateSync } from "./sync/useArchimateSync";
import ArchimateSyncPanel from "./sync/ArchimateSyncPanel";
import { syncStatus } from "./sync/status";
import { useOptionalAuthUser } from "@/hooks/AuthContext";
import type { Card, InventoryState, User, NativeFullDiagram, NativeDiagramDetail, FilteredArchimateView as FilteredProjection, NativeVersion } from "@/types";
import FilteredArchimateView from "./FilteredArchimateView";
import { archimateCanvasSx } from "./archimateStyles";
import { downloadText } from "./download";
import { ArchimateEngine, type UserProperty } from "./engine/ArchimateEngine";
import { ARCHIMATE_FORMAT, type ArchimateModel, linkedCardIds, readSyncLink, withSyncLink, getCardId } from "./exchange/exchangeModel";
import {
  ExchangeParseError, MAX_EXCHANGE_BYTES, exchangeWarnings, readExchange, requireView,
} from "./exchange/readExchange";
import { writeExchange } from "./exchange/writeExchange";
import { readViewAppearance } from "./exchange/viewAppearance";
import EnterpriseObjectPopover from "@/features/admin/metamodel/EnterpriseObjectPopover";
import ArchimatePropertiesPanel from "./ArchimatePropertiesPanel";
import CreateCardDialog from "./CreateCardDialog";
import LinkCardDialog from "./LinkCardDialog";
import ShortcutsDialog from "./ShortcutsDialog";
import ConnectorRoutingMenu from "@/components/ConnectorRoutingMenu";
import ValidationDialog, { type ValidationIssue } from "./ValidationDialog";
import { versionError } from "./versionError";
import { describeApiError } from "./saveError";
import { useUnsavedChangesGuard } from "@/hooks/useUnsavedChangesGuard";
import { useArchimateBridge } from "./useArchimateBridge";

import "diagram-js/assets/diagram-js.css";

const AUTOSAVE_MS = 3000;

export interface ArchimateModelerProps {
  diagramId: string;
  onBack?: () => void;
  /** Test seam (also used by the sandbox integration test): called once the engine exists. */
  onEngine?: (engine: ArchimateEngine) => void;
}

type Load =
  | { status: "loading" }
  | { status: "ready"; model: ArchimateModel; version: NativeVersion }
  | { status: "filtered"; view: FilteredProjection; version: NativeVersion }
  | { status: "error"; kind: "load" | "notArchimate" | "import"; reason?: string };

/** Everything a file or a stored diagram can do wrong, as ExchangeParseError (or a plain Error). */
function parse(xml: string): { model: ArchimateModel; warnings: string[] } {
  const model = readExchange(xml);
  requireView(model);
  return { model, warnings: exchangeWarnings(xml) };
}

const isNativeDenial = (error: unknown) => error instanceof ApiError && (error.status === 403 || error.status === 404);

const fileName = (name: string) => name.replace(/[\\/:*?"<>|]+/g, "_").trim() || "diagram";

export default function ArchimateModeler({ diagramId, onBack, onEngine }: ArchimateModelerProps) {
  const { t } = useTranslation(["archimate", "common", "cards", "diagrams"]);
  const theme = useTheme();
  const user = useOptionalAuthUser();
  const identity = JSON.stringify([user?.id, user?.role, user?.impersonated_role, user?.permissions, user?.type_permissions]);
  const [verifiedIdentity, setVerifiedIdentity] = useState(identity);
  const verifiedIdentityRef = useRef(identity);
  const identityRef = useRef(identity);
  identityRef.current = identity;
  const diagramIdRef = useRef(diagramId);
  diagramIdRef.current = diagramId;
  const [access, setAccess] = useState<"checking" | "full" | "filtered" | "error" | "conflict" | "readonly" | "writeDenied">("checking");
  const accessRef = useRef(access);
  const writeCapability = useRef(false);
  const deniedWrite = useRef(false);
  const automaticWritesSuspended = useRef(false);
  const baseDigest = useRef<string | null>(null);
  const savedData = useRef<NativeFullDiagram["data"] | null>(null);
  const observedDigest = useRef<string | null>(null);
  const dirtyRef = useRef(false);
  const syncLocked = useRef(false);
  const syncDiscard = useRef<() => void>(() => undefined);
  const syncPause = useRef<() => void>(() => undefined);
  const networkWrite = useRef<{ diagramId: string; identity: string; promise: Promise<unknown> } | null>(null);
  const stopAfterSave = useRef(false);
  const drainForReview = useRef(false);
  const metadataDraft = useRef<{ name?: string; description?: string }>({});
  const appliedSubmissions = useRef(new Set<string>());
  const { run: runAccess, cancel: cancelAccess } = useLatestRequest();
  const { types, relationTypes } = useMetamodel();
  const relationLabel = useRelationLabel();
  const relationLabels = nativeRelationLabels(relationTypes, relationLabel);
  const typeLabel = useTypeLabel();
  const fieldLabel = useFieldLabel();
  const optionLabel = useOptionLabel();
  const [cardView, setCardView] = useState<ViewSource>({ kind: "card_type" });
  const [cards, setCards] = useState<Card[]>([]);
  const [inventory, setInventory] = useState<InventoryState | null>(null);
  const [inventoryFailed, setInventoryFailed] = useState(false);
  const [showLinkedBadge, setShowLinkedBadge] = useState(true);
  const [showLinkedName, setShowLinkedName] = useState(false);
  const [showGrid, toggleGrid] = useDiagramDotGrid(`archimate.${diagramId}`);
  const [syncing, setSyncing] = useState(false);
  const { run: runInventory, cancel: cancelInventory } = useLatestRequest();
  const {
    bridge, enterpriseObjects, enterpriseObjectsLoaded,
    linkShapeId, createShapeId, objectInfo, objectInfoObject, closeDialogs, rememberCards,
  } = useArchimateBridge();

  const containerRef = useRef<HTMLDivElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const engineRef = useRef<ArchimateEngine | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const unmountedRef = useRef(false);
  const savingRef = useRef(false);
  /** Bumped by every change: a save only clears `dirty` when nothing changed while it ran. */
  const changeSeqRef = useRef(0);
  /** Bumped when the diagram id changes: a save still in flight for the old diagram reports nothing. */
  const epochRef = useRef(0);

  const [load, setLoad] = useState<Load>({ status: "loading" });
  const [statusModel, setStatusModel] = useState<ArchimateModel | null>(null);
  // The open diagram's viewpoint `objects` (Enterprise Object keys), for the palette filter --
  // fetched once per diagram load (not per palette render), gated the same way as
  // enterpriseObjectsLoaded below so the engine is only ever built once it is known.
  const viewpointObjectKeys = useRef<string[] | null>(null);
  const [viewpointName, setViewpointName] = useState<string | null>(null);
  const [viewpointLoaded, setViewpointLoaded] = useState(false);
  const [name, setName] = useState("");
  /** The diagram's own description (the DB column, not the ArchiMate model's documentation): the
   *  panel's "Documentation" field when nothing is selected. */
  const [description, setDescription] = useState("");
  const [warnings, setWarnings] = useState<string[]>([]);
  const [dirty, setDirty] = useState(false);
  dirtyRef.current = dirty;
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [history, setHistory] = useState({ undo: false, redo: false });
  const [snack, setSnack] = useState<{ message: string; severity: "success" | "error" } | null>(null);
  const [importError, setImportError] = useState<string | null>(null);
  const [pendingImport, setPendingImport] = useState<{ model: ArchimateModel; warnings: string[] } | null>(null);
  const [issues, setIssues] = useState<ValidationIssue[] | null>(null);
  const [shortcutsOpen, setShortcutsOpen] = useState(false);
  const [routeMenu, setRouteMenu] = useState<{ id: string; left: number; top: number } | null>(null);
  // The card sheet drawer, opened from the panel's "Linked card" button.
  const [cardSheetId, setCardSheetId] = useState<string | null>(null);
  // The full card record behind the selected element's link, for the panel's readonly summary.
  const [linkedCard, setLinkedCard] = useState<Card | null>(null);
  const [linkedCardLoading, setLinkedCardLoading] = useState(false);
  // The properties panel: open by default on a wide screen; the toolbar button overrides that.
  const wide = useMediaQuery(theme.breakpoints.up("md"));
  const [panelPref, setPanelPref] = useState<boolean | null>(null);
  const panelOpen = panelPref ?? wide;
  /** Bumped by a selection change or an edit: the panel reads the engine again. */
  const [, setPanelTick] = useState(0);
  const refreshPanel = () => setPanelTick((n) => n + 1);
  const refreshPanelRef = useRef(refreshPanel);
  refreshPanelRef.current = refreshPanel;

  const reason = useCallback(
    (e: unknown) => versionError(e, t) ?? describeApiError(e, t("common:errors.generic")),
    [t],
  );
  const parseFailure = useCallback(
    (e: unknown) =>
      e instanceof ExchangeParseError
        ? t(`archimate:errors.exchange.${e.code}`, { ref: e.ref ?? "" })
        : reason(e),
    [t, reason],
  );

  const suspend = () => {
    syncPause.current();
    accessRef.current = "checking";
    setAccess("checking");
    savingRef.current = false;
    setSaving(false);
    epochRef.current += 1;
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = null;
    cancelInventory();
    setSyncing(false);
    closeDialogs();
    setCardSheetId(null);
    setPendingImport(null);
    setIssues(null);
    setShortcutsOpen(false);
    setRouteMenu(null);
    setSnack(null);
  };
  const discardProtected = useCallback(() => {
    baseDigest.current = null;
    savedData.current = null;
    observedDigest.current = null;
    writeCapability.current = false;
    deniedWrite.current = false;
    automaticWritesSuspended.current = false;
    metadataDraft.current = {};
    setName("");
    setDescription("");
    setCards([]);
    setInventory(null);
    setInventoryFailed(false);
    setLinkedCard(null);
    setCardSheetId(null);
    setPendingImport(null);
    setIssues(null);
    setWarnings([]);
    setRouteMenu(null);
    setSaveError(null);
    setStatusModel(null);
    setImportError(null);
    setDirty(false);
    dirtyRef.current = false;
    closeDialogs();
  }, [closeDialogs]);
  const grantFullAccess = () => {
    accessRef.current = "full";
    setAccess("full");
  };
  const permitEditing = () => {
    if (!writeCapability.current || deniedWrite.current) {
      const next = writeCapability.current ? "writeDenied" : "readonly";
      accessRef.current = next;
      setAccess(next);
      return false;
    }
    grantFullAccess();
    return true;
  };
  const retainDirtyModel = (doc: NativeFullDiagram, initial: boolean) => {
    if (initial || !dirtyRef.current) return false;
    if (baseDigest.current !== doc.content_digest) {
      accessRef.current = "conflict";
      setAccess("conflict");
      return true;
    }
    if (permitEditing()) arm();
    return true;
  };
  const retainSavedModel = (doc: NativeFullDiagram, initial: boolean) => {
    if (initial || !engineRef.current || baseDigest.current !== doc.content_digest) return false;
    permitEditing();
    return true;
  };
  const updateViewpoint = (objects: string[] | null, label: string | null, current: () => boolean) => {
    if (!current()) return;
    viewpointObjectKeys.current = objects;
    engineRef.current?.setViewpointObjectKeys(objects);
    setViewpointName(label);
  };
  const loadViewpoint = async (key: string | null | undefined, current: () => boolean) => {
    if (!key) { updateViewpoint(null, null, current); return; }
    try {
      const viewpoint = await getViewpoint(key);
      updateViewpoint(viewpoint.objects, viewpoint.name, current);
    } catch {
      // An unavailable palette catalog does not authorize or deny the diagram itself.
      updateViewpoint(null, null, current);
    }
  };
  const refreshRetainedInputs = async (doc: NativeFullDiagram, current: () => boolean) => {
    if (accessRef.current !== "full" || !engineRef.current) return;
    refreshInventoryRef.current(engineRef.current.toModel());
    await loadViewpoint(doc.viewpoint_key, current);
  };
  const observeFullDocument = (doc: NativeFullDiagram, recoverWrites: boolean) => {
    if (doc.native_access !== "full" || !doc.content_digest) throw new Error("Unverified native access");
    observedDigest.current = doc.content_digest;
    writeCapability.current = doc.native_can_write === true;
    if (recoverWrites && writeCapability.current) deniedWrite.current = false;
  };
  const acceptFullDocument = async (doc: NativeFullDiagram, initial: boolean, current: () => boolean, recoverWrites: boolean) => {
    observeFullDocument(doc, recoverWrites);
    if (retainDirtyModel(doc, initial) || retainSavedModel(doc, initial)) {
      await refreshRetainedInputs(doc, current);
      return;
    }
    if (!writeCapability.current || deniedWrite.current) {
      permitEditing();
      return;
    }
    const parsed = parse(doc.data?.xml ?? "");
    baseDigest.current = doc.content_digest;
    savedData.current = structuredClone(doc.data);
    setName(doc.name);
    setDescription(doc.description ?? "");
    setWarnings(parsed.warnings);
    setLoad({ status: "ready", model: parsed.model, version: doc.archimate_version });
    setViewpointLoaded(false);
    viewpointObjectKeys.current = null;
    setViewpointName(null);
    await loadViewpoint(doc.viewpoint_key, current);
    if (!current()) return;
    setViewpointLoaded(true);
    grantFullAccess();
  };
  const acceptDocument = async (doc: NativeDiagramDetail, initial: boolean, current: () => boolean, requestedIdentity: string, recoverWrites: boolean) => {
    if (doc.kind !== "archimate") {
      discardProtected();
      setLoad({ status: "error", kind: "notArchimate" });
      return;
    }
    if (doc.archimate_version !== "3.2") {
      throw new ApiError("Unsupported native profile", 422, "archimate_version_unavailable");
    }
    setVerifiedIdentity(requestedIdentity);
    verifiedIdentityRef.current = requestedIdentity;
    if (doc.native_access === "filtered") {
      syncDiscard.current();
      discardProtected();
      setLoad({ status: "filtered", view: doc.filtered_view, version: doc.archimate_version });
      accessRef.current = "filtered";
      setAccess("filtered");
      return;
    }
    await acceptFullDocument(doc, initial, current, recoverWrites);
  };
  const rejectAccessRead = (error: unknown, initial: boolean) => {
    const versionMessage = versionError(error, t);
    if (versionMessage) {
      syncDiscard.current();
      discardProtected();
      setLoad({ status: "error", kind: "load", reason: versionMessage });
    } else if (isNativeDenial(error)) {
      syncDiscard.current();
      discardProtected();
      setLoad({ status: "error", kind: "load" });
    } else if (initial) {
      setLoad(error instanceof ExchangeParseError
        ? { status: "error", kind: "import", reason: parseFailure(error) }
        : { status: "error", kind: "load" });
    }
    accessRef.current = "error";
    setAccess("error");
  };
  const readAfterNetworkWrite = (id: string, signal: AbortSignal) => {
    const write = networkWrite.current;
    if (write?.diagramId === id && write.identity === identityRef.current) return write.promise.catch(() => undefined).then(() => getNativeDiagram(id, { signal }));
    return getNativeDiagram(id, { signal });
  };
  const readAccess = (initial = false, id = diagramId, recoverWrites = false) => {
    suspend();
    const requestedIdentity = identityRef.current;
    return runAccess(async ({ signal, isCurrent }) => {
      const current = () => isCurrent() && requestedIdentity === identityRef.current;
      try {
        const doc = await readAfterNetworkWrite(id, signal);
        if (current()) await acceptDocument(doc, initial, current, requestedIdentity, recoverWrites);
      } catch (error) {
        if (current()) rejectAccessRead(error, initial);
      }
    });
  };
  const readAccessRef = useRef(readAccess);
  readAccessRef.current = readAccess;
  const resetLoad = useCallback(() => {
    discardProtected();
    setSaving(false);
    savingRef.current = false;
    setHistory({ undo: false, redo: false });
    setLoad({ status: "loading" });
    setViewpointLoaded(false);
  }, [discardProtected]);
  const reloadAccess = () => {
    resetLoad();
    void readAccessRef.current(true);
  };
  useEffect(() => {
    resetLoad();
    void readAccessRef.current(true, diagramId);
    return cancelAccess;
  }, [diagramId, resetLoad, cancelAccess]);

  const previousIdentity = useRef(identity);
  const previousPrincipal = useRef(user?.id);
  useEffect(() => {
    if (previousIdentity.current === identity) return;
    previousIdentity.current = identity;
    const changedPrincipal = previousPrincipal.current !== user?.id;
    previousPrincipal.current = user?.id;
    if (changedPrincipal) resetLoad();
    void readAccessRef.current(changedPrincipal);
  }, [identity, user?.id, resetLoad]);
  useEffect(() => {
    const onVisible = () => {
      if (document.visibilityState === "visible") void readAccessRef.current();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, []);
  const mayWrite = () => accessRef.current === "full" && writeCapability.current && !deniedWrite.current && verifiedIdentityRef.current === identityRef.current && Boolean(baseDigest.current);
  const operationCurrent = () => {
    const epoch = epochRef.current;
    const requestedIdentity = identityRef.current;
    return () => !unmountedRef.current && epoch === epochRef.current && requestedIdentity === identityRef.current && mayWrite();
  };
  async function runOperation<T>(work: () => Promise<T>, commit: (value: T) => void, failed: (error: unknown) => void) {
    if (!mayWrite()) return;
    const current = operationCurrent();
    try {
      const value = await work();
      if (current()) commit(value);
    } catch (error) {
      if (current()) failed(error);
    }
  }

  // ── Save ────────────────────────────────────────────────────────────────
  const clearTimer = () => {
    if (timerRef.current) clearTimeout(timerRef.current);
    timerRef.current = null;
  };

  const saveRef = useRef<() => Promise<void>>(async () => undefined);
  const arm = () => {
    clearTimer();
    if (!mayWrite() || automaticWritesSuspended.current || syncLocked.current) return;
    timerRef.current = setTimeout(() => void saveRef.current(), AUTOSAVE_MS);
  };

  const acceptSavedDigest = (saved: { content_digest?: string; data?: NativeFullDiagram["data"] }, fallback?: NativeFullDiagram["data"]) => {
    if (!saved.content_digest) return;
    baseDigest.current = saved.content_digest;
    observedDigest.current = saved.content_digest;
    if (saved.data ?? fallback) savedData.current = structuredClone(saved.data ?? fallback!);
  };
  const suspendDeniedWrite = (error: unknown) => {
    if (!isNativeDenial(error)) return false;
    deniedWrite.current = true;
    automaticWritesSuspended.current = true;
    void readAccessRef.current();
    return true;
  };
  const reportSaveFailure = (error: unknown, current: () => boolean) => {
    if (!current() || suspendDeniedWrite(error)) return;
    // Stays dirty, and the error stays on screen until a save succeeds.
    if (current()) setSaveError(t("archimate:errors.saveFailed", { reason: reason(error) }));
  };
  const exportThumbnail = async (engine: ArchimateEngine) => {
    try {
      return await engine.exportSvg();
    } catch {
      // A thumbnail failure must not block saving the document.
      return undefined;
    }
  };

  const saveContextCurrent = (owner: { diagramId: string; identity: string; epoch: number }) => !unmountedRef.current && owner.diagramId === diagramIdRef.current && owner.identity === identityRef.current && owner.epoch === epochRef.current;
  const recoverSaveConflict = (error: unknown, owner: { diagramId: string; identity: string; epoch: number }) => {
    if (!saveContextCurrent(owner)) return;
    if (!(error instanceof ApiError) || error.status !== 409) return;
    automaticWritesSuspended.current = true;
    void readAccessRef.current();
  };
  const queue = useNativeSaveQueue({
    scope: `${identity}:${diagramId}:${epochRef.current}`,
    capture: () => {
      const engine = engineRef.current;
      if (!engine || !mayWrite() || !dirtyRef.current) return null;
      if (stopAfterSave.current && !drainForReview.current) return null;
      const model = engine.toModel();
      const data = { ...savedData.current };
      delete data.thumbnail;
      return { diagramId, identity: identityRef.current, epoch: epochRef.current, seq: changeSeqRef.current,
        digest: baseDigest.current, data: { ...data, format: ARCHIMATE_FORMAT, xml: writeExchange(model) }, cardIds: linkedCardIds(model), metadata: { ...metadataDraft.current } };
    },
    current: snapshot => saveContextCurrent(snapshot) && snapshot.seq === changeSeqRef.current && snapshot.digest === baseDigest.current && mayWrite(),
    thumbnail: async () => engineRef.current ? exportThumbnail(engineRef.current) : undefined,
    write: (snapshot, thumbnail) => {
      snapshot.data = { ...snapshot.data, ...(thumbnail ? { thumbnail } : {}) };
      const request = api.patch<{ content_digest?: string; data?: NativeFullDiagram["data"] }>(`/diagrams/${snapshot.diagramId}`, {
        ...snapshot.metadata, expected_digest: snapshot.digest,
        data: snapshot.data, card_ids: snapshot.cardIds,
      }).catch(error => {
        if (snapshot.diagramId === diagramIdRef.current && snapshot.identity === identityRef.current && isNativeDenial(error)) {
          deniedWrite.current = true;
          automaticWritesSuspended.current = true;
        }
        throw error;
      });
      networkWrite.current = { diagramId: snapshot.diagramId, identity: snapshot.identity, promise: request };
      return request.finally(() => { if (networkWrite.current?.promise === request) networkWrite.current = null; });
    },
    committed: (snapshot, saved) => {
      if (snapshot.epoch !== epochRef.current || snapshot.identity !== identityRef.current) return;
      acceptSavedDigest(saved, snapshot.data);
      stopAfterSave.current = true;
      automaticWritesSuspended.current = false;
      setSaveError(null);
      if (snapshot.seq === changeSeqRef.current) {
        dirtyRef.current = false;
        metadataDraft.current = {};
        setDirty(false);
      }
    },
  });
  const finishSave = (epoch: number, seq: number) => {
    if (epoch !== epochRef.current) return;
    savingRef.current = false; setSaving(false);
    if (seq !== changeSeqRef.current && dirtyRef.current && !automaticWritesSuspended.current) arm();
  };
  const flushSave = async () => {
    clearTimer();
    stopAfterSave.current = false;
    const epoch = epochRef.current;
    const seq = changeSeqRef.current;
    savingRef.current = true;
    setSaving(true);
    try { await queue.flush(); }
    catch (error) {
      reportSaveFailure(error, () => epoch === epochRef.current);
      recoverSaveConflict(error, { diagramId, identity, epoch });
      throw error;
    } finally {
      finishSave(epoch, seq);
    }
  };
  const save = async () => {
    if (!mayWrite() || syncLocked.current) return;
    try { await flushSave(); } catch { return; }
  };
  saveRef.current = save;

  const markChanged = () => {
    if (!mayWrite()) return;
    changeSeqRef.current += 1;
    dirtyRef.current = true;
    setDirty(true);
    const engine = engineRef.current;
    if (engine) {
      setHistory({ undo: engine.canUndo(), redo: engine.canRedo() });
      setStatusModel(engine.toModel());
    }
    // While a save runs the timer is re-armed when it ends.
    if (!savingRef.current) arm();
    refreshPanel();
  };
  const changeDisplay = (change: () => void) => {
    if (syncLocked.current) return;
    change();
    markChanged();
  };
  const markChangedRef = useRef(markChanged);
  markChangedRef.current = markChanged;

  // Leaving with unsaved (or failed-to-save) edits asks first: tab close, in-app navigation and Back.
  useUnsavedChangesGuard(dirty, t("cards:detail.unsavedLeaveConfirm"));

  // ── Engine ──────────────────────────────────────────────────────────────
  const onEngineRef = useRef(onEngine);
  onEngineRef.current = onEngine;
  const model = load.status === "ready" ? load.model : null;

  // Stable identity: a language switch must never rebuild the engine (that would drop the edits).
  const reasonRef = useRef(reason);
  reasonRef.current = reason;
  const refreshInventory = useCallback(
    (m: ArchimateModel, requested = false) => {
      setSyncing(requested);
      setInventoryFailed(false);
      void runInventory(async ({ signal, isCurrent }) => {
        try {
          const inventory = await fetchInventoryState(linkedCardIds(m), signal);
          if (!isCurrent()) return;
          setInventory(inventory);
          const result = [...inventory.cardById.values()];
          rememberCards(result);
          setCards(result);
          const selected = engineRef.current?.selectedItem();
          const selectedId = selected?.kind === "element" ? selected.cardId : null;
          if (selectedId) setLinkedCard(result.find(({ id }) => id === selectedId) ?? null);
          if (requested) {
            setSnack({ message: t("archimate:toolbar.inventoryRefreshed"), severity: "success" });
          }
        } catch (e) {
          if (isCurrent()) {
            setInventory(null);
            setInventoryFailed(true);
            setSnack({ message: reasonRef.current(e), severity: "error" });
          }
        } finally {
          if (isCurrent()) setSyncing(false);
        }
      });
    },
    [rememberCards, runInventory, t],
  );
  const refreshInventoryRef = useRef(refreshInventory);
  refreshInventoryRef.current = refreshInventory;
  const sync = useArchimateSync({
    diagramId, identity,
    actor: syncActor(user),
    authorized: mayWrite(),
    flush: async () => {
      drainForReview.current = true;
      try { await flushSave(); } finally { drainForReview.current = false; }
    },
    snapshot: () => ({ expected_digest: baseDigest.current!, snapshot_xml: savedData.current!.xml, choices: [] }),
    applied: (response, document) => {
      const canonical = parse(String(response.data.xml)).model;
      const receiptKey = JSON.stringify([identity, diagramId, response.submission_uuid]);
      if (!appliedSubmissions.current.has(receiptKey)) {
        engineRef.current?.applySync(canonical);
        appliedSubmissions.current.add(receiptKey);
      }
      acceptSavedDigest(document);
      const unsaved = writeExchange(engineRef.current!.toModel()) !== writeExchange(canonical);
      dirtyRef.current = unsaved;
      setDirty(unsaved);
      metadataDraft.current = {};
      refreshInventoryRef.current(engineRef.current!.toModel(), true);
      refreshPanel();
    },
    revalidate: async () => { await readAccessRef.current(); },
  });
  syncLocked.current = sync.locked;
  const rearmSave = useRef(arm);
  rearmSave.current = arm;
  useEffect(() => {
    if (!sync.locked && dirtyRef.current) rearmSave.current();
  }, [sync.locked]);
  syncDiscard.current = sync.clear;
  syncPause.current = sync.pause;
  const recoveryChecked = useRef<string | null>(null);
  const retrySync = useRef(sync.retry);
  retrySync.current = sync.retry;
  useEffect(() => {
    if (load.status !== "ready" || access !== "full" || !viewpointLoaded) return;
    const key = `${diagramId}:${identity}`;
    if (recoveryChecked.current === key) return;
    recoveryChecked.current = key;
    void retrySync.current();
  }, [diagramId, identity, load.status, access, viewpointLoaded]);
  const activeCardTypes = useMemo(() => [...new Set(cards.map(({ type }) => type).filter(Boolean))], [cards]);
  const cardAppearance = useMemo(() => {
    const palette = buildColorMap(cardView, types, { typeLabel, fieldLabel, optionLabel, t });
    return new Map(cards.map((card) => {
      const key = colorKeyForCard(cardView, card);
      return [card.id, { name: card.name, color: key ? palette.get(key)?.color : undefined }];
    }));
  }, [cardView, cards, types, typeLabel, fieldLabel, optionLabel, t]);

  useEffect(() => {
    const container = containerRef.current;
    // enterpriseObjectsLoaded gates this: unlike `bridge` (a stable object whose members read a
    // ref, so its identity never changes), `enterpriseObjects` is a plain array snapshot injected
    // into diagram-js as a one-time "value" -- it is not a live reference the engine re-reads
    // later. The registry fetch resolves asynchronously after mount, so building the engine before
    // it settles and then rebuilding once it does would discard any edit the user had already made
    // in that window (and the undo stack with it) under the user's feet. Waiting for the gate means
    // the engine is only ever built once per model, already with the final registry snapshot.
    if (!model || !container || !enterpriseObjectsLoaded || !viewpointLoaded) return;
    const engine = new ArchimateEngine({
      container, bridge, enterpriseObjects, viewpointObjectKeys: viewpointObjectKeys.current,
      onChange: () => markChangedRef.current(),
      onSelect: () => refreshPanelRef.current(),
      onConnectionContextMenu: (id, anchor) => setRouteMenu({ id, ...anchor }),
    });
    engine.load(model);
    engineRef.current = engine;
    setStatusModel(engine.toModel());
    setHistory({ undo: false, redo: false });
    refreshInventoryRef.current(model);
    onEngineRef.current?.(engine);
    return () => {
      engine.destroy();
      if (engineRef.current === engine) engineRef.current = null;
    };
    // enterpriseObjects itself is still a dependency (it's read inside), but in practice it is
    // already stable by the time enterpriseObjectsLoaded flips true, so this effect now runs once.
  }, [model, bridge, enterpriseObjects, enterpriseObjectsLoaded, viewpointLoaded]);

  useEffect(() => {
    if (!model || !enterpriseObjectsLoaded || !viewpointLoaded) return;
    engineRef.current?.setCardAppearance(cardAppearance, showLinkedBadge, showLinkedName);
  }, [model, enterpriseObjectsLoaded, viewpointLoaded, cardAppearance, showLinkedBadge, showLinkedName]);

  useEffect(() => {
    unmountedRef.current = false;
    return () => {
      unmountedRef.current = true;
      epochRef.current += 1;
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  // ── The selected element's linked card (the panel's readonly summary) ───
  useEffect(() => {
    const engine = engineRef.current;
    if (!engine || !statusModel) return;
    engine.setSyncStatus(syncStatus(statusModel, inventory, sync.review ?? undefined), status => t(`archimate:sync.status.${status}`));
  }, [statusModel, inventory, sync.review, t]);
  const subjectLabels = useMemo(() => nativeSubjectLabels(statusModel), [statusModel]);
  const selected = model ? (engineRef.current?.selectedItem() ?? null) : null;
  const linkedCardId = selected?.kind === "element" ? selected.cardId : null;
  useEffect(() => {
    if (!linkedCardId) {
      setLinkedCard(null);
      setLinkedCardLoading(false);
      return;
    }
    let cancelled = false;
    setLinkedCard(null);
    setLinkedCardLoading(true);
    api
      .get<Card>(`/cards/${linkedCardId}`)
      .then((card) => {
        if (!cancelled) setLinkedCard(card);
      })
      .catch(() => {
        // The panel still shows the id/name it already has (from rememberCards).
      })
      .finally(() => {
        if (!cancelled) setLinkedCardLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [linkedCardId]);

  // ── Diagram-level fields (name, description, parameters) ────────────────
  const patchDiagram = (body: { name?: string; description?: string }) => {
    if (!mayWrite() || syncLocked.current) return;
    metadataDraft.current = { ...metadataDraft.current, ...body };
    if (body.name !== undefined) setName(body.name);
    if (body.description !== undefined) setDescription(body.description);
    markChanged();
    void save();
  };
  const onDiagramName = (value: string) => { if (value.trim() && value !== name) patchDiagram({ name: value }); };
  const onDiagramDocumentation = (value: string) => { if (value !== description) patchDiagram({ description: value }); };
  const diagramProperties = engineRef.current?.modelProperties() ?? [];
  const onDiagramProperties = (props: UserProperty[]) => engineRef.current?.setModelProperties(props);

  // ── Toolbar actions ─────────────────────────────────────────────────────
  const validate = () => {
    const engine = engineRef.current;
    if (!engine) return;
    return runOperation(
      () => api.post<{ valid: boolean; issues: ValidationIssue[] }>("/archimate/validate", {
        xml: writeExchange(engine.toModel()),
      }),
      (res) => setIssues(res.issues ?? []),
      (error) => setSnack({ message: reason(error), severity: "error" }),
    );
  };

  const exportXml = () => {
    if (!mayWrite()) return;
    const engine = engineRef.current;
    if (engine) downloadText(`${fileName(name)}.xml`, writeExchange(engine.toModel()), "application/xml");
  };

  const exportSvg = () => {
    const engine = engineRef.current;
    if (!engine) return;
    return runOperation(
      () => engine.exportSvg(),
      (svg) => downloadText(`${fileName(name)}.svg`, svg, "image/svg+xml"),
      (error) => setSnack({ message: reason(error), severity: "error" }),
    );
  };

  const onFileChosen = (file: File | undefined) => {
    if (!mayWrite()) return;
    if (!file) return;
    setImportError(null);
    // Refuse before reading: file.text() would load a huge file into memory first.
    if (file.size > MAX_EXCHANGE_BYTES) {
      setImportError(t("archimate:errors.importFailed", { reason: t("archimate:errors.exchange.too_large", { ref: "" }) }));
      return;
    }
    return runOperation(
      () => file.text(),
      (xml) => setPendingImport(parse(xml)),
      (error) => setImportError(t("archimate:errors.importFailed", { reason: parseFailure(error) })),
    );
  };

  const confirmImport = () => {
    if (!mayWrite()) return;
    const engine = engineRef.current;
    const next = pendingImport;
    setPendingImport(null);
    if (!engine || !next) return;
    engine.load(next.model);
    setWarnings(next.warnings);
    refreshInventory(next.model);
    markChanged();
  };

  useEffect(() => {
    if (!model) return;
    engineRef.current?.setFormattingEnabled(access === "full" && verifiedIdentity === identity && !syncing && !sync.locked && writeCapability.current);
  }, [access, verifiedIdentity, identity, syncing, sync.locked, model]);

  // ── Dialog results ──────────────────────────────────────────────────────
  const shapeInfo = (shapeId: string | null) =>
    shapeId ? (engineRef.current?.elementInfo(shapeId) ?? null) : null;
  const linkInfo = shapeInfo(linkShapeId);
  // No card type maps to this element: CardPicker would offer ALL types, so offer nothing.
  const linkTypes = linkInfo ? bridge.cardTypesFor(linkInfo.type) : [];
  const createInfo = shapeInfo(createShapeId);
  const portalCurrent = operationCurrent();

  const pickCard = (card: { id: string; name: string }) => {
    if (!portalCurrent()) return;
    const engine = engineRef.current;
    if (engine && linkShapeId) {
      engine.setCardId(linkShapeId, card.id);
      if (!engine.elementInfo(linkShapeId)?.name) engine.setName(linkShapeId, card.name);
      rememberCards([card]);
    }
    closeDialogs();
  };

  const cardCreated = (card: { id: string; name: string }) => {
    if (!portalCurrent()) return;
    if (createShapeId) engineRef.current?.setCardId(createShapeId, card.id);
    rememberCards([card]);
    closeDialogs();
  };

  // ── Render ──────────────────────────────────────────────────────────────
  const masked = access !== "full" || verifiedIdentity !== identity;
  const formattingDisabled = masked || syncing || sync.locked;
  const renderAccessNotice = () => {
    const message = {
      checking: "archimate:restricted.checking",
      conflict: "archimate:restricted.conflict",
      readonly: "archimate:restricted.readOnly",
      writeDenied: "archimate:restricted.writeDenied",
      full: "archimate:restricted.verifyFailed",
      filtered: "archimate:restricted.verifyFailed",
      error: "archimate:restricted.verifyFailed",
    } as const;
    return <Box sx={{ p: 2 }} role="status">
      <Alert severity={access === "checking" ? "info" : "warning"} action={access !== "checking" && <Button color="inherit" onClick={() => {
        if (access === "conflict") reloadAccess();
        else void readAccessRef.current(false, diagramId, true);
      }}>{t(access === "conflict" ? "archimate:restricted.reload" : "archimate:errors.retry")}</Button>}>
        {t(message[access])}
      </Alert>
    </Box>;
  };
  const accessNotice = renderAccessNotice();
  const renderLoadError = (error: Extract<Load, { status: "error" }>) => {
    return (
      <Box sx={{ p: 2 }}>
        <Alert
          severity="error"
          action={
            error.kind === "load" ? (
              <Button color="inherit" size="small" onClick={() => reloadAccess()}>
                {t("archimate:errors.retry")}
              </Button>
            ) : undefined
          }
        >
          {error.kind === "load"
            ? error.reason ?? t("archimate:errors.loadFailed")
            : error.kind === "notArchimate"
              ? t("archimate:errors.notArchimate")
              : t("archimate:errors.importFailed", { reason: error.reason ?? "" })}
        </Alert>
      </Box>
    );
  };
  const renderLoadState = () => {
    switch (load.status) {
      case "filtered":
        if (access !== "filtered" || verifiedIdentity !== identity) return accessNotice;
        return <Box sx={{ height: "calc(100vh - 112px)" }}>
          <DiagramEditorHeader title={t("archimate:restricted.title")} onBack={onBack}
            titleAccessory={<Chip size="small" color="info" label={t("archimate:version.readOnly", { version: load.version })} />} />
          <FilteredArchimateView view={load.view} />
        </Box>;
      case "loading":
        if (access !== "checking") return accessNotice;
        return <Box sx={{ display: "flex", justifyContent: "center", p: 6 }}><CircularProgress /></Box>;
      case "error":
        return renderLoadError(load);
      default:
        return null;
    }
  };
  const loadState = renderLoadState();
  if (loadState) return loadState;

  const tool = (label: string, icon: string, onClick: () => void, disabled = false) => (
    <DiagramTool label={label} icon={icon} onClick={onClick} disabled={disabled || sync.locked} />
  );
  const divider = <Divider orientation="vertical" flexItem sx={{ mx: 0.5 }} />;

  return (
    <Box sx={{ position: "relative", height: "calc(100vh - 64px - 48px)" }}>
      {masked && <Box sx={{ position: "absolute", inset: 0, zIndex: 1, bgcolor: "background.paper" }}>{accessNotice}</Box>}
    <Box inert={masked} sx={{ visibility: masked ? "hidden" : "visible", display: "flex", flexDirection: "column", height: "100%" }}>
      <DiagramEditorHeader title={name} onBack={onBack}
        titleAccessory={!masked && load.status === "ready" && <Chip size="small" color="info" label={t("archimate:version.readOnly", { version: load.version })} />}>
        <Box component="fieldset" disabled={sync.locked} sx={{ border: 0, m: 0, p: 0, display: "contents" }}>
        <ColorBySelector activeTypeKeys={activeCardTypes} types={types} current={cardView} onChange={next => changeDisplay(() => setCardView(next))} />
        <DiagramDisplayMenu label={t("common:cardDisplay.showOnCard")} icon="label" options={[
          { label: t("archimate:toolbar.linkedBadge"), checked: showLinkedBadge, onSelect: () => changeDisplay(() => setShowLinkedBadge((v) => !v)) },
          { label: t("archimate:toolbar.linkedName"), checked: showLinkedName, onSelect: () => changeDisplay(() => setShowLinkedName((v) => !v)) },
        ]} />
        </Box>
        <DiagramSyncButton disabled={syncing || sync.locked} onClick={() => {
          const current = engineRef.current;
          if (current) { refreshInventory(current.toModel(), true); void sync.open(); }
        }} />
      </DiagramEditorHeader>
      <DiagramCanvasToolbar>
        <NativeSaveTools saving={saving} dirty={dirty} history={history} locked={sync.locked} onSave={() => void save()} onUndo={() => engineRef.current?.undo()} onRedo={() => engineRef.current?.redo()} />
        {tool(t("archimate:toolbar.zoomIn"), "zoom_in", () => engineRef.current?.zoomBy(1))}
        {tool(t("archimate:toolbar.zoomOut"), "zoom_out", () => engineRef.current?.zoomBy(-1))}
        {tool(t("archimate:toolbar.fit"), "fit_screen", () => engineRef.current?.zoomFit())}
        {divider}
        {tool(t("archimate:toolbar.validate"), "rule", () => void validate())}
        {tool(t("archimate:toolbar.exportXml"), "download", exportXml)}
        {tool(t("archimate:toolbar.exportSvg"), "image", () => void exportSvg())}
        {tool(t("archimate:toolbar.importXml"), "upload", () => fileInputRef.current?.click())}
        <Box sx={{ flex: 1 }} />
        <DiagramGridTool enabled={showGrid} onToggle={toggleGrid} />
        {tool(t("archimate:toolbar.shortcuts"), "keyboard", () => setShortcutsOpen(true))}
        {tool(
          t("archimate:toolbar.togglePanel"),
          panelOpen ? "right_panel_close" : "right_panel_open",
          () => setPanelPref(!panelOpen),
        )}
        <input
          ref={fileInputRef}
          type="file"
          accept=".xml,.archimate-exchange"
          hidden
          data-testid="archimate-import-input"
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = "";
            void onFileChosen(file);
          }}
        />
      </DiagramCanvasToolbar>

      <InventoryNotice failed={inventoryFailed} onRetry={() => { const current = engineRef.current; if (current) refreshInventory(current.toModel(), true); }} />
      <SyncError error={sync.error} locked={sync.locked} />
      {saveError && (
        <Alert
          severity="error"
          sx={{ borderRadius: 0 }}
          action={
            <Button color="inherit" size="small" onClick={() => void save()} disabled={saving || sync.locked}>
              {t("archimate:errors.retry")}
            </Button>
          }
        >
          {saveError}
        </Alert>
      )}
      {importError && (
        <Alert severity="error" sx={{ borderRadius: 0 }} onClose={() => setImportError(null)}>
          {importError}
        </Alert>
      )}
      {warnings.includes("organizations") && (
        <Alert severity="info" sx={{ borderRadius: 0 }} onClose={() => setWarnings([])}>
          {t("archimate:import.organizationsIgnored")}
        </Alert>
      )}

      <Box sx={{ flex: 1, minHeight: 0, display: "flex" }}>
        <Box inert={sync.locked} ref={containerRef} sx={{ flex: 1, minWidth: 0, minHeight: 0, ...archimateCanvasSx(theme, showGrid) }} />
        {panelOpen && !sync.locked && (
          <ArchimatePropertiesPanel
            info={selected}
            selectedCount={engineRef.current?.selection().length ?? 0}
            selectedIds={engineRef.current?.selection() ?? []}
            selectedItems={engineRef.current?.selection().flatMap(id => { const info = engineRef.current?.itemInfo(id); return info ? [info] : []; })}
            diagramName={name}
            diagramDescription={description}
            diagramProperties={diagramProperties}
            viewpointName={viewpointName}
            labels={bridge.labels}
            cardName={bridge.cardName}
            linkedCard={linkedCard}
            linkedCardLoading={linkedCardLoading}
            onName={(id, v) => engineRef.current?.setName(id, v)}
            onDocumentation={(id, v) => engineRef.current?.setDocumentation(id, v)}
            onProperties={(id, p) => engineRef.current?.setUserProperties(id, p)}
            onStyle={(ids, c) => engineRef.current?.setStyle(ids, c)}
            onAppearance={(ids, patch) => { if (!masked && !syncing) engineRef.current?.setAppearance(ids, patch); }}
            onResetAppearance={ids => { if (!masked && !syncing) engineRef.current?.resetAppearance(ids); }}
            onConnectionMenu={(id, anchor) => setRouteMenu({ id, ...anchor })}
            formattingDisabled={formattingDisabled}
            canIncludeInSync={canIncludeSelected(statusModel, selected?.id)}
            onIncludeInSync={id => {
              const engine = engineRef.current;
              if (!engine || !mayWrite() || sync.locked) return;
              const next = engine.toModel();
              const ref = next.views[0]?.connections.find(connection => connection.id === id)?.relationshipRef;
              next.relationships = next.relationships.map(relationship => relationship.id === ref ? withSyncLink(relationship, null) : relationship);
              engine.applySync(next);
            }}
            onDiagramName={onDiagramName}
            onDiagramDocumentation={onDiagramDocumentation}
            onDiagramProperties={onDiagramProperties}
            onOpenCardSheet={setCardSheetId}
          />
        )}
      </Box>

      <SyncHostPanel sync={sync} masked={masked} subjectLabels={subjectLabels} relationLabels={relationLabels} />
      {!masked && <>
      <CardDetailSidePanel cardId={cardSheetId} open={!!cardSheetId} onClose={() => setCardSheetId(null)} />

      <Typography variant="caption" color="text.secondary" sx={{ px: 2, py: 0.5 }}>
        {t("archimate:trademark")}
      </Typography>

      {linkShapeId && linkTypes.length > 0 && (
        <LinkCardDialog
          open
          cardTypes={linkTypes}
          onPick={pickCard}
          onClose={closeDialogs}
        />
      )}
      {createShapeId && createInfo && (
        <CreateCardDialog
          key={createShapeId}
          open
          cardTypes={bridge.cardTypesFor(createInfo.type)}
          initialName={createInfo.name}
          onCreated={cardCreated}
          onClose={closeDialogs}
        />
      )}
      {objectInfo && objectInfoObject && (
        <EnterpriseObjectPopover
          object={objectInfoObject}
          anchorEl={objectInfo.anchorEl}
          onClose={closeDialogs}
          canEdit={false}
        />
      )}
      {issues && <ValidationDialog open issues={issues} onClose={() => setIssues(null)} />}
      <ShortcutsDialog open={shortcutsOpen} onClose={() => setShortcutsOpen(false)} />
      <NativeConnectionMenu menu={routeMenu} engine={engineRef.current} disabled={formattingDisabled} onClose={() => setRouteMenu(null)} />

      <Dialog open={!!pendingImport} onClose={() => setPendingImport(null)}>
        <DialogTitle>{t("archimate:import.confirmTitle")}</DialogTitle>
        <DialogContent>
          <DialogContentText>{t("archimate:import.confirmBody")}</DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setPendingImport(null)}>{t("common:actions.cancel")}</Button>
          <Button variant="contained" onClick={confirmImport}>
            {t("archimate:import.confirm")}
          </Button>
        </DialogActions>
      </Dialog>

      <Snackbar
        open={!!snack}
        autoHideDuration={4000}
        onClose={() => setSnack(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        <Alert severity={snack?.severity} variant="filled" onClose={() => setSnack(null)}>
          {snack?.message}
        </Alert>
      </Snackbar>
      </>}
    </Box>
    </Box>
  );
}

function NativeConnectionMenu({ menu, engine, disabled, onClose }: {
  menu: { id: string; left: number; top: number } | null; engine: ArchimateEngine | null; disabled: boolean; onClose: () => void;
}) {
  if (!menu) return null;
  const info = engine?.itemInfo(menu.id);
  return <ConnectorRoutingMenu anchor={menu} routing={engine?.connectionRouting(menu.id)}
    onSelect={routing => { if (!disabled) engine?.setConnectionRouting(menu.id, routing); }} onClose={onClose}
    nameActions={{ orientation: info?.appearance?.orientation ?? "horizontal", disabled: disabled || !info?.name,
      onOrientation: orientation => { if (!disabled) engine?.setAppearance([menu.id], { orientation }); },
      onRecenter: () => { if (!disabled) engine?.setAppearance([menu.id], { dx: null, dy: null }); },
    }} />;
}

function canIncludeSelected(model: ArchimateModel | null, id: string | undefined) {
  if (!model || !id) return false;
  const ref = model.views[0]?.connections.find(connection => connection.id === id)?.relationshipRef;
  const relationship = model.relationships.find(entry => entry.id === ref);
  if (!relationship || readSyncLink(relationship)?.intent !== "diagram-only") return false;
  return [relationship.source, relationship.target].every(endpoint => {
    const element = model.elements.find(entry => entry.id === endpoint);
    return !!element && !!getCardId(element);
  });
}

function SyncError({ error, locked }: { error: unknown; locked: boolean }) {
  const { t } = useTranslation("archimate");
  return error && !locked ? <Alert severity="error">{t("sync.failed")}</Alert> : null;
}
function SyncHostPanel({ sync, masked, subjectLabels, relationLabels }: { sync: ReturnType<typeof useArchimateSync>; masked: boolean; subjectLabels: Record<string, string>; relationLabels: Record<string, string> }) {
  if (masked || !sync.locked) return null;
  return <ArchimateSyncPanel subjectLabels={subjectLabels} relationLabels={relationLabels} review={sync.review} choices={sync.choices} busy={["opening", "previewing", "submitting"].includes(sync.phase)} uncertain={sync.phase === "uncertain"} submitting={sync.phase === "submitting"} canConfirm={sync.canConfirm} error={sync.error} onChoose={choices => void sync.choose(choices)} onConfirm={() => void sync.confirm()} onCancel={sync.cancel} onRetry={() => void sync.retry()} />;
}

function syncActor(user: User | null) {
  const id = user?.id ?? "";
  return { principalId: id, effectiveUserId: id, effectiveRole: user?.impersonated_role ?? user?.role ?? "" };
}
function NativeSaveTools({ saving, dirty, history, locked, onSave, onUndo, onRedo }: {
  saving: boolean; dirty: boolean; history: { undo: boolean; redo: boolean }; locked: boolean;
  onSave: () => void; onUndo: () => void; onRedo: () => void;
}) {
  const { t } = useTranslation("archimate");
  const status = saving ? t("status.saving") : dirty ? t("status.unsaved") : t("status.saved");
  return <>
    <Button variant="contained" size="small" aria-label={t("toolbar.save")} onClick={onSave} disabled={saving || locked} startIcon={<MaterialSymbol icon="save" />}>{t("toolbar.save")}</Button>
    <Typography variant="body2" color="text.secondary" sx={{ px: 1 }} role="status">{status}</Typography>
    <Divider orientation="vertical" flexItem sx={{ mx: 0.5 }} />
    <DiagramTool label={t("toolbar.undo")} icon="undo" onClick={onUndo} disabled={!history.undo || locked} />
    <DiagramTool label={t("toolbar.redo")} icon="redo" onClick={onRedo} disabled={!history.redo || locked} />
    <Divider orientation="vertical" flexItem sx={{ mx: 0.5 }} />
  </>;
}

function nativeSubjectLabels(model: ArchimateModel | null) {
  if (!model) return {};
  const sharedNames = Object.fromEntries(model.elements.map(element => [element.id, element.name]));
  const names = { ...sharedNames };
  const appearance = readViewAppearance(model).views[model.views[0]?.id]?.nodes ?? {};
  for (const node of model.views[0]?.nodes ?? []) {
    const name = appearance[node.id]?.localName ?? sharedNames[node.elementRef];
    if (name) { names[node.elementRef] = name; names[node.id] = name; }
  }
  return names;
}
function InventoryNotice({ failed, onRetry }: { failed: boolean; onRetry: () => void }) {
  const { t } = useTranslation("archimate");
  if (!failed) return null;
  return <Alert severity="warning" action={<Button onClick={onRetry}>{t("sync.retryInventory")}</Button>}>{t("sync.status.unknown")}</Alert>;
}

function nativeRelationLabels(types: ReturnType<typeof useMetamodel>["relationTypes"], label: ReturnType<typeof useRelationLabel>) {
  return Object.fromEntries((types ?? []).map(type => [type.key, label(type)]));
}

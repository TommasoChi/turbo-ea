import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import LinearProgress from "@mui/material/LinearProgress";
import Switch from "@mui/material/Switch";
import Typography from "@mui/material/Typography";
import { type ReactNode, useEffect, useMemo, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { api } from "@/api/client";
import MaterialSymbol from "@/components/MaterialSymbol";
import { ArchimateVersionSelect } from "@/features/archimate/ArchimateVersionSelect";
import { layerOf } from "@/features/archimate/drawio4/catalogue";
import type { ArchimateVersion } from "@/types";
import type { ArchimateLayer } from "@/features/archimate/taxonomy/elements";
import { useTypeLabel } from "@/hooks/useResolveLabel";
import { buildArchimatePalette, buildDefaultPalette, type PaletteChange } from "@/lib/archimate";
import { iconSize } from "@/theme/tokens";
import type { PaletteFailure, PalettePresetDialogProps } from "@/types";

/** `archimate`: "Apply ArchiMate colours"; `default`: "Restore default colours". */
export type PalettePreset = "archimate" | "default";

function Swatch({ color, label }: { color: string; label: string }) {
  return (
    <Box sx={{ display: "flex", alignItems: "center", gap: 0.75 }}>
      <Box
        role="img"
        aria-label={label}
        title={color}
        sx={{
          width: 22,
          height: 22,
          borderRadius: "50%",
          bgcolor: color,
          border: 1,
          borderColor: "divider",
          flexShrink: 0,
        }}
      />
      <Typography component="span" variant="caption">
        {color}
      </Typography>
    </Box>
  );
}

function paletteError(error: unknown, conflict: string, generic: string): string {
  if (error && typeof error === "object" && "status" in error && error.status === 409)
    return conflict;
  return error instanceof Error ? error.message : generic;
}

function PaletteLayer({ layer }: { layer: ArchimateLayer | "common" | undefined }) {
  const { t } = useTranslation("admin");
  const family = layer === "physical" ? "technology" : layer === "other" ? "common" : null;
  const label = t(`metamodel.archimate.layers.${layer}`);
  return (
    <Typography variant="caption" color="text.secondary">
      {family ? `${label} → ${t(`metamodel.archimate.layers.${family}`)}` : label}
    </Typography>
  );
}
function PaletteChanges({
  changes,
  layers,
  showLayers,
}: {
  changes: PaletteChange[];
  layers: PalettePresetDialogProps["layerByTypeKey"];
  showLayers: boolean;
}) {
  const { t } = useTranslation("admin");
  const typeLabel = useTypeLabel();
  if (!changes.length)
    return <Alert severity="info">{t("metamodel.archimate.nothingToChange")}</Alert>;
  return (
    <Box
      component="ul"
      sx={{ listStyle: "none", m: 0, p: 0 }}
      aria-label={t("metamodel.archimate.changesList")}
    >
      {changes.map((c) => {
        const label = typeLabel(c.type);
        return (
          <Box
            component="li"
            key={c.key}
            sx={{ display: "flex", alignItems: "center", gap: 1.5, py: 0.75 }}
          >
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Typography variant="body2">
                {label}
                {c.type.is_hidden && (
                  <Typography component="span" variant="caption" sx={{ ml: 1 }}>
                    {t("metamodel.archimate.hiddenType")}
                  </Typography>
                )}
              </Typography>
              {showLayers && <PaletteLayer layer={layers.get(c.key)} />}
            </Box>
            <Swatch color={c.from} label={t("metamodel.archimate.before", { name: label })} />
            <MaterialSymbol icon="arrow_forward" size={iconSize.xs} />
            <Swatch color={c.to} label={t("metamodel.archimate.after", { name: label })} />
          </Box>
        );
      })}
    </Box>
  );
}
async function applyBatch(
  changes: PaletteChange[],
  write: (change: PaletteChange) => Promise<PaletteFailure | null>,
  active: () => boolean,
  progress: () => void,
) {
  const failed: PaletteFailure[] = [];
  for (const change of changes) {
    if (!active()) return null;
    const failure = await write(change);
    if (!active()) return null;
    if (failure) failed.push(failure);
    progress();
  }
  return failed;
}
function PaletteSkipped({ visible, count }: { visible: boolean; count: number }) {
  const { t } = useTranslation("admin");
  if (!visible || count === 0) return null;
  return (
    <Alert severity="info" sx={{ mb: 2 }}>
      {t("metamodel.archimate.skippedTypes", { count })}
    </Alert>
  );
}
function PaletteProgress({
  running,
  done,
  total,
}: {
  running: boolean;
  done: number;
  total: number;
}) {
  if (!running) return null;
  return (
    <LinearProgress variant="determinate" value={total ? (done / total) * 100 : 0} sx={{ mb: 2 }} />
  );
}
function PalettePreviewStatus({
  running,
  loading,
  error,
  retrying,
  onRetry,
  children,
}: {
  running: boolean;
  loading: boolean;
  error: boolean;
  retrying: boolean;
  onRetry: () => void;
  children: ReactNode;
}) {
  const { t } = useTranslation(["admin", "common"]);
  if (running) return children;
  if (loading) return <LinearProgress />;
  if (error)
    return (
      <Alert
        severity="error"
        action={
          <Button disabled={retrying} onClick={onRetry}>
            {t("common:actions.retry")}
          </Button>
        }
      >
        {t("metamodel.archimate.paletteLoadError")}
      </Alert>
    );
  return children;
}
function PaletteActions({
  busy,
  failed,
  disabled,
  onClose,
  onApply,
  count,
  countKey,
}: {
  busy: boolean;
  failed: boolean;
  disabled: boolean;
  onClose: () => void;
  onApply: () => void;
  count: number;
  countKey: string;
}) {
  const { t } = useTranslation(["admin", "common"]);
  return (
    <DialogActions>
      <Button onClick={onClose} disabled={busy}>
        {failed ? t("common:actions.close") : t("common:actions.cancel")}
      </Button>
      <Button variant="contained" onClick={onApply} disabled={busy || disabled}>
        {t(countKey, { count })}
      </Button>
    </DialogActions>
  );
}
const COPY = {
  archimate: {
    icon: "palette",
    title: "metamodel.archimate.applyColoursTitle",
    help: "metamodel.archimate.applyColoursHelp",
    count: "metamodel.archimate.applyCount",
  },
  default: {
    icon: "restart_alt",
    title: "metamodel.archimate.restoreColoursTitle",
    help: "metamodel.archimate.restoreColoursHelp",
    count: "metamodel.archimate.restoreCount",
  },
} as const;

/**
 * Confirm a colour preset for the card types: lists every type whose colour
 * would change with a before and an after swatch, then writes them one PATCH
 * at a time through the ordinary type endpoint (so each change is audited like
 * a hand edit). A failed type is reported and the rest still run; a second
 * click cannot start a second run.
 */
export default function PalettePresetDialog({
  preset,
  types,
  onClose,
  onApplied,
  layerByTypeKey: nativeLayers,
  skipped: nativeSkipped,
  loading: typesLoading = false,
  error: typesError = false,
  nativeLoading = false,
  nativeError = false,
  onRetry,
}: PalettePresetDialogProps) {
  const { t } = useTranslation(["admin", "common"]);
  const typeLabel = useTypeLabel();
  const [version, setVersion] = useState<ArchimateVersion>("3.2");
  const native = preset === "archimate" && version === "3.2";
  const loading = typesLoading || (native && nativeLoading);
  const error = typesError || (native && nativeError);
  const layerByTypeKey = useMemo(() => {
    if (native || preset !== "archimate") return nativeLayers;
    const layers = new Map<string, ArchimateLayer | "common">();
    for (const type of types) {
      const layer = layerOf(type.archimate_element);
      if (layer) layers.set(type.key, layer);
    }
    return layers;
  }, [native, nativeLayers, preset, types]);
  const skipped = native ? (nativeSkipped ?? 0) : types.length - layerByTypeKey.size;
  const [shade, setShade] = useState(false);
  const [running, setRunning] = useState(false);
  const runningRef = useRef(false);
  const [done, setDone] = useState(0);
  const [batch, setBatch] = useState<{
    changes: PaletteChange[];
    layers: PalettePresetDialogProps["layerByTypeKey"];
    skipped: number;
  } | null>(null);
  const [retrying, setRetrying] = useState(false);
  const [refreshError, setRefreshError] = useState(false);
  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
    };
  }, []);
  const [failures, setFailures] = useState<PaletteFailure[]>([]);

  const changes: PaletteChange[] = useMemo(() => {
    if (preset === "archimate") return buildArchimatePalette(types, { shade, layerByTypeKey });
    if (preset === "default") return buildDefaultPalette(types);
    return [];
  }, [preset, types, shade, layerByTypeKey]);

  const close = () => {
    if (runningRef.current) return;
    setFailures([]);
    setRefreshError(false);
    setBatch(null);
    setRetrying(false);
    setDone(0);
    setShade(false);
    setVersion("3.2");
    onClose();
  };

  const unavailable = [loading, error, refreshError, retrying].some(Boolean);
  const refreshCurrent = async () => {
    try {
      await onApplied();
      if (mounted.current) setRefreshError(false);
      return true;
    } catch {
      if (mounted.current) setRefreshError(true);
      return false;
    }
  };
  const retryRefresh = async () => {
    if (!refreshError) {
      onRetry?.();
      return;
    }
    runningRef.current = true;
    setRetrying(true);
    await refreshCurrent();
    runningRef.current = false;
    if (mounted.current) setRetrying(false);
  };
  const writeChange = async (change: PaletteChange) => {
    try {
      await api.patch(`/metamodel/types/${change.key}`, {
        color: change.to,
        expected_color: change.from,
      });
      return null;
    } catch (error) {
      return {
        key: change.key,
        label: typeLabel(change.type),
        message: paletteError(
          error,
          t("metamodel.archimate.colorConflict"),
          t("common:errors.generic"),
        ),
      };
    }
  };
  const cannotApply = unavailable || changes.length === 0;
  const startRun = () => {
    if (runningRef.current || cannotApply) return false;
    runningRef.current = true;
    setRunning(true);
    setFailures([]);
    setDone(0);
    return true;
  };
  const run = async () => {
    if (!startRun()) return;
    const batch = [...changes];
    setBatch({ changes: batch, layers: layerByTypeKey, skipped });
    const failed = await applyBatch(
      batch,
      writeChange,
      () => mounted.current,
      () => setDone((value) => value + 1),
    );
    if (!failed) return;
    const refreshed = await refreshCurrent();
    if (!mounted.current) return;
    runningRef.current = false;
    setRunning(false);
    setBatch(null);
    setFailures(failed);
    if (failed.length) return;
    if (refreshed) close();
  };

  const displayedChanges = batch?.changes ?? changes;
  const displayedLayers = batch?.layers ?? layerByTypeKey;
  const displayedSkipped = batch?.skipped ?? skipped;
  const busy = running || retrying;
  const isArchimate = preset === "archimate";
  const copy = COPY[preset ?? "default"];
  return (
    <Dialog open={preset !== null} onClose={close} maxWidth="sm" fullWidth>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
        <MaterialSymbol icon={copy.icon} size={iconSize.lg} />
        {t(copy.title)}
      </DialogTitle>
      <DialogContent dividers>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t(copy.help)}
        </Typography>
        {isArchimate && (
          <ArchimateVersionSelect value={version} mode="admin" busy={busy} onChange={setVersion} />
        )}
        <PaletteSkipped visible={isArchimate} count={displayedSkipped} />
        {isArchimate && (
          <FormControlLabel
            sx={{ mb: 1 }}
            control={
              <Switch
                checked={shade}
                disabled={busy}
                onChange={(e) => setShade(e.target.checked)}
              />
            }
            label={t("metamodel.archimate.shadeLayers")}
          />
        )}
        {failures.length > 0 && (
          <Alert severity="error" sx={{ mb: 2 }}>
            {t("metamodel.archimate.someFailed", { count: failures.length })}
            <Box component="ul" sx={{ m: 0, pl: 2 }}>
              {failures.map((f) => (
                <li key={f.key}>
                  {f.label}: {f.message}
                </li>
              ))}
            </Box>
          </Alert>
        )}
        <PaletteProgress running={running} done={done} total={displayedChanges.length} />
        <PalettePreviewStatus
          running={running}
          loading={loading}
          error={error || refreshError}
          retrying={retrying}
          onRetry={retryRefresh}
        >
          <PaletteChanges
            changes={displayedChanges}
            layers={displayedLayers}
            showLayers={isArchimate}
          />
        </PalettePreviewStatus>
      </DialogContent>
      <PaletteActions
        busy={busy}
        failed={failures.length > 0}
        disabled={cannotApply}
        onClose={close}
        onApply={run}
        count={displayedChanges.length}
        countKey={copy.count}
      />
    </Dialog>
  );
}

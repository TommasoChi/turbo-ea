import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import type { TFunction } from "i18next";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Table from "@mui/material/Table";
import TableContainer from "@mui/material/TableContainer";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import Button from "@mui/material/Button";
import ButtonBase from "@mui/material/ButtonBase";
import IconButton from "@mui/material/IconButton";
import Chip from "@mui/material/Chip";
import Tooltip from "@mui/material/Tooltip";
import CircularProgress from "@mui/material/CircularProgress";
import Alert from "@mui/material/Alert";
import { useLatestRequest } from "@/hooks/useLatestRequest";
import { authReadScope } from "@/lib/authReadScope";
import { versionError } from "@/features/archimate/versionError";
import MaterialSymbol from "@/components/MaterialSymbol";
import { apiErrorMessage } from "@/api/client";
import { deleteViewpoint, listViewpoints, updateViewpoint } from "@/api/archimateViewpoints";
import { useOptionalAuthUser } from "@/hooks/AuthContext";
import { usePermissions } from "@/hooks/usePermissions";
import type { ArchimateViewpoint } from "@/types";
import ViewpointEditDialog from "./ViewpointEditDialog";
import { MUTED_ICON_COLORS, RAG_COLORS } from "@/theme/tokens";

/** The 3 diagram-creation tabs (TAB_LAYERS, backend `api/v1/diagrams.py`) a viewpoint's `domains`
 *  can name, in table-column order. */
const DOMAIN_LABEL_KEY: Record<string, string> = {
  business: "metamodel.viewpoints.domainBusiness",
  application: "metamodel.viewpoints.domainApplication",
  technology: "metamodel.viewpoints.domainTechnology",
};

/**
 * Admin list for the ArchiMate Viewpoint catalog (Task 3's `/metamodel/viewpoints*`):
 * icon, name, layer badge, standard/custom + hidden/active status, allowed-object
 * count, and edit/visibility/delete actions. "+ New Viewpoint" and the row edit
 * action both open `ViewpointEditDialog`, which also owns the allowed-objects
 * tag-chip editor.
 *
 * `includeHidden: true` on the fetch, same posture as `CardMappingTabContent`'s
 * Enterprise Object list -- this admin screen is the one place a hidden row
 * stays visible.
 */
type CatalogueProps = { versionControl?: ReactNode; onEditStateChange?: (state: { dirty: boolean; busy: boolean }) => void };

export default function ViewpointCatalogTabContent(props: CatalogueProps) {
  const user = useOptionalAuthUser();
  return <ViewpointCatalogSession key={authReadScope(user)} {...props} />;
}

function ViewpointCatalogSession({ versionControl, onEditStateChange }: CatalogueProps) {
  const { t } = useTranslation(["admin", "archimate", "common"]);
  const user = useOptionalAuthUser();
  const { can } = usePermissions(user);
  const canEdit = can("admin.metamodel");

  const [viewpoints, setViewpoints] = useState<ArchimateViewpoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [editing, setEditing] = useState<ArchimateViewpoint | null>(null);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [mutating, setMutating] = useState(false);
  const [readError, setReadError] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const active = useRef(true);
  useEffect(() => {
    active.current = true;
    return () => { active.current = false; };
  }, []);
  const { run } = useLatestRequest();
  const fetchViewpoints = useCallback(() => {
    if (!active.current) return Promise.resolve();
    return run(async ({ isCurrent }) => {
      if (!isCurrent()) return;
      setLoading(true);
      setReadError(false);
      setError(null);
      await listViewpoints(true).then((rows) => {
        if (!isCurrent()) return;
        setViewpoints(rows);
      }, (failure: unknown) => {
        if (!isCurrent()) return;
        setReadError(true);
        setError(catalogueError(failure, t));
      }).finally(() => { if (isCurrent()) setLoading(false); });
    });
  }, [run, t]);
  useEffect(() => { void fetchViewpoints(); }, [fetchViewpoints]);
  useEffect(() => { onEditStateChange?.({ dirty: false, busy: dialogOpen || mutating }); }, [dialogOpen, mutating, onEditStateChange]);
  useEffect(() => () => onEditStateChange?.({ dirty: false, busy: false }), [onEditStateChange]);

  const openCreate = () => {
    setEditing(null);
    setDialogOpen(true);
  };
  const openEdit = (vp: ArchimateViewpoint) => {
    setEditing(vp);
    setDialogOpen(true);
  };
  const closeDialog = () => setDialogOpen(false);

  const toggleHidden = async (vp: ArchimateViewpoint) => {
    if (!canEdit || mutating) return;
    setMutating(true);
    try {
      const updated = await updateViewpoint(vp.key, { is_hidden: !vp.is_hidden });
      setViewpoints((rows) => rows.map((row) => row.key === vp.key ? { ...row, is_hidden: updated.is_hidden } : row));
      void fetchViewpoints();
    }
    catch (failure) { setError(versionError(failure, t) ?? apiErrorMessage(failure, t("metamodel.viewpoints.saveFailed"))); }
    finally { setMutating(false); }
  };

  const handleDelete = async (vp: ArchimateViewpoint) => {
    if (!window.confirm(t("metamodel.viewpoints.deleteConfirm", { name: vp.name }))) return;
    if (!canEdit || mutating) return;
    setMutating(true);
    setError(null);
    try {
      const result = await deleteViewpoint(vp.key);
      setViewpoints((rows) => applyViewpointDeletion(rows, vp.key, result.status));
      void fetchViewpoints();
    } catch (e) {
      setError(versionError(e, t) ?? apiErrorMessage(e, t("metamodel.viewpoints.deleteFailed")));
    } finally { setMutating(false); }
  };

  const actionsDisabled = !canEdit || mutating;

  return (
    <Box>
      {loading && <Box sx={{ display: "flex", justifyContent: "center", p: 4 }}><CircularProgress size={28} /></Box>}
      {error && (
        <Alert severity="error" sx={{ mb: 2 }} action={readError ? <Button onClick={fetchViewpoints}>{t("common:actions.retry")}</Button> : undefined} onClose={() => setError(null)}>
          {error}
        </Alert>
      )}

      <Box sx={{ display: "flex", justifyContent: "space-between", gap: 2, flexWrap: "wrap", mb: 2 }}>
        {versionControl}
        <Button
          disabled={actionsDisabled}
          variant="contained"
          startIcon={<MaterialSymbol icon="add" size={18} />}
          onClick={openCreate}
        >
          {t("metamodel.viewpoints.newViewpoint")}
        </Button>
      </Box>

      <TableContainer sx={{ containerType: "inline-size" }}>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell padding="checkbox" />
            <TableCell>{t("metamodel.viewpoints.columnName")}</TableCell>
            <TableCell>{t("metamodel.viewpoints.columnLayer")}</TableCell>
            <TableCell>{t("metamodel.viewpoints.columnDomain")}</TableCell>
            <TableCell>{t("metamodel.viewpoints.columnStatus")}</TableCell>
            <TableCell align="right">{t("metamodel.viewpoints.columnObjects")}</TableCell>
            <TableCell padding="checkbox" />
            <TableCell padding="checkbox" />
          </TableRow>
        </TableHead>
        <TableBody>
          {viewpoints.map((vp) => (
            <TableRow key={vp.key} sx={{ opacity: vp.is_hidden ? 0.55 : 1 }}>
              <TableCell padding="checkbox">
                <MaterialSymbol icon={vp.icon} size={20} />
              </TableCell>
              <TableCell>
                <ButtonBase
                  onClick={() => openEdit(vp)}
                  sx={{ justifyContent: "flex-start", p: 0.5, borderRadius: 1, maxWidth: "100%" }}
                >
                  <Typography noWrap>{vp.name}</Typography>
                </ButtonBase>
              </TableCell>
              <TableCell>
                <Chip size="small" label={t(`layers.${vp.layer}`, { ns: "archimate" })} />
              </TableCell>
              <TableCell>
                <Box sx={{ display: "flex", flexWrap: "wrap", gap: 0.5 }}>
                  {vp.domains.map((d) => (
                    <Chip key={d} size="small" variant="outlined" label={t(DOMAIN_LABEL_KEY[d] ?? d)} />
                  ))}
                </Box>
              </TableCell>
              <TableCell>
                <Chip
                  size="small"
                  variant={vp.is_standard ? "filled" : "outlined"}
                  label={vp.is_standard ? t("metamodel.builtIn") : t("metamodel.viewpoints.custom")}
                  sx={{ mr: 0.5 }}
                />
                {vp.is_hidden && <Chip size="small" color="warning" label={t("metamodel.hidden")} />}
              </TableCell>
              <TableCell align="right">
                <Typography variant="caption" color="text.secondary">
                  {t("metamodel.viewpoints.objectCount", { count: vp.objects.length })}
                </Typography>
              </TableCell>
              <TableCell padding="checkbox">
                <Tooltip title={vp.is_hidden ? t("common:actions.restore") : t("metamodel.hidden")}>
                  <span><IconButton
                    size="small"
                    aria-label={vp.is_hidden ? t("common:actions.restore") : t("metamodel.hidden")}
                    disabled={actionsDisabled}
                    onClick={() => toggleHidden(vp)}
                  >
                    <MaterialSymbol
                      icon={vp.is_hidden ? "visibility_off" : "visibility"}
                      size={18}
                      color={vp.is_hidden ? RAG_COLORS.amber : MUTED_ICON_COLORS.soft}
                    />
                  </IconButton></span>
                </Tooltip>
              </TableCell>
              <TableCell padding="checkbox">
                <IconButton
                  size="small"
                  aria-label={t("common:actions.delete")}
                  disabled={actionsDisabled}
                  onClick={() => handleDelete(vp)}
                >
                  <MaterialSymbol icon="delete" size={18} color={MUTED_ICON_COLORS.soft} />
                </IconButton>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
      </TableContainer>

      <ViewpointEditDialog
        open={dialogOpen}
        canEdit={canEdit}
        viewpoint={editing}
        onClose={closeDialog}
        onSaved={fetchViewpoints}
      />
    </Box>
  );
}

function catalogueError(failure: unknown, t: TFunction) {
  return versionError(failure, t) ?? t("admin:metamodel.viewpoints.loadFailed");
}

function applyViewpointDeletion(rows: ArchimateViewpoint[], key: string, status: string) {
  if (status === "deleted") return rows.filter((row) => row.key !== key);
  if (status === "hidden") return rows.map((row) => row.key === key ? { ...row, is_hidden: true } : row);
  return rows;
}

/**
 * ArchimateSandboxPage — admin-only list of the ArchiMate diagrams (create / open / delete).
 * Route: /admin/architectureStudio
 *
 * The Diagrams page lists ArchiMate diagrams too (its filter has a kind for them); this page is
 * the admin view of the same list. Every failure is shown, never swallowed.
 */
import { useCallback, useEffect, useRef, useState } from "react";
import { Link as RouterLink, useNavigate } from "react-router";
import { useTranslation } from "react-i18next";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import List from "@mui/material/List";
import ListItem from "@mui/material/ListItem";
import ListItemText from "@mui/material/ListItemText";
import Snackbar from "@mui/material/Snackbar";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { api } from "@/api/client";
import ArchimateViewpointPicker from "@/features/diagrams/ArchimateViewpointPicker";
import { useOptionalAuthUser } from "@/hooks/AuthContext";
import { useDateFormat } from "@/hooks/useDateFormat";
import { ARCHIMATE_FORMAT } from "./exchange/exchangeModel";
import { ArchimateVersionSelect } from "./ArchimateVersionSelect";
import { versionError } from "./versionError";
import { describeApiError } from "./saveError";

interface DiagramRow {
  id: string;
  name: string;
  updated_at?: string | null;
}

export default function ArchimateSandboxPage() {
  const { t } = useTranslation(["archimate", "common"]);
  const navigate = useNavigate();
  const user = useOptionalAuthUser();
  const identityKey = JSON.stringify([user?.id, user?.permissions]);
  const { formatDate } = useDateFormat();

  const [rows, setRows] = useState<DiagramRow[] | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [reloads, setReloads] = useState(0);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [createBusy, setCreateBusy] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);
  // `toDelete` outlives the dialog's fade-out (the body keeps the diagram's name); `confirming` opens it.
  const [toDelete, setToDelete] = useState<DiagramRow | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [snack, setSnack] = useState("");

  useEffect(() => {
    let current = true;
    api
      .get<DiagramRow[]>("/diagrams?kind=archimate")
      .then((r) => {
        if (!current) return;
        setRows(r);
        setLoadFailed(false);
      })
      .catch(() => {
        if (!current) return;
        // Never show rows from before the failed reload next to its error: they may be stale.
        setRows(null);
        setLoadFailed(true);
      });
    return () => {
      current = false;
    };
  }, [reloads]);

  const createGeneration = useRef({ identityKey });
  const createPending = useRef(false);
  useEffect(() => {
    createGeneration.current = { identityKey };
    createPending.current = false;
    setCreateBusy(false);
    return () => { createGeneration.current = { ...createGeneration.current }; };
  }, [identityKey]);

  const closeCreate = () => {
    createGeneration.current = { ...createGeneration.current };
    createPending.current = false;
    setCreateBusy(false);
    setCreating(false);
    setName("");
    setCreateError(null);
  };

  // Every ArchiMate diagram needs a `viewpoint_key` (create_diagram 422s
  // without one), so creation delegates to the same picker CreateDiagramDialog's
  // archimate branch uses (`tab={null}`, the unscoped case) -- the Name field
  // above stays, but picking a Viewpoint's blank/example card *is* the create
  // action now; there is no separate Create button for the same reason.
  const createFromPicker = useCallback(
    async (
      viewpointKey: string,
      startingXml: string | null,
      _suggestedCardIds: string[],
      _viewpointName: string,
      linkedCardIds: string[],
    ) => {
      const trimmed = name.trim();
      if (!creating || !trimmed || createPending.current) return;
      if (startingXml === null) {
        setCreateError(t("diagrams:archimatePicker.exampleLoadFailed"));
        return;
      }
      createPending.current = true;
      const request = createGeneration.current;
      setCreateBusy(true);
      setCreateError(null);
      return api.post<{ id: string }>("/diagrams", {
        name: trimmed,
        kind: "archimate",
        archimate_version: "3.2",
        viewpoint_key: viewpointKey,
        data: { format: ARCHIMATE_FORMAT, xml: startingXml },
        ...(linkedCardIds.length > 0 ? { card_ids: linkedCardIds } : {}),
      }).then((made) => {
        if (request !== createGeneration.current) return;
        void navigate(`/admin/architectureStudio/${made.id}`);
      }).catch((e: unknown) => {
        if (request !== createGeneration.current) return;
        setCreateError(
          versionError(e, t) ??
          t("archimate:sandbox.createFailed", { reason: describeApiError(e, t("common:errors.generic")) }),
        );
      }).finally(() => {
        if (request === createGeneration.current) {
          createPending.current = false;
          setCreateBusy(false);
        }
      });
    },
    [name, creating, navigate, t],
  );

  const askToDelete = (row: DiagramRow) => {
    setToDelete(row);
    setDeleteError(null);
    setConfirming(true);
  };

  const cancelDelete = () => {
    setConfirming(false);
    setDeleteError(null);
  };

  const remove = async () => {
    if (!toDelete) return;
    setBusy(true);
    setDeleteError(null);
    try {
      await api.delete(`/diagrams/${toDelete.id}`);
      setConfirming(false);
      setSnack(t("archimate:sandbox.deleted"));
      setReloads((n) => n + 1);
    } catch (e) {
      setDeleteError(describeApiError(e, t("common:errors.generic")));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Box sx={{ maxWidth: 900, mx: "auto", p: 2 }}>
      <Typography variant="h5" fontWeight={600} gutterBottom>
        {t("archimate:sandbox.title")}
      </Typography>
      <Typography color="text.secondary" sx={{ mb: 2 }}>
        {t("archimate:sandbox.intro")}
      </Typography>
      <Button variant="contained" onClick={() => setCreating(true)} sx={{ mb: 2 }}>
        {t("archimate:sandbox.newDiagram")}
      </Button>

      {loadFailed && (
        <Alert severity="error" sx={{ mb: 2 }}>
          {t("archimate:sandbox.loadFailed")}
        </Alert>
      )}
      {!rows && !loadFailed && (
        <Box sx={{ display: "flex", justifyContent: "center", py: 4 }}>
          <CircularProgress />
        </Box>
      )}
      {rows && rows.length === 0 && (
        <Typography color="text.secondary">{t("archimate:sandbox.empty")}</Typography>
      )}
      {rows && rows.length > 0 && (
        <List disablePadding>
          {rows.map((d) => (
            <ListItem
              key={d.id}
              divider
              secondaryAction={
                <Box sx={{ display: "flex", gap: 1 }}>
                  <Button
                    size="small"
                    component={RouterLink}
                    to={`/admin/architectureStudio/${d.id}`}
                    aria-label={`${t("archimate:sandbox.open")} ${d.name}`}
                  >
                    {t("archimate:sandbox.open")}
                  </Button>
                  <Button
                    size="small"
                    color="error"
                    onClick={() => askToDelete(d)}
                    aria-label={`${t("archimate:sandbox.delete")} ${d.name}`}
                  >
                    {t("archimate:sandbox.delete")}
                  </Button>
                </Box>
              }
            >
              <ListItemText
                primary={d.name}
                secondary={
                  d.updated_at ? t("archimate:sandbox.updated", { date: formatDate(d.updated_at) }) : undefined
                }
              />
            </ListItem>
          ))}
        </List>
      )}

      <Typography variant="caption" color="text.secondary" component="p" sx={{ mt: 4 }}>
        {t("archimate:trademark")}
      </Typography>

      <Dialog open={creating} onClose={closeCreate} fullWidth maxWidth="md">
        <DialogTitle>{t("archimate:sandbox.newDiagram")}</DialogTitle>
        <DialogContent>
          {createError && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {createError}
            </Alert>
          )}
          <TextField
            autoFocus
            fullWidth
            margin="dense"
            label={t("archimate:sandbox.name")}
            value={name}
            onChange={(e) => setName(e.target.value)}
            sx={{ mb: 2 }}
          />
          {!name.trim() && (
            <Alert severity="info" sx={{ mb: 2 }}>
              {t("diagrams:archimatePicker.nameRequired")}
            </Alert>
          )}
          <ArchimateVersionSelect value="3.2" mode="create" busy={createBusy} onChange={() => {}} />
          {creating && <ArchimateViewpointPicker key={identityKey} tab={null} onSelect={createFromPicker} disabled={createBusy} />}
        </DialogContent>
        <DialogActions>
          <Button onClick={closeCreate}>
            {t("common:actions.cancel")}
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={confirming} onClose={busy ? undefined : cancelDelete}>
        <DialogTitle>{t("archimate:sandbox.deleteTitle")}</DialogTitle>
        <DialogContent>
          {deleteError && (
            <Alert severity="error" sx={{ mb: 2 }}>
              {deleteError}
            </Alert>
          )}
          <DialogContentText>
            {t("archimate:sandbox.deleteBody", { name: toDelete?.name ?? "" })}
          </DialogContentText>
        </DialogContent>
        <DialogActions>
          <Button onClick={cancelDelete} disabled={busy}>
            {t("common:actions.cancel")}
          </Button>
          <Button color="error" variant="contained" onClick={() => void remove()} disabled={busy}>
            {t("archimate:sandbox.delete")}
          </Button>
        </DialogActions>
      </Dialog>

      <Snackbar open={!!snack} autoHideDuration={4000} onClose={() => setSnack("")} message={snack} />
    </Box>
  );
}

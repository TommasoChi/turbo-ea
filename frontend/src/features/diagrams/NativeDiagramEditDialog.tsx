import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  TextField,
  Typography,
} from "@mui/material";
import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { ApiError, api } from "@/api/client";
import { getNativeDiagram } from "@/api/diagrams";
import LinkifiedText from "@/components/LinkifiedText";
import { useAbortableEffect, useLatestRequest } from "@/hooks/useLatestRequest";
import type { NativeFullDiagram, NativeDiagramDetail } from "@/types";

export default function NativeDiagramEditDialog({
  diagramId,
  onClose,
  onSaved,
  onInvalidate,
}: {
  diagramId: string;
  onClose: () => void;
  onSaved: () => void;
  onInvalidate: () => void;
}) {
  const { t } = useTranslation(["archimate", "diagrams", "common"]);
  const [document, setDocument] = useState<NativeFullDiagram | null>(null);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [conflict, setConflict] = useState(false);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const mounted = useRef(true);
  const saving = useRef(false);
  const { run } = useLatestRequest();
  const callbacks = useRef({ onClose, onSaved, onInvalidate });
  callbacks.current = { onClose, onSaved, onInvalidate };
  const deny = () => {
    callbacks.current.onClose();
    callbacks.current.onInvalidate();
  };
  const acceptRead = (current: NativeDiagramDetail, initial: boolean) => {
    if (current.native_access !== "full" || !current.native_can_write) { deny(); return; }
    setDocument(current);
    setConflict(false);
    if (initial) { setName(current.name); setDescription(current.description ?? ""); }
  };
  const reportFailure = (failure: unknown) => {
    if (failure instanceof ApiError && [403, 404].includes(failure.status)) { deny(); return; }
    if (failure instanceof ApiError && failure.status === 409) setConflict(true);
    setError(true);
  };
  const read = (initial = false) => run(async ({ signal, isCurrent }) => {
    setBusy(true); setError(false);
    try {
      const current = await getNativeDiagram(diagramId, { signal });
      commitIf(isCurrent, () => acceptRead(current, initial));
    } catch (failure) { commitIf(isCurrent, () => reportFailure(failure)); }
    finally { commitIf(isCurrent, () => setBusy(false)); }
  });
  useAbortableEffect(async () => {
    mounted.current = true;
    await read(true);
  }, [diagramId]);
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  const save = async () => {
    if (!maySave(document, name, conflict, saving.current)) return;
    saving.current = true;
    setBusy(true);
    setError(false);
    try {
      await api.patch(`/diagrams/${diagramId}`, {
        name: name.trim(),
        description: description.trim() || null,
        expected_digest: document!.content_digest,
      });
      commitIf(() => mounted.current, () => callbacks.current.onSaved());
    } catch (failure) {
      commitIf(() => mounted.current, () => reportFailure(failure));
    } finally {
      saving.current = false;
      commitIf(() => mounted.current, () => setBusy(false));
    }
  };
  return (
    <Dialog
      open
      onClose={() => {
        if (!busy) onClose();
      }}
      maxWidth="xs"
      fullWidth
    >
      <DialogTitle>{t("diagrams:gallery.editDiagram")}</DialogTitle>
      <DialogContent>
        {error && (
          <Alert severity="error">
            {t(conflict ? "archimate:restricted.conflict" : "archimate:sync.failed")}
          </Alert>
        )}
        {conflict && (
          <Button onClick={() => void read()} disabled={busy}>
            {t("archimate:sync.reviewRevision")}
          </Button>
        )}
        {document && (
          <>
            <Typography variant="body2" sx={{ mt: 1 }}>
              <LinkifiedText text={document.name} />
            </Typography>
            <Typography variant="body2"><LinkifiedText text={document.description ?? ""} /></Typography>
            <TextField
              fullWidth
              label={t("common:labels.name")}
              value={name}
              onChange={(event) => setName(event.target.value)}
              disabled={busy}
              sx={{ mt: 1, mb: 2 }}
            />
            <TextField
              fullWidth
              multiline
              rows={3}
              label={t("common:labels.description")}
              value={description}
              onChange={(event) => setDescription(event.target.value)}
              disabled={busy}
            />
          </>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose} disabled={busy}>
          {t("common:actions.cancel")}
        </Button>
        <Button
          variant="contained"
          onClick={() => void save()}
          disabled={!document || !name.trim() || busy || conflict}
        >
          {t("common:actions.save")}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

function maySave(document: NativeFullDiagram | null, name: string, conflict: boolean, saving: boolean) {
  return !!document && !!name.trim() && !conflict && !saving;
}

function commitIf(current: () => boolean, work: () => void) {
  if (current()) work();
}

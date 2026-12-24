/** What webhooks need on the Settings tab: the hosts that may be called and the write-only signing secrets. */
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Snackbar from "@mui/material/Snackbar";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { AutomationWebhookSecrets } from "@/types";
import { deleteWebhookSecret, problemsOf, putWebhookSecret, webhookSecretsPath } from "./api";
import { problemText } from "./problemWords";

/** What the server accepts as a secret. */
const NAME = /^[a-z0-9][a-z0-9_-]{0,49}$/;
const VALUE = { min: 16, max: 500 };

/** The allowed hosts, one per line; the page saves them with its own Save. */
export function WebhookHosts({ value, onChange, refused }: { value: string; onChange: (text: string) => void; refused: string[] }) {
  const { t } = useTranslation("automations");
  return (
    <TextField
      multiline
      minRows={3}
      fullWidth
      label={t("settings.hosts.label")}
      value={value}
      error={refused.length > 0}
      helperText={refused.length > 0 ? refused.join(" ") : t("settings.hosts.help")}
      onChange={(e) => onChange(e.target.value)}
    />
  );
}

type Notice = { severity: "success" | "error"; text: string };

function DeleteDialog({ name, busy, onCancel, onDelete }: { name: string; busy: boolean; onCancel: () => void; onDelete: () => void }) {
  const { t } = useTranslation(["automations", "common"]);
  return (
    <Dialog open onClose={onCancel} maxWidth="xs" fullWidth aria-labelledby="delete-secret-title">
      <DialogTitle id="delete-secret-title">{t("settings.secrets.deleteTitle", { name })}</DialogTitle>
      <DialogContent>
        <Typography variant="body2">{t("settings.secrets.deleteWarning")}</Typography>
      </DialogContent>
      <DialogActions>
        <Button onClick={onCancel}>{t("common:actions.cancel")}</Button>
        <Button color="error" variant="contained" disabled={busy} onClick={onDelete}>
          {t("common:actions.delete")}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

/** The named signing secrets. A value goes to the server and is never read back, shown or kept. */
export function WebhookSecrets() {
  const { t } = useTranslation(["automations", "common"]);
  const { data, error, refetch } = useApiQuery<AutomationWebhookSecrets>(webhookSecretsPath);
  const [name, setName] = useState("");
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const names = data?.names ?? [];
  const length = [...value].length;
  const valid = NAME.test(name) && length >= VALUE.min && length <= VALUE.max;

  const save = async (e: FormEvent) => {
    e.preventDefault();
    if (!valid || busy) return;
    setBusy(true);
    try {
      await putWebhookSecret(name, value);
      setName("");
      refetch();
      setNotice({ severity: "success", text: t("settings.secrets.saved") });
    } catch (err) {
      // Never the server's own message: it could repeat what was sent.
      const words = problemsOf(err).map((p) => problemText(t, p));
      setNotice({ severity: "error", text: words.join(" ") || t("settings.secrets.saveFailed") });
    } finally {
      setValue("");
      setBusy(false);
    }
  };

  const remove = async (target: string) => {
    setBusy(true);
    try {
      await deleteWebhookSecret(target);
      refetch();
    } catch {
      setNotice({ severity: "error", text: t("settings.secrets.deleteFailed") });
    } finally {
      setDeleting(null);
      setBusy(false);
    }
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
      <Box>
        <Typography variant="h6" component="h2">
          {t("settings.secrets.title")}
        </Typography>
        <Typography variant="body2" color="text.secondary">
          {t("settings.secrets.help")}
        </Typography>
      </Box>
      {error && <Alert severity="error">{t("settings.secrets.loadFailed")}</Alert>}
      {names.length > 0 && (
        <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none" }}>
          {names.map((n) => (
            <Box component="li" key={n} sx={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: 1 }}>
              <Typography variant="body2" sx={{ overflowWrap: "anywhere" }}>
                {n}
              </Typography>
              <Button size="small" color="error" aria-label={t("settings.secrets.deleteName", { name: n })} onClick={() => setDeleting(n)}>
                {t("common:actions.delete")}
              </Button>
            </Box>
          ))}
        </Box>
      )}
      <Box component="form" onSubmit={save} sx={{ display: "flex", flexDirection: "column", gap: 2, alignItems: "flex-start" }}>
        <TextField
          fullWidth
          size="small"
          label={t("settings.secrets.name")}
          value={name}
          autoComplete="off"
          helperText={names.includes(name) ? t("settings.secrets.replaces") : t("settings.secrets.nameHelp")}
          slotProps={{ htmlInput: { maxLength: 50 } }}
          onChange={(e) => setName(e.target.value)}
        />
        <TextField
          fullWidth
          size="small"
          type="password"
          autoComplete="new-password"
          label={t("settings.secrets.value")}
          value={value}
          helperText={t("settings.secrets.valueHelp", VALUE)}
          onChange={(e) => setValue(e.target.value)}
        />
        <Button type="submit" variant="outlined" disabled={!valid || busy}>
          {t("settings.secrets.save")}
        </Button>
      </Box>
      {deleting !== null && <DeleteDialog name={deleting} busy={busy} onCancel={() => setDeleting(null)} onDelete={() => void remove(deleting)} />}
      {notice && (
        <Snackbar open autoHideDuration={6000} onClose={() => setNotice(null)}>
          <Alert severity={notice.severity} onClose={() => setNotice(null)}>
            {notice.text}
          </Alert>
        </Snackbar>
      )}
    </Box>
  );
}

import { useState } from "react";
import { useTranslation } from "react-i18next";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Divider from "@mui/material/Divider";
import FormHelperText from "@mui/material/FormHelperText";
import Snackbar from "@mui/material/Snackbar";
import { useApiQuery } from "@/hooks/useApiQuery";
import type { AutomationProblem, AutomationSettings } from "@/types";
import { problemsOf, saveSettings, settingsPath } from "./api";
import NumberField from "./NumberField";
import { ProblemList } from "./JobPanel";
import { failureReason, problemText } from "./problemWords";
import { isUnder } from "./ruleModel";
import { UserInput } from "./ValueInput";
import { WebhookHosts, WebhookSecrets } from "./WebhookSettings";

/** The cards-per-scan range the server accepts. */
const LIMIT = { min: 100, max: 20000 };
/** The grouping window in minutes; 0 sends each notification at once. */
const WINDOW = { min: 0, max: 1440 };
type Notice = { severity: "success" | "error"; text: string };
const FALLBACK_CODES = ["fallback_user_invalid", "fallback_grant_required"];
const HOSTS = "webhook_allow_hosts";
const atHosts = (p: AutomationProblem) => isUnder(p.path, HOSTS);
/** One host per line, blank lines left out. */
const hostList = (text: string) => text.split("\n").map((line) => line.trim()).filter(Boolean);

function WindowField({ value, onChange }: { value: number | ""; onChange: (n: number | "") => void }) {
  const { t, i18n } = useTranslation("automations");
  const help = () => {
    if (value === "") return t("settings.limit.invalid", { min: WINDOW.min.toLocaleString(i18n.language), max: WINDOW.max.toLocaleString(i18n.language) });
    return t(value === 0 ? "settings.window.atOnce" : "settings.window.help");
  };
  return (
    <Box>
      <NumberField integer {...WINDOW} label={t("settings.window.label")} value={value} error={value === ""} helperText={help()} onChange={onChange} />
    </Box>
  );
}

/** The Automations settings: fallback person, cards per scheduled scan, grouping window, webhook hosts and secrets. */
export default function SettingsPage() {
  const { t, i18n } = useTranslation(["automations", "common"]);
  const { data, loading, error, refetch } = useApiQuery<AutomationSettings>(settingsPath);
  const [edit, setEdit] = useState<{ fallback_user_id?: string | null; max_cards_per_scan?: number | ""; notify_window_minutes?: number | ""; webhook_allow_hosts?: string[]; hostsText?: string }>({});
  const [problems, setProblems] = useState<AutomationProblem[]>([]);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  if (loading && !data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress aria-label={t("common:labels.loading")} />
      </Box>
    );
  }
  if (error || !data) {
    return (
      <Alert severity="error" action={<Button onClick={refetch}>{t("list.tryAgain")}</Button>}>
        {t("settings.loadFailed")}
      </Alert>
    );
  }

  const form = { ...data, ...edit };
  const hostsText = edit.hostsText ?? (form.webhook_allow_hosts ?? []).join("\n");
  const limitOk = form.max_cards_per_scan !== "";
  const fallbackProblems = problems.filter((p) => FALLBACK_CODES.includes(p.code));
  // The refused problems that belong to no field.
  const otherProblems = problems.filter((p) => !FALLBACK_CODES.includes(p.code) && !atHosts(p));
  // A refused line is named by the host the server was sent at that place.
  const refusedHosts = problems.filter(atHosts).map((p) => {
    const words = problemText(t, p);
    if (p.path === HOSTS) return words;
    const host = hostList(hostsText)[Number(p.path.slice(HOSTS.length + 1, -1))];
    return t("settings.hosts.refused", { host, problem: words });
  });
  const range = { min: LIMIT.min.toLocaleString(i18n.language), max: LIMIT.max.toLocaleString(i18n.language) };

  // A refusal that names its problem shows it at its field; any other failure is a notice.
  const failed = (e: unknown) => {
    const refused = problemsOf(e);
    if (refused.length) return setProblems(refused);
    setNotice({ severity: "error", text: t("notice.settingsFailed", { error: failureReason(t, e, t("common:errors.generic")) }) });
  };

  const save = async () => {
    if (form.max_cards_per_scan === "" || form.notify_window_minutes === "") return;
    setSaving(true);
    setProblems([]);
    try {
      const saved = await saveSettings({
        fallback_user_id: form.fallback_user_id,
        max_cards_per_scan: form.max_cards_per_scan,
        notify_window_minutes: form.notify_window_minutes,
        // Sent only once edited, so a save cannot restore a host removed by someone else.
        webhook_allow_hosts: edit.hostsText === undefined ? undefined : hostList(hostsText),
      });
      setEdit(saved);
      refetch();
      setNotice({ severity: "success", text: t("notice.settingsSaved") });
    } catch (e) {
      failed(e);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 3, maxWidth: 560 }}>
      {otherProblems.length > 0 && (
        <Alert severity="error">
          <ProblemList problems={otherProblems} />
        </Alert>
      )}
      <Box>
        <UserInput
          label={t("settings.fallback.label")}
          describedBy="settings-fallback-help"
          value={form.fallback_user_id ?? ""}
          onChange={(id) => {
            setEdit((e) => ({ ...e, fallback_user_id: id === "" ? null : String(id) }));
            setProblems((ps) => ps.filter((p) => !FALLBACK_CODES.includes(p.code)));
          }}
        />
        <FormHelperText id="settings-fallback-help" error={fallbackProblems.length > 0} role={fallbackProblems.length > 0 ? "alert" : undefined}>
          {fallbackProblems.length > 0 ? problemText(t, fallbackProblems[0]) : t("settings.fallback.help")}
        </FormHelperText>
      </Box>
      <Box>
        <NumberField
          integer
          {...LIMIT}
          label={t("settings.limit.label")}
          value={form.max_cards_per_scan}
          error={!limitOk}
          helperText={limitOk ? t("settings.limit.help") : t("settings.limit.invalid", range)}
          onChange={(n) => setEdit((e) => ({ ...e, max_cards_per_scan: n }))}
        />
      </Box>
      <WindowField value={form.notify_window_minutes} onChange={(n) => setEdit((e) => ({ ...e, notify_window_minutes: n }))} />
      <WebhookHosts
        value={hostsText}
        refused={refusedHosts}
        onChange={(text) => {
          setEdit((e) => ({ ...e, hostsText: text }));
          setProblems((ps) => ps.filter((p) => !atHosts(p)));
        }}
      />
      <Box>
        <Button variant="contained" disabled={!limitOk || form.notify_window_minutes === "" || saving} onClick={save}>
          {t("common:actions.save")}
        </Button>
      </Box>
      <Divider />
      <WebhookSecrets />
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

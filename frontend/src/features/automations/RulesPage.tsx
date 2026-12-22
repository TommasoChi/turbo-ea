import { useMemo, useState } from "react";
import { Link as RouterLink, useNavigate, useOutletContext, useSearchParams } from "react-router";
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
import FormControl from "@mui/material/FormControl";
import InputLabel from "@mui/material/InputLabel";
import MenuItem from "@mui/material/MenuItem";
import Select from "@mui/material/Select";
import Snackbar from "@mui/material/Snackbar";
import Stack from "@mui/material/Stack";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import { hasPermission } from "@/components/RequirePermission";
import { compareByRank } from "@/lib/searchRank";
import type { AutomationRule } from "@/types";
import { createRule, deleteRule, clearHolds, getVocabulary, rulesPath, setEnabled } from "./api";
import { failureReason } from "./problemWords";
import { useSentenceLabels, useSentenceNames } from "./useSentenceNames";
import { draftFromRule } from "./ruleModel";
import RuleCard, { type RuleMenuAction } from "./RuleCard";
import RunNowDialog from "./RunNowDialog";
import { summarize } from "./summary";
import TurnOnDialog from "./TurnOnDialog";
import Glyph from "./Glyph";

type Status = "all" | "on" | "paused" | "attention";
const STATUSES: Status[] = ["all", "on", "paused", "attention"];

const needsAttention = (r: AutomationRule) => r.problems.length > 0 || r.last_outcome === "failed";
const MATCHES: Record<Status, (r: AutomationRule) => boolean> = {
  all: () => true,
  on: (r) => r.enabled,
  paused: (r) => !r.enabled,
  attention: needsAttention,
};

type Pending = { kind: "delete" | "again"; rule: AutomationRule };
type Notice = { severity: "success" | "error"; text: string };

/** The rules a status tab, a card type and the search box leave, best match first while searching. */
function filterRules(
  rules: AutomationRule[],
  f: { status: Status; typeKey: string; query: string },
  locale: string,
): AutomationRule[] {
  const needle = f.query.toLowerCase();
  const out = rules.filter(
    (r) =>
      MATCHES[f.status](r) &&
      (!f.typeKey || r.subject_type === f.typeKey) &&
      (!needle || r.name.toLowerCase().includes(needle)),
  );
  return needle ? out.sort(compareByRank(f.query, locale)) : out;
}

interface PendingDialogProps {
  pending: Pending | null;
  onClose: () => void;
  onConfirm: () => void;
}

/** The confirmation for Delete and Let it act again. */
function PendingDialog({ pending, onClose, onConfirm }: PendingDialogProps) {
  const { t } = useTranslation(["automations", "common"]);
  return (
    <Dialog open={!!pending} onClose={onClose} maxWidth="xs" fullWidth disableRestoreFocus>
      <DialogTitle>{pending && t(`${pending.kind}.title`)}</DialogTitle>
      <DialogContent>
        <DialogContentText>{pending && t(`${pending.kind}.body`, { name: pending.rule.name })}</DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("common:actions.cancel")}</Button>
        <Button variant="contained" color={pending?.kind === "delete" ? "error" : "primary"} onClick={onConfirm}>
          {pending && t(`${pending.kind}.confirm`)}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

/** The Rules tab: a card per rule, filtered by status, card type and a search box. */
export default function RulesPage() {
  const { t, i18n } = useTranslation(["automations", "common"]);
  const navigate = useNavigate();
  const { user } = useAuthContext();
  const outlet = useOutletContext<{ refreshOverview: () => void } | undefined>();
  const canManage = hasPermission(user?.permissions, "automations.manage");
  // The status lives in the URL so the On tile above, and a shared link, filter the list.
  const [params, setParams] = useSearchParams();
  const asked = params.get("status");
  const status: Status = STATUSES.includes(asked as Status) ? (asked as Status) : "all";
  const setStatus = (next: Status) =>
    setParams(
      (p) => {
        if (next === "all") p.delete("status");
        else p.set("status", next);
        return p;
      },
      { replace: true },
    );
  const [search, setSearch] = useState("");
  const [typeKey, setTypeKey] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [turnOn, setTurnOn] = useState<AutomationRule | null>(null);
  const [pending, setPending] = useState<Pending | null>(null);
  const [running, setRunning] = useState<AutomationRule | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);

  const { data, loading, error, refetch } = useApiQuery<AutomationRule[]>(rulesPath);
  const rules = useMemo(() => data ?? [], [data]);

  const { vocabularies, vocabularyFailed, userNames, tagNames, cardNames } = useSentenceNames(rules);
  const { typeName, labelsFor } = useSentenceLabels();
  const nameLimit = (rule: AutomationRule) => vocabularies[rule.subject_type]?.limits.name_length;

  const sentenceFor = (rule: AutomationRule) =>
    summarize(
      draftFromRule(rule),
      labelsFor(rule.subject_type, vocabularies[rule.subject_type], { tagNames, userNames, cardNames }),
      i18n.language,
    );

  const counts = Object.fromEntries(STATUSES.map((s) => [s, rules.filter(MATCHES[s]).length])) as Record<Status, number>;
  const typeOptions = [...new Set(rules.map((r) => r.subject_type))];
  const query = search.trim();
  const visible = filterRules(rules, { status, typeKey, query }, i18n.language);

  const reload = () => {
    refetch();
    outlet?.refreshOverview();
  };
  const fail = (key: string, e: unknown) =>
    setNotice({
      severity: "error",
      text: t(key, { error: failureReason(t, e, t("common:errors.generic")) }),
    });

  const changeEnabled = async (rule: AutomationRule, enabled: boolean) => {
    setTurnOn(null);
    setBusy(rule.id);
    try {
      await setEnabled(rule.id, enabled);
      setNotice({ severity: "success", text: t(enabled ? "notice.turnedOn" : "notice.turnedOff") });
      reload();
    } catch (e) {
      fail(enabled ? "notice.turnOnFailed" : "notice.turnOffFailed", e);
    } finally {
      setBusy(null);
    }
  };

  const onToggle = (rule: AutomationRule) => (rule.enabled ? changeEnabled(rule, false) : setTurnOn(rule));

  const onAction = async (action: RuleMenuAction, rule: AutomationRule) => {
    if (action === "duplicate") {
      try {
        const limit = nameLimit(rule) ?? (await getVocabulary(rule.subject_type)).limits.name_length;
        const copy = await createRule({
          ...draftFromRule(rule),
          name: t("copyName", { name: rule.name }).slice(0, limit),
          enabled: false,
        });
        void navigate(`/admin/automations/rules/${copy.id}`);
      } catch (e) {
        fail("notice.duplicateFailed", e);
      }
      return;
    }
    if (action === "run") return setRunning(rule);
    setPending({ kind: action, rule });
  };

  const confirmPending = async () => {
    if (!pending) return;
    const { kind, rule } = pending;
    setPending(null);
    try {
      if (kind === "delete") {
        await deleteRule(rule.id);
        setNotice({ severity: "success", text: t("notice.deleted") });
        reload();
      } else {
        const { cleared } = await clearHolds(rule.id);
        setNotice({ severity: "success", text: t("notice.cleared", { count: cleared }) });
      }
    } catch (e) {
      fail({ delete: "notice.deleteFailed", again: "notice.clearFailed" }[kind], e);
    }
  };

  if (loading && !data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress aria-label={t("common:labels.loading")} />
      </Box>
    );
  }
  if (error) {
    return (
      <Alert severity="error" action={<Button onClick={refetch}>{t("list.tryAgain")}</Button>}>
        {t("list.loadFailed")}
      </Alert>
    );
  }
  if (!rules.length) {
    return (
      <Box sx={{ textAlign: "center", py: 6 }}>
        <Glyph icon="smart_toy" size={48} />
        <Typography color="text.secondary" sx={{ my: 2, maxWidth: 480, mx: "auto" }}>
          {t("list.empty")}
        </Typography>
        {canManage && (
          <Box sx={{ display: "flex", gap: 2, justifyContent: "center", flexWrap: "wrap" }}>
            <Button variant="contained" component={RouterLink} to="/admin/automations/rules/new">
              {t("newRule")}
            </Button>
            <Button variant="outlined" component={RouterLink} to="/admin/automations/templates">
              {t("templates.start")}
            </Button>
          </Box>
        )}
      </Box>
    );
  }

  return (
    <Box>
      <Box sx={{ display: "flex", gap: 2, alignItems: "center", flexWrap: "wrap", mb: 1 }}>
        <TextField
          size="small"
          type="search"
          label={t("list.search")}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          sx={{ minWidth: 260 }}
        />
        <FormControl size="small" sx={{ minWidth: 200 }}>
          <InputLabel id="automation-type-filter">{t("list.cardType")}</InputLabel>
          <Select
            labelId="automation-type-filter"
            label={t("list.cardType")}
            value={typeKey}
            onChange={(e) => setTypeKey(e.target.value)}
          >
            <MenuItem value="">{t("list.allTypes")}</MenuItem>
            {typeOptions.map((k) => (
              <MenuItem key={k} value={k}>
                {typeName(k)}
              </MenuItem>
            ))}
          </Select>
        </FormControl>
      </Box>
      <Tabs value={status} onChange={(_e, v: Status) => setStatus(v)} variant="scrollable" scrollButtons="auto" sx={{ mb: 2 }}>
        {STATUSES.map((s) => (
          <Tab key={s} value={s} label={t("status.withCount", { status: t(`status.${s}`), n: counts[s] })} />
        ))}
      </Tabs>
      {vocabularyFailed && (
        <Alert severity="warning" sx={{ mb: 2 }}>
          {t("list.vocabularyFailed")}
        </Alert>
      )}
      {visible.length ? (
        <Stack spacing={1.5}>
          {visible.map((rule) => (
            <RuleCard
              key={rule.id}
              rule={rule}
              sentence={sentenceFor(rule)}
              typeLabel={typeName(rule.subject_type)}
              busy={busy === rule.id}
              canManage={canManage}
              onToggle={onToggle}
              onAction={onAction}
            />
          ))}
        </Stack>
      ) : (
        <Typography color="text.secondary">{t("list.noMatch")}</Typography>
      )}

      <TurnOnDialog
        open={!!turnOn}
        onClose={() => setTurnOn(null)}
        // Contract with the editor: `?test=1` opens the rule and starts a test run at once.
        onTest={() => turnOn && navigate(`/admin/automations/rules/${turnOn.id}?test=1`)}
        onTurnOn={() => turnOn && changeEnabled(turnOn, true)}
      />
      <PendingDialog
        pending={pending}
        onClose={() => setPending(null)}
        onConfirm={confirmPending}
      />
      {running && (
        <RunNowDialog
          ruleId={running.id}
          ruleName={running.name}
          onClose={() => {
            setRunning(null);
            reload();
          }}
        />
      )}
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

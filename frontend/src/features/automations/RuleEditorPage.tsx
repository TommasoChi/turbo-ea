/**
 * The rule editor, at `/admin/automations/rules/new` and `/admin/automations/rules/:id`: a rule in three plain
 * steps (When, If, Then) with the rule read back in words beside them.
 *
 * Contract with the Rules list: `?test=1` on the URL means "open the rule and start a test run at once".
 * The Test run button is rendered here and held back until a run can be started from the page.
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link as RouterLink, useNavigate, useParams } from "react-router";
import { useTranslation } from "react-i18next";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Card from "@mui/material/Card";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import Collapse from "@mui/material/Collapse";
import FormControlLabel from "@mui/material/FormControlLabel";
import Snackbar from "@mui/material/Snackbar";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { ApiError } from "@/api/client";
import { hasPermission } from "@/components/RequirePermission";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useUnsavedChangesGuard } from "@/hooks/useUnsavedChangesGuard";
import type { AutomationProblem, AutomationRule, AutomationRuleDraft, AutomationVocabulary, TagGroup } from "@/types";
import { createRule, rulePath, setEnabled, updateRule } from "./api";
import ConditionBuilder from "./ConditionBuilder";
import Glyph from "./Glyph";
import PlainWordsPanel from "./PlainWordsPanel";
import { clientProblems, draftFromRule, emptyDraft, toPayload } from "./ruleModel";
import { summarize, type SummaryLabels } from "./summary";
import { useSentenceLabels, useSentenceNames } from "./useSentenceNames";
import WhenStep from "./WhenStep";

const BASE = "/admin/automations";

const isProblem = (p: unknown): p is AutomationProblem =>
  !!p && typeof p === "object" && typeof (p as AutomationProblem).code === "string" && typeof (p as AutomationProblem).path === "string";

type Refusal = { problems?: unknown; detail?: { problems?: unknown } };

/** The problems a refused request carries, wherever the server put them; none for any other failure. */
function problemsOf(err: unknown): AutomationProblem[] {
  const detail = err instanceof ApiError ? (err.detail as Refusal | unknown[] | null) : null;
  const list = Array.isArray(detail) ? detail : (detail?.problems ?? detail?.detail?.problems);
  return Array.isArray(list) ? list.filter(isProblem) : [];
}

function withoutRepeats(list: AutomationProblem[]) {
  const seen = new Set<string>();
  return list.filter((p) => {
    const key = `${p.code}:${p.path}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

type Notice = { severity: "success" | "error"; text: string };

interface ActionsInput {
  id: string | undefined;
  draft: AutomationRuleDraft;
  onSaved: (saved: AutomationRule) => void;
  onToggled: (saved: AutomationRule) => void;
  onRefused: (problems: AutomationProblem[]) => void;
}

/** Save and Turn on / Pause: one request at a time, each answered with a notice and, when refused, its problems. */
function useRuleActions({ id, draft, onSaved, onToggled, onRefused }: ActionsInput) {
  const { t } = useTranslation(["automations", "common"]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  const run = async (request: () => Promise<AutomationRule>, done: (r: AutomationRule) => void, okKey: string, failKey: string) => {
    setBusy(true);
    try {
      done(await request());
      setNotice({ severity: "success", text: t(okKey) });
    } catch (e) {
      const refused = problemsOf(e);
      if (refused.length) onRefused(refused);
      setNotice({ severity: "error", text: t(failKey, { error: e instanceof Error ? e.message : t("common:errors.generic") }) });
    } finally {
      setBusy(false);
    }
  };

  const save = () => run(() => (id ? updateRule(id, toPayload(draft)) : createRule(toPayload(draft))), onSaved, "notice.saved", "notice.saveFailed");
  const toggle = () => {
    if (!id) return;
    const on = !draft.enabled;
    return run(() => setEnabled(id, on), onToggled, on ? "notice.turnedOn" : "notice.turnedOff", on ? "notice.turnOnFailed" : "notice.turnOffFailed");
  };
  return { busy, notice, clearNotice: () => setNotice(null), save, toggle };
}

/** One numbered step: the number is decoration, the heading is the name a screen reader finds. */
function Step({ n, title, help, path, children }: { n: number; title: string; help: string; path?: string; children: ReactNode }) {
  return (
    <Card variant="outlined" component="section" aria-labelledby={`automation-step-${n}`} data-problem-path={path} tabIndex={path ? -1 : undefined} sx={{ p: 2.5 }}>
      <Box sx={{ display: "flex", alignItems: "center", gap: 1.5, mb: 0.5 }}>
        <Box
          aria-hidden="true"
          sx={{ width: 28, height: 28, borderRadius: "50%", bgcolor: "primary.main", color: "primary.contrastText", display: "flex", alignItems: "center", justifyContent: "center", fontWeight: 600, flexShrink: 0 }}
        >
          {n}
        </Box>
        <Typography id={`automation-step-${n}`} variant="h6" component="h2">
          {title}
        </Typography>
      </Box>
      <Typography variant="body2" color="text.secondary" sx={{ mb: 2, ml: 5.5 }}>
        {help}
      </Typography>
      {children}
    </Card>
  );
}

interface HeaderProps {
  draft: AutomationRuleDraft;
  canManage: boolean;
  canToggle: boolean;
  canSave: boolean;
  onName: (name: string) => void;
  onToggle: () => void;
  onSave: () => void;
}

/** The name, the state and the buttons that act on the whole rule. */
function EditorHeader({ draft, canManage, canToggle, canSave, onName, onToggle, onSave }: HeaderProps) {
  const { t } = useTranslation(["automations", "common"]);
  return (
    <Box sx={{ display: "flex", gap: 1.5, alignItems: "flex-start", flexWrap: "wrap", mb: 1 }}>
      <Box data-problem-path="name" sx={{ flex: "1 1 320px" }}>
        <TextField fullWidth size="small" label={t("editor.name")} value={draft.name} disabled={!canManage} onChange={(e) => onName(e.target.value)} />
      </Box>
      <Chip
        icon={<Glyph icon={draft.enabled ? "toggle_on" : "toggle_off"} size={20} />}
        color={draft.enabled ? "success" : "default"}
        label={t(draft.enabled ? "status.on" : "status.paused")}
        sx={{ mt: 0.25 }}
      />
      {canManage && (
        <>
          <Button variant="outlined" disabled={!canToggle} onClick={onToggle}>
            {t(draft.enabled ? "editor.pause" : "editor.turnOn")}
          </Button>
          <Button variant="outlined" disabled startIcon={<Glyph icon="science" size={18} />}>
            {t("editor.testRun")}
          </Button>
          <Button variant="contained" disabled={!canSave} onClick={onSave}>
            {t("common:actions.save")}
          </Button>
        </>
      )}
    </Box>
  );
}

interface MoreProps {
  draft: AutomationRuleDraft;
  disabled: boolean;
  onChange: (draft: AutomationRuleDraft) => void;
}

/** Description and the two options a rule has, folded away until asked for. */
function MoreOptions({ draft, disabled, onChange }: MoreProps) {
  const { t } = useTranslation("automations");
  const [open, setOpen] = useState(false);
  const { options } = draft;
  const row = (key: "once_per_subject" | "reconcile", label: string, help: string) => (
    <>
      <FormControlLabel
        control={<Switch checked={options[key]} disabled={disabled} onChange={(_e, on) => onChange({ ...draft, options: { ...options, [key]: on } })} slotProps={{ input: { role: "switch" } }} />}
        label={label}
      />
      <Typography variant="caption" color="text.secondary" sx={{ mt: -1, ml: 6 }}>
        {help}
      </Typography>
    </>
  );
  return (
    <>
      <Button size="small" aria-expanded={open} aria-controls="automation-more-options" onClick={() => setOpen((v) => !v)} endIcon={<Glyph icon={open ? "expand_less" : "expand_more"} size={18} />}>
        {t("editor.moreOptions")}
      </Button>
      <Collapse in={open} id="automation-more-options" unmountOnExit>
        <Box sx={{ display: "flex", flexDirection: "column", gap: 1, py: 1.5, maxWidth: 640 }}>
          <TextField fullWidth multiline minRows={2} size="small" label={t("editor.description")} value={draft.description} disabled={disabled} onChange={(e) => onChange({ ...draft, description: e.target.value })} />
          {row("once_per_subject", t("editor.oncePerCard"), t("editor.oncePerCardHelp"))}
          {row("reconcile", t("editor.nightly"), t("editor.nightlyHelp"))}
        </Box>
      </Collapse>
    </>
  );
}

interface IfProps {
  draft: AutomationRuleDraft;
  vocabulary: AutomationVocabulary | undefined;
  failed: boolean;
  labels: SummaryLabels;
  tagGroups: TagGroup[];
  disabled: boolean;
  onChange: (draft: AutomationRuleDraft) => void;
}

/** The conditions, or why they cannot be edited yet: no card type chosen, the choices still loading, or failed. */
function IfStep({ draft, vocabulary, failed, labels, tagGroups, disabled, onChange }: IfProps) {
  const { t } = useTranslation(["automations", "common"]);
  if (vocabulary) {
    return (
      <ConditionBuilder
        group={draft.conditions}
        vocabulary={vocabulary}
        names={labels}
        tagGroups={tagGroups}
        triggerKind={draft.trigger.kind}
        disabled={disabled}
        onChange={(conditions) => onChange({ ...draft, conditions })}
      />
    );
  }
  if (draft.subject_type && !failed) return <CircularProgress size={22} aria-label={t("common:labels.loading")} />;
  return (
    <Typography variant="body2" color="text.secondary">
      {t("steps.chooseType")}
    </Typography>
  );
}

function RuleEditor({ rule }: { rule: AutomationRule | undefined }) {
  const { t, i18n } = useTranslation(["automations", "common"]);
  const navigate = useNavigate();
  const { user } = useAuthContext();
  const canManage = hasPermission(user?.permissions, "automations.manage");
  const id = rule?.id;

  const [baseline, setBaseline] = useState<AutomationRuleDraft>(() => (rule ? draftFromRule(rule) : emptyDraft("")));
  const [draft, setDraft] = useState(baseline);
  const [serverProblems, setServerProblems] = useState<AutomationProblem[]>(rule?.problems ?? []);
  // A new rule moves to its own URL from an effect, after the render that holds it as saved.
  const [savedId, setSavedId] = useState<string | null>(null);

  const dirty = JSON.stringify(draft) !== JSON.stringify(baseline);
  useUnsavedChangesGuard(dirty, t("editor.leaveConfirm"));
  useEffect(() => {
    if (savedId) navigate(`${BASE}/rules/${savedId}`, { replace: true });
  }, [savedId, navigate]);

  const edit = (next: AutomationRuleDraft) => {
    setDraft(next);
    // What the server said was about the draft before this change.
    setServerProblems([]);
  };
  const { busy, notice, clearNotice, save, toggle } = useRuleActions({
    id,
    draft,
    onRefused: setServerProblems,
    onSaved: (saved) => {
      const next = draftFromRule(saved);
      setBaseline(next);
      setDraft(next);
      setServerProblems(saved.problems ?? []);
      if (!id) setSavedId(saved.id);
    },
    onToggled: (saved) => {
      setBaseline((b) => ({ ...b, enabled: saved.enabled }));
      setDraft((d) => ({ ...d, enabled: saved.enabled }));
      setServerProblems(saved.problems ?? []);
    },
  });

  const refs = useMemo(() => [draft], [draft]);
  const { vocabularies, vocabularyFailed, userNames, tagNames, cardNames } = useSentenceNames(refs);
  const { data: tagGroups } = useApiQuery<TagGroup[]>("/tag-groups");
  const { types, relationTypes } = useMetamodel();
  const { typeNames, labelsFor } = useSentenceLabels();

  const vocabulary = vocabularies[draft.subject_type];
  const labels = labelsFor(draft.subject_type, vocabulary, { tagNames, userNames, cardNames });
  const problems = withoutRepeats([...clientProblems(draft, vocabulary), ...serverProblems]);

  const typeOptions = types
    .filter((ty) => !ty.is_hidden || ty.key === draft.subject_type)
    .map((ty) => ({ key: ty.key, label: typeNames[ty.key] ?? ty.key }))
    .sort((a, b) => a.label.localeCompare(b.label, i18n.language));
  const relationOptions = relationTypes
    .filter((r) => r.source_type_key === draft.subject_type || r.target_type_key === draft.subject_type)
    .map((r) => ({ key: r.key, label: labels.relationNames[r.key] ?? t("names.relation") }));

  return (
    <Box data-testid="automation-editor">
      <Button component={RouterLink} to={BASE} size="small" startIcon={<Glyph icon="arrow_back" size={18} />} sx={{ mb: 1 }}>
        {t("editor.back")}
      </Button>
      <EditorHeader
        draft={draft}
        canManage={canManage}
        canToggle={!!id && !dirty && !busy}
        canSave={dirty && !busy}
        onName={(name) => edit({ ...draft, name })}
        onToggle={toggle}
        onSave={save}
      />
      <MoreOptions draft={draft} disabled={!canManage} onChange={edit} />

      {!canManage && (
        <Alert severity="info" sx={{ my: 2 }}>
          {t("editor.readOnly")}
        </Alert>
      )}
      {vocabularyFailed && (
        <Alert severity="warning" sx={{ my: 2 }}>
          {t("editor.vocabularyFailed")}
        </Alert>
      )}

      <Box sx={{ display: "grid", gap: 3, mt: 2, gridTemplateColumns: { xs: "minmax(0, 1fr)", lg: "minmax(0, 1fr) 380px" }, alignItems: "start" }}>
        <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Step n={1} title={t("steps.when")} help={t("steps.whenHelp")}>
            <WhenStep draft={draft} vocabulary={vocabulary} types={typeOptions} relations={relationOptions} onChange={edit} disabled={!canManage} />
          </Step>
          <Step n={2} title={t("steps.if")} help={t("steps.ifHelp")}>
            <IfStep draft={draft} vocabulary={vocabulary} failed={vocabularyFailed} labels={labels} tagGroups={tagGroups ?? []} disabled={!canManage} onChange={edit} />
          </Step>
          <Step n={3} title={t("steps.then")} help={t("steps.thenHelp")} path="actions">
            {draft.actions.length ? (
              <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
                {draft.actions.map((a, i) => (
                  <Chip key={`${a.kind}-${i}`} variant="outlined" label={t(`act.${a.kind}`, { defaultValue: t("act.generic") })} />
                ))}
              </Box>
            ) : (
              <Typography variant="body2" color="text.secondary">
                {t("steps.noActions")}
              </Typography>
            )}
          </Step>
        </Box>
        <Box sx={{ position: { lg: "sticky" }, top: { lg: 16 } }}>
          <PlainWordsPanel sentence={summarize(draft, labels, i18n.language)} problems={problems} />
        </Box>
      </Box>

      {notice && (
        <Snackbar open autoHideDuration={6000} onClose={clearNotice}>
          <Alert severity={notice.severity} onClose={clearNotice}>
            {notice.text}
          </Alert>
        </Snackbar>
      )}
    </Box>
  );
}

/** Loads the rule named in the URL, then hands it to the editor; a new rule needs nothing loaded. */
export default function RuleEditorPage() {
  const { t } = useTranslation(["automations", "common"]);
  const { id } = useParams();
  const { data, loading, error, refetch } = useApiQuery<AutomationRule>(id ? rulePath(id) : null, { keepPreviousData: false });

  if (id && error) {
    return (
      <Alert severity="error" action={<Button onClick={refetch}>{t("list.tryAgain")}</Button>}>
        {t("editor.loadFailed")}
      </Alert>
    );
  }
  if (id && (loading || !data)) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress aria-label={t("common:labels.loading")} />
      </Box>
    );
  }
  return <RuleEditor key={id ?? "new"} rule={data} />;
}

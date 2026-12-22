/**
 * The rule editor, at `/admin/automations/rules/new` and `/admin/automations/rules/:id`: a rule in three plain
 * steps (When, If, Then) with the rule read back in words beside them.
 *
 * Contract with the Rules list: `?test=1` on the URL means "open the rule and start a test run at once".
 */
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link as RouterLink, useLocation, useNavigate, useParams } from "react-router";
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
import { apiErrorMessage } from "@/api/client";
import Switch from "@mui/material/Switch";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { hasPermission } from "@/components/RequirePermission";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useUnsavedChangesGuard } from "@/hooks/useUnsavedChangesGuard";
import type { AutomationAction, AutomationProblem, AutomationRule, AutomationRuleDraft, AutomationVocabulary, TagGroup } from "@/types";
import { SURVEY_SUBJECT } from "./actionModel";
import ActionsEditor from "./ActionsEditor";
import { createRule, problemsOf, rulePath, setEnabled, updateRule } from "./api";
import ConditionBuilder from "./ConditionBuilder";
import { focusField } from "./focusField";
import Glyph from "./Glyph";
import PlainWordsPanel from "./PlainWordsPanel";
import { withoutRepeats } from "./problemWords";
import TestRunDialog from "./TestRunDialog";
import { clientProblems, draftFromRule, emptyDraft, isUnder, toPayload } from "./ruleModel";
import { summarize, type SummaryLabels } from "./summary";
import { useSentenceLabels, useSentenceNames } from "./useSentenceNames";
import WhenStep from "./WhenStep";

const BASE = "/admin/automations";

/** The parts of the rule that sit under More options. */
const FOLDED = ["description", "options"];

type Notice = { severity: "success" | "error"; text: string };

interface ActionsInput {
  id: string | undefined;
  draft: AutomationRuleDraft;
  onSaved: (saved: AutomationRule) => void;
  onToggled: (saved: AutomationRule) => void;
  onRefused: (problems: AutomationProblem[]) => void;
  /** A notice already waiting when the editor opens: the one a new rule's save leaves behind. */
  initialNotice: Notice | null;
}

/** Save and Turn on / Pause: one request at a time, each answered with a notice and, when refused, its problems. */
function useRuleActions({ id, draft, onSaved, onToggled, onRefused, initialNotice }: ActionsInput) {
  const { t } = useTranslation(["automations", "common"]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(initialNotice);

  const run = async (
    request: () => Promise<AutomationRule>,
    done: (r: AutomationRule) => void,
    keys: { ok: string; fail: string; refused: string },
  ) => {
    setBusy(true);
    try {
      done(await request());
      setNotice({ severity: "success", text: t(keys.ok) });
    } catch (e) {
      const refused = problemsOf(e);
      if (refused.length) onRefused(refused);
      // The list beside the steps says what was refused; the notice only points at it.
      setNotice({ severity: "error", text: refused.length ? t(keys.refused, { count: refused.length }) : t(keys.fail, { error: apiErrorMessage(e, t("common:errors.generic")) }) });
    } finally {
      setBusy(false);
    }
  };

  const save = () =>
    run(() => (id ? updateRule(id, toPayload(draft)) : createRule(toPayload(draft))), onSaved, {
      ok: "notice.saved",
      fail: "notice.saveFailed",
      refused: "notice.saveRefused",
    });
  const toggle = () => {
    if (!id) return;
    const on = !draft.enabled;
    return run(() => setEnabled(id, on), onToggled, {
      ok: on ? "notice.turnedOn" : "notice.turnedOff",
      fail: on ? "notice.turnOnFailed" : "notice.turnOffFailed",
      refused: "notice.turnOnRefused",
    });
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
  isNew: boolean;
  draft: AutomationRuleDraft;
  canManage: boolean;
  canToggle: boolean;
  canSave: boolean;
  canTest: boolean;
  onName: (name: string) => void;
  onToggle: () => void;
  onTest: () => void;
  onSave: () => void;
}

/** The page title and state, the buttons that act on the whole rule, and the name below as the anchor of the page. */
function EditorHeader({ isNew, draft, canManage, canToggle, canSave, canTest, onName, onToggle, onTest, onSave }: HeaderProps) {
  const { t } = useTranslation(["automations", "common"]);
  return (
    <>
      <Box sx={{ display: "flex", gap: 1.5, alignItems: "center", flexWrap: "wrap", justifyContent: "space-between", mb: 2 }}>
        <Box sx={{ display: "flex", gap: 1.5, alignItems: "center" }}>
          <Typography variant="h5" component="h1" tabIndex={-1} data-problem-fallback>
            {t(isNew ? "editor.newTitle" : "editor.editTitle")}
          </Typography>
          <Chip
            icon={<Glyph icon={draft.enabled ? "toggle_on" : "toggle_off"} size={20} />}
            color={draft.enabled ? "success" : "default"}
            label={t(draft.enabled ? "status.on" : "status.paused")}
          />
        </Box>
        {canManage && (
          <Box sx={{ display: "flex", gap: 1, flexWrap: "wrap" }}>
            <Button variant="outlined" disabled={!canToggle} onClick={onToggle} startIcon={<Glyph icon={draft.enabled ? "pause" : "play_arrow"} />}>
              {t(draft.enabled ? "editor.pause" : "editor.turnOn")}
            </Button>
            <Button variant="outlined" disabled={!canTest} onClick={onTest} startIcon={<Glyph icon="science" />}>
              {t("editor.testRun")}
            </Button>
            <Button variant="contained" disabled={!canSave} onClick={onSave} startIcon={<Glyph icon="save" />}>
              {t("common:actions.save")}
            </Button>
          </Box>
        )}
      </Box>
      <Box data-problem-path="name" sx={{ mb: 1 }}>
        <TextField fullWidth label={t("editor.name")} slotProps={{ htmlInput: { maxLength: 200 } }} value={draft.name} disabled={!canManage} onChange={(e) => onName(e.target.value)} />
      </Box>
    </>
  );
}

interface MoreProps {
  draft: AutomationRuleDraft;
  disabled: boolean;
  open: boolean;
  onToggle: () => void;
  onChange: (draft: AutomationRuleDraft) => void;
}

/** Description and the two options a rule has, folded away until asked for. */
function MoreOptions({ draft, disabled, open, onToggle, onChange }: MoreProps) {
  const { t } = useTranslation("automations");
  const { options } = draft;
  const row = (key: "once_per_subject" | "reconcile", label: string, help: string) => (
    <Box data-problem-path={`options.${key}`}>
      <FormControlLabel
        control={<Switch checked={options[key]} disabled={disabled} onChange={(_e, on) => onChange({ ...draft, options: { ...options, [key]: on } })} slotProps={{ input: { role: "switch" } }} />}
        label={label}
      />
      <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: -1, ml: 6 }}>
        {help}
      </Typography>
    </Box>
  );
  return (
    <>
      <Button size="small" aria-expanded={open} aria-controls="automation-more-options" onClick={onToggle} startIcon={<Glyph icon="tune" />} endIcon={<Glyph icon={open ? "expand_less" : "expand_more"} size={18} />}>
        {t("editor.moreOptions")}
      </Button>
      <Collapse in={open} id="automation-more-options" unmountOnExit>
        <Box data-problem-path="options" tabIndex={-1} sx={{ display: "flex", flexDirection: "column", gap: 1, py: 1.5, maxWidth: 640 }}>
          <Box data-problem-path="description">
            <TextField fullWidth multiline minRows={2} label={t("editor.description")} slotProps={{ htmlInput: { maxLength: 4000 } }} value={draft.description} disabled={disabled} onChange={(e) => onChange({ ...draft, description: e.target.value })} />
          </Box>
          {draft.subject_type !== SURVEY_SUBJECT && (
            <>
              {row("once_per_subject", t("editor.oncePerCard"), t("editor.oncePerCardHelp"))}
              {row("reconcile", t("editor.nightly"), t("editor.nightlyHelp"))}
            </>
          )}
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

/** What stands in for a step's editor until it can be edited: the choices still loading, or no card type chosen (or the choices failed). */
function Waiting({ draft, failed }: { draft: AutomationRuleDraft; failed: boolean }) {
  const { t } = useTranslation(["automations", "common"]);
  if (draft.subject_type && !failed) return <CircularProgress size={22} aria-label={t("common:labels.loading")} />;
  return (
    <Typography variant="body2" color="text.secondary">
      {t("steps.chooseType")}
    </Typography>
  );
}

/** The conditions, or why they cannot be edited yet. */
function IfStep({ draft, vocabulary, failed, labels, tagGroups, disabled, onChange }: IfProps) {
  if (!vocabulary) return <Waiting draft={draft} failed={failed} />;
  return (
    <ConditionBuilder
      group={draft.conditions}
      vocabulary={vocabulary}
      names={labels}
      tagGroups={tagGroups}
      triggerKind={draft.trigger.kind}
      disabled={disabled}
      surveys={draft.subject_type === SURVEY_SUBJECT}
      onChange={(conditions) => onChange({ ...draft, conditions })}
    />
  );
}

interface ThenProps extends Omit<IfProps, "onChange"> {
  problems: AutomationProblem[];
  onChange: (actions: AutomationAction[], touched: string[]) => void;
}

/** The actions, or why they cannot be edited yet. */
function ThenStep({ draft, vocabulary, failed, labels, tagGroups, problems, disabled, onChange }: ThenProps) {
  if (!vocabulary) return <Waiting draft={draft} failed={failed} />;
  return (
    <ActionsEditor
      actions={draft.actions}
      onChange={onChange}
      vocabulary={vocabulary}
      labels={labels}
      subjectType={draft.subject_type}
      triggerKind={draft.trigger.kind}
      tagGroups={tagGroups}
      problems={problems}
      disabled={disabled}
    />
  );
}

/** Whether the test run is open. The Rules list sends `?test=1`: open it once, then drop the parameter so a reload does not reopen it. */
function useTestRunOpen(canManage: boolean) {
  const navigate = useNavigate();
  const { pathname, search } = useLocation();
  const [testing, setTesting] = useState(false);
  const wanted = new URLSearchParams(search).get("test") === "1";
  useEffect(() => {
    if (!wanted) return;
    if (canManage) setTesting(true);
    const rest = new URLSearchParams(search);
    rest.delete("test");
    void navigate({ pathname, search: rest.toString() }, { replace: true });
  }, [wanted, canManage, navigate, pathname, search]);
  return [testing, setTesting] as const;
}

interface TestRunProps {
  open: boolean;
  draft: AutomationRuleDraft;
  ruleId: string | undefined;
  dirty: boolean;
  labels: SummaryLabels;
  onClose: () => void;
}

/** The test run of the rule as it is on the page: of the stored rule when nothing was edited, of the draft otherwise. */
function TestRun({ open, draft, ruleId, dirty, labels, onClose }: TestRunProps) {
  if (!open) return null;
  return <TestRunDialog draft={draft} ruleId={ruleId} useDraft={dirty || !ruleId} labels={labels} onClose={onClose} />;
}

function RuleEditor({ rule }: { rule: AutomationRule | undefined }) {
  const { t, i18n } = useTranslation(["automations", "common"]);
  const navigate = useNavigate();
  const location = useLocation();
  const { user } = useAuthContext();
  const canManage = hasPermission(user?.permissions, "automations.manage");
  const id = rule?.id;

  const [baseline, setBaseline] = useState<AutomationRuleDraft>(() => (rule ? draftFromRule(rule) : emptyDraft("")));
  const [draft, setDraft] = useState(baseline);
  const [serverProblems, setServerProblems] = useState<AutomationProblem[]>(rule?.problems ?? []);
  // A new rule moves to its own URL from an effect, after the render that holds it as saved.
  const [savedId, setSavedId] = useState<string | null>(null);
  const [showMore, setShowMore] = useState(false);
  const [pendingFocus, setPendingFocus] = useState<string | null>(null);
  const [testing, setTesting] = useTestRunOpen(canManage);

  const dirty = JSON.stringify(draft) !== JSON.stringify(baseline);
  const whenSettled = useUnsavedChangesGuard(dirty, t("editor.leaveConfirm"));
  useEffect(() => {
    if (!savedId) return;
    let live = true;
    // The guard drops its history entry with an asynchronous Back: moving on before it lands would be undone by it.
    void whenSettled().then(() => live && navigate(`${BASE}/rules/${savedId}`, { replace: true, state: { saved: true } }));
    return () => {
      live = false;
    };
  }, [savedId, navigate, whenSettled]);
  const savedBefore = (location.state as { saved?: boolean } | null)?.saved;
  useEffect(() => {
    // The notice is read once; a reload or a Back to this entry must not replay it.
    if (savedBefore) void navigate({ pathname: location.pathname, search: location.search }, { replace: true, state: null });
  }, [savedBefore, navigate, location.pathname, location.search]);
  useEffect(() => {
    if (pendingFocus && showMore) {
      focusField(pendingFocus);
      setPendingFocus(null);
    }
  }, [pendingFocus, showMore]);

  /** A change of the draft; what the server said about the parts it touched no longer applies, the rest still does. */
  const edit = (next: AutomationRuleDraft, ...touched: string[]) => {
    setDraft(next);
    setServerProblems((list) => list.filter((p) => !touched.some((prefix) => isUnder(p.path, prefix))));
  };
  /** A change of the actions: the list-level problems no longer hold, nor those under the parts it touched. */
  const editActions = (actions: AutomationAction[], touched: string[]) => {
    setDraft({ ...draft, actions });
    setServerProblems((list) => list.filter((p) => p.path !== "actions" && !touched.some((prefix) => isUnder(p.path, prefix))));
  };
  const { busy, notice, clearNotice, save, toggle } = useRuleActions({
    id,
    draft,
    initialNotice: savedBefore ? { severity: "success", text: t("notice.saved") } : null,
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
  const tagGroupsQuery = useApiQuery<TagGroup[]>("/tag-groups");
  const tagGroups = tagGroupsQuery.data;
  const { vocabularies, vocabularyFailed, vocabularyMissing, userNames, tagNames, cardNames } = useSentenceNames(refs, tagGroupsQuery);
  const { types, relationTypes } = useMetamodel();
  const { typeName, labelsFor } = useSentenceLabels();

  const vocabulary = vocabularies[draft.subject_type];
  const labels = labelsFor(draft.subject_type, vocabulary, { tagNames, userNames, cardNames });
  const problems = withoutRepeats([...clientProblems(draft, vocabulary), ...serverProblems]);

  const surveys = draft.subject_type === SURVEY_SUBJECT;
  const typeOptions = types
    .filter((ty) => !ty.is_hidden || ty.key === draft.subject_type)
    .map((ty) => ({ key: ty.key, label: typeName(ty.key) }))
    .sort((a, b) => a.label.localeCompare(b.label, i18n.language));
  const relationOptions = relationTypes
    .filter((r) => r.source_type_key === draft.subject_type || r.target_type_key === draft.subject_type)
    .map((r) => ({ key: r.key, label: labels.relationNames[r.key] ?? t("names.relation") }));

  const focusPath = (path: string) => {
    // What sits under More options is not on the page until that is open.
    if (!showMore && FOLDED.some((prefix) => isUnder(path, prefix))) {
      setShowMore(true);
      setPendingFocus(path);
    } else {
      focusField(path);
    }
  };

  return (
    <Box data-testid="automation-editor">
      <Button component={RouterLink} to={BASE} size="small" startIcon={<Glyph icon="arrow_back" size={18} />} sx={{ mb: 1 }}>
        {t("editor.back")}
      </Button>
      <EditorHeader
        isNew={!id}
        draft={draft}
        canManage={canManage}
        canToggle={!!id && !dirty && !busy}
        canSave={dirty && !busy}
        canTest={!busy}
        onName={(name) => edit({ ...draft, name }, "name")}
        onToggle={toggle}
        onTest={() => setTesting(true)}
        onSave={save}
      />
      <MoreOptions draft={draft} disabled={!canManage} open={showMore} onToggle={() => setShowMore((v) => !v)} onChange={(d) => edit(d, ...FOLDED)} />

      {!canManage && (
        <Alert severity="info" sx={{ my: 2 }}>
          {t("editor.readOnly")}
        </Alert>
      )}
      {vocabularyMissing && (
        <Alert severity="warning" sx={{ my: 2 }}>
          {t("problems.card_type_unknown")}
        </Alert>
      )}
      {vocabularyFailed && (
        <Alert severity="warning" sx={{ my: 2 }}>
          {t("editor.vocabularyFailed")}
        </Alert>
      )}

      <Box sx={{ display: "grid", gap: 3, mt: 2, gridTemplateColumns: { xs: "minmax(0, 1fr)", lg: "minmax(0, 1fr) 380px" }, alignItems: "start" }}>
        <Box sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
          <Step n={1} title={t("steps.when")} help={t(surveys ? "steps.whenHelpSurveys" : "steps.whenHelp")} path="trigger">
            <WhenStep
              draft={draft}
              vocabulary={vocabulary}
              types={typeOptions}
              relations={relationOptions}
              // Conditions and actions are only cleared by a new card type; their problems stay until then.
              onChange={(d) => edit(d, ...(d.subject_type === draft.subject_type ? ["trigger"] : ["subject_type", "trigger", "conditions", "actions", "options"]))}
              disabled={!canManage}
              canManageSurveys={hasPermission(user?.permissions, "surveys.manage")}
            />
          </Step>
          <Step n={2} title={t("steps.if")} help={t(surveys ? "steps.ifHelpSurveys" : "steps.ifHelp")}>
            <IfStep draft={draft} vocabulary={vocabulary} failed={vocabularyFailed || vocabularyMissing} labels={labels} tagGroups={tagGroups ?? []} disabled={!canManage} onChange={(d) => edit(d, "conditions")} />
          </Step>
          <Step n={3} title={t("steps.then")} help={t(surveys ? "steps.thenHelpSurveys" : "steps.thenHelp")} path="actions">
            <ThenStep
              draft={draft}
              vocabulary={vocabulary}
              failed={vocabularyFailed || vocabularyMissing}
              labels={labels}
              tagGroups={tagGroups ?? []}
              problems={problems}
              disabled={!canManage}
              onChange={editActions}
            />
          </Step>
        </Box>
        <Box sx={{ position: { lg: "sticky" }, top: { lg: 16 } }}>
          <PlainWordsPanel sentence={summarize(draft, labels, i18n.language)} problems={problems} fieldNames={labels.fieldNames} onFocusPath={focusPath} />
        </Box>
      </Box>

      <TestRun open={testing} draft={draft} ruleId={id} dirty={dirty} labels={labels} onClose={() => setTesting(false)} />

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
  // What the query holds may still be the rule of the page before; only the rule this URL names is the editor's.
  const rule = id && data?.id === id ? data : undefined;

  if (id && error) {
    return (
      <Alert severity="error" action={<Button onClick={refetch}>{t("list.tryAgain")}</Button>}>
        {t("editor.loadFailed")}
      </Alert>
    );
  }
  if (id && (loading || !rule)) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress aria-label={t("common:labels.loading")} />
      </Box>
    );
  }
  return <RuleEditor key={id ?? "new"} rule={rule} />;
}

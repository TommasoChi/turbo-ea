/**
 * What a test run or Run now shows once it has been asked for: why it did not start, how far it is, then
 * counts in plain words and, for a test run, what would happen card by card. Everything comes from codes the
 * server sends; nothing on screen is a code, an id or a key.
 */
import { Link as RouterLink } from "react-router";
import type { TFunction } from "i18next";
import { Trans, useTranslation } from "react-i18next";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Divider from "@mui/material/Divider";
import LinearProgress from "@mui/material/LinearProgress";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { useDateFormat } from "@/hooks/useDateFormat";
import type { AutomationActionOutcome, AutomationProblem, AutomationReport, AutomationScanResult } from "@/types";
import type { SummaryLabels } from "./summary";
import { useJob } from "./useJob";
import { actionSentence, countsSentence, failureText, type JobMode } from "./jobWords";
import { problemText, withoutRepeats } from "./problemWords";
import type { StartState } from "./useStartedJob";

function ProblemList({ problems, fieldNames }: { problems: AutomationProblem[]; fieldNames?: Record<string, string> }) {
  const { t } = useTranslation("automations");
  return (
    <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
      {withoutRepeats(problems).map((p) => (
        <li key={`${p.code}:${p.path}`}>{problemText(t, p, fieldNames)}</li>
      ))}
    </Box>
  );
}

function CardLink({ id, name }: { id: string | null; name: string }) {
  if (!id) return <>{name}</>;
  return (
    <Link component={RouterLink} to={`/cards/${id}`} underline="hover">
      {name}
    </Link>
  );
}

interface LineProps {
  action: AutomationActionOutcome;
  labels: SummaryLabels;
}

/** One action of a card: what it would do, or why it could not. */
function ActionLine({ action, labels }: LineProps) {
  const { t } = useTranslation(["automations", "common"]);
  const { formatDate } = useDateFormat();
  if (action.status === "failed") {
    return (
      <Typography variant="body2" color="error">
        {failureText(t, labels, action)}
      </Typography>
    );
  }
  const { key, values, card } = actionSentence(t, labels, formatDate, action);
  return (
    <Typography variant="body2">
      <Trans
        t={t}
        i18nKey={key}
        ns="automations"
        values={values}
        shouldUnescape
        tOptions={{ interpolation: { escapeValue: true } }}
        defaults={t("action.unknown")}
        components={{ card: <CardLink id={card?.id || null} name={card?.name ?? ""} /> }}
      />
    </Typography>
  );
}

function Reports({ reports, matched, labels }: { reports: AutomationReport[]; matched: number; labels: SummaryLabels }) {
  const { t } = useTranslation("automations");
  const shown = reports.filter((r) => r.actions.length);
  if (!shown.length) return null;
  return (
    <Box>
      <Divider sx={{ my: 1.5 }} />
      <Typography variant="subtitle2" component="h3" sx={{ mb: 1 }}>
        {t("testRun.cardsTitle")}
      </Typography>
      <Box component="ul" sx={{ listStyle: "none", m: 0, p: 0, display: "flex", flexDirection: "column", gap: 1.5 }}>
        {shown.map((r, i) => (
          <li key={`${r.subject_id}:${i}`}>
            <Typography variant="body2" sx={{ fontWeight: 600 }}>
              <CardLink id={r.subject_id} name={r.subject_name ?? t("names.card")} />
            </Typography>
            <Box sx={{ pl: 2 }}>
              {r.actions.map((a, j) => (
                <ActionLine key={`${a.kind}:${j}`} action={a} labels={labels} />
              ))}
            </Box>
          </li>
        ))}
      </Box>
      {matched > reports.length && (
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1 }}>
          {t("testRun.cardsMore", { count: reports.length })}
        </Typography>
      )}
    </Box>
  );
}

function Finished({ result, mode, labels }: { result: AutomationScanResult; mode: JobMode; labels?: SummaryLabels }) {
  const { t, i18n } = useTranslation(["automations", "common"]);
  const skipped = result.matched - result.fired;
  const note = result.note ? `result.note.${result.note}` : "";
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
      {mode === "test" && (
        <Typography variant="body2" color="text.secondary">
          {t("testRun.checked", { count: result.scanned, matched: result.matched })}
        </Typography>
      )}
      {result.failed > 0 && (
        <Typography variant="body2" color="error">
          {t(mode === "test" ? "testRun.failedCards" : "runResult.failedCards", { count: result.failed })}
        </Typography>
      )}
      {mode === "run" && skipped > 0 && (
        <Typography variant="body2" color="text.secondary">
          {t("runResult.alreadyActed", { count: skipped })}
        </Typography>
      )}
      {result.truncated && (
        <Alert severity="info">{t(mode === "test" ? "testRun.cap" : "runResult.cap", { limit: result.scanned.toLocaleString(i18n.language) })}</Alert>
      )}
      {note && i18n.exists(note, { ns: "automations" }) && <Alert severity="info">{t(note)}</Alert>}
      {mode === "test" && labels && <Reports reports={result.reports} matched={result.matched} labels={labels} />}
    </Box>
  );
}

interface FollowedProps {
  jobId: string;
  /** The kind the server named when the job was started or found; the job's own answer replaces it. */
  kind: string;
  followed: boolean;
  ruleId?: string;
  labels?: SummaryLabels;
}

type T = TFunction<["automations", "common"]>;
type Followed = ReturnType<typeof useJob>;

/** The live line: how far a running job is, or the headline of a finished one. */
function statusOf(t: T, { job }: Followed, mode: JobMode, running: boolean): string {
  if (job?.state === "done" && job.result) return countsSentence(t, job.result, mode);
  if (!running) return "";
  const { scanned = 0, total = 0 } = job?.progress ?? {};
  return total > 0 ? t("job.progress", { scanned, count: total }) : t("job.looking");
}

/** Why a job cannot be shown: lost, its progress unreadable (it can be asked again), or failed. */
function JobTrouble({ followed, mode }: { followed: Followed; mode: JobMode }) {
  const { t } = useTranslation("automations");
  const { job, lost, failed, retry } = followed;
  return (
    <>
      {lost && <Alert severity="info">{t(mode === "test" ? "job.lostTest" : "job.lostRun")}</Alert>}
      {failed && (
        <Alert severity="error" action={<Button color="inherit" onClick={retry}>{t("job.tryAgain")}</Button>}>
          {t("job.pollFailed")}
        </Alert>
      )}
      {job?.state === "failed" && <Alert severity="error">{t("job.failedRun")}</Alert>}
    </>
  );
}

/** The bar while a job runs, and the live line announcing how far it is or what it did. */
function JobStatus({ tracked, mode, running }: { tracked: Followed; mode: JobMode; running: boolean }) {
  const { t } = useTranslation(["automations", "common"]);
  const { scanned = 0, total = 0 } = tracked.job?.progress ?? {};
  const status = statusOf(t, tracked, mode, running);
  const finished = tracked.job?.state === "done";
  return (
    <>
      {running && (
        <LinearProgress
          variant={total > 0 ? "determinate" : "indeterminate"}
          value={total > 0 ? Math.round((scanned / total) * 100) : undefined}
          aria-label={t("job.progressLabel")}
        />
      )}
      <Box role="status" aria-live="polite">
        {status && (
          <Typography variant={finished ? "h6" : "body2"} component="p" color={finished ? "text.primary" : "text.secondary"}>
            {status}
          </Typography>
        )}
      </Box>
    </>
  );
}

/**
 * A job being followed: progress while it runs, the result when it is done. What it is worded as (a test run
 * or a real run) is the job's own kind, never the dialog's.
 */
function FollowedJob({ jobId, kind, followed, ruleId, labels }: FollowedProps) {
  const { t } = useTranslation("automations");
  const tracked = useJob(jobId);
  const { job, lost, failed } = tracked;
  const mode: JobMode = (job?.kind ?? kind) === "simulate" ? "test" : "run";
  const result = job?.state === "done" ? job.result : null;
  const running = !lost && !failed && !result && job?.state !== "failed";
  return (
    <Box sx={{ display: "flex", flexDirection: "column", gap: 1 }}>
      {followed && <Alert severity="info">{t("job.followed")}</Alert>}
      <JobStatus tracked={tracked} mode={mode} running={running} />
      <JobTrouble followed={tracked} mode={mode} />
      {result && <Finished result={result} mode={mode} labels={labels} />}
      {mode === "run" && ruleId && (
        <Box>
          <Button component={RouterLink} to={`/admin/automations/activity?rule=${ruleId}`} size="small">
            {t("run.activity")}
          </Button>
        </Box>
      )}
    </Box>
  );
}

interface Props {
  state: StartState;
  /** Names for the card-by-card list of a test run; a real run has no such list. */
  labels?: SummaryLabels;
  /** The rule being run: a real run links to what it did in Activity. */
  ruleId?: string;
  onFollow: (jobId: string, kind: string) => void;
}

/** The body of a test run or Run now dialog, for whatever the request to start it answered. */
export default function JobPanel({ state, labels, ruleId, onFollow }: Props) {
  const { t } = useTranslation("automations");
  switch (state.phase) {
    case "idle":
      return null;
    case "starting":
      return (
        <Box sx={{ display: "flex", alignItems: "center", gap: 1.5 }}>
          <CircularProgress size={20} aria-label={t("job.starting")} />
          <Typography variant="body2">{t("job.starting")}</Typography>
        </Box>
      );
    case "started":
      return <FollowedJob jobId={state.jobId} kind={state.kind} followed={state.followed} ruleId={ruleId} labels={labels} />;
    case "busy":
      return (
        <Alert severity="info" action={<Button color="inherit" onClick={() => onFollow(state.jobId, state.kind)}>{t("job.follow")}</Button>}>
          {t(state.kind === "simulate" ? "job.busy.simulate" : state.kind === "run" ? "job.busy.run" : "job.busy.other")}
        </Alert>
      );
    case "refused":
      return (
        <Alert severity="warning">
          <Typography variant="body2" sx={{ mb: 0.5 }}>
            {t("job.refused")}
          </Typography>
          <ProblemList problems={state.problems} fieldNames={labels?.fieldNames} />
        </Alert>
      );
    case "paused":
      return <Alert severity="warning">{t("job.paused")}</Alert>;
    case "forbidden":
      return <Alert severity="error">{t("job.notAllowed")}</Alert>;
    case "failed":
      return <Alert severity="error">{t("job.startFailed")}</Alert>;
  }
}

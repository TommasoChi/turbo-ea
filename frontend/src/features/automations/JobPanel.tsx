/**
 * What a test run or Run now shows once it has been asked for: why it did not start, how far it is, then
 * counts in plain words and, for a test run, what would happen card by card. Everything comes from codes the
 * server sends; nothing on screen is a code, an id or a key.
 */
import { Link as RouterLink } from "react-router";
import { useTranslation } from "react-i18next";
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
import { actionText, countsSentence, referenceOf, type JobMode } from "./jobWords";
import type { StartState } from "./useStartedJob";

function ProblemList({ problems }: { problems: AutomationProblem[] }) {
  const { t } = useTranslation("automations");
  return (
    <Box component="ul" sx={{ m: 0, pl: 2.5 }}>
      {problems.map((p) => (
        <li key={`${p.code}:${p.path}`}>
          {t(`problems.${p.code}`, { max: p.params?.max as number | undefined, defaultValue: t("problems.unknown") })}
        </li>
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
  const reference = referenceOf(action);
  return (
    <Typography variant="body2" color={action.status === "failed" ? "error" : "text.primary"}>
      {actionText(t, labels, formatDate, action)}{" "}
      {action.refs.map((r, i) => (
        <span key={`${r.id}:${r.name}`}>
          {i > 0 && ", "}
          <CardLink id={r.id} name={r.name} />
        </span>
      ))}
      {reference && ` (${reference})`}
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
      <Typography variant="h6" component="p">
        {countsSentence(t, result, mode)}
      </Typography>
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

/** A job being followed: progress while it runs, the result when it is done. */
function FollowedJob({ jobId, mode, labels }: { jobId: string; mode: JobMode; labels?: SummaryLabels }) {
  const { t } = useTranslation("automations");
  const { job, lost, failed } = useJob(jobId);
  if (lost) return <Alert severity="info">{t("job.lost")}</Alert>;
  if (failed) return <Alert severity="error">{t("job.pollFailed")}</Alert>;
  if (job?.state === "failed") return <Alert severity="error">{t("job.failedRun")}</Alert>;
  if (job?.state === "done" && job.result) return <Finished result={job.result} mode={mode} labels={labels} />;
  const { scanned = 0, total = 0 } = job?.progress ?? {};
  return (
    <Box>
      <LinearProgress
        variant={total > 0 ? "determinate" : "indeterminate"}
        value={total > 0 ? Math.round((scanned / total) * 100) : undefined}
        aria-label={t("job.progressLabel")}
      />
      <Typography variant="body2" color="text.secondary" sx={{ mt: 1 }}>
        {total > 0 ? t("job.progress", { scanned, count: total }) : t("job.looking")}
      </Typography>
    </Box>
  );
}

interface Props {
  state: StartState;
  mode: JobMode;
  /** Names for the card-by-card list of a test run; a Run now has no such list. */
  labels?: SummaryLabels;
  onFollow: (jobId: string) => void;
}

/** The body of a test run or Run now dialog, for whatever the request to start it answered. */
export default function JobPanel({ state, mode, labels, onFollow }: Props) {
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
      return <FollowedJob jobId={state.jobId} mode={mode} labels={labels} />;
    case "busy":
      return (
        <Alert severity="info" action={<Button color="inherit" onClick={() => onFollow(state.jobId)}>{t("job.follow")}</Button>}>
          {t(state.kind === "simulate" ? "job.busy.simulate" : state.kind === "run" ? "job.busy.run" : "job.busy.other")}
        </Alert>
      );
    case "refused":
      return (
        <Alert severity="warning">
          <Typography variant="body2" sx={{ mb: 0.5 }}>
            {t("job.refused")}
          </Typography>
          <ProblemList problems={state.problems} />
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

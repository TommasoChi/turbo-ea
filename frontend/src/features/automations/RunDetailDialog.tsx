import { Link as RouterLink } from "react-router";
import { useTranslation } from "react-i18next";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Link from "@mui/material/Link";
import Typography from "@mui/material/Typography";
import { OptionChip } from "@/components/OptionChip";
import { useDateFormat } from "@/hooks/useDateFormat";
import type { ReactNode } from "react";
import type { AutomationRun } from "@/types";
import ActionLine, { CardLink } from "./ActionLine";
import { OUTCOME_COLORS, outcomeWord, resultsPath, runActions, sentSummary, surveyRef, triggerWord } from "./runWords";
import type { SummaryLabels } from "./summary";

interface Props {
  run: AutomationRun;
  /** The names of the run's card type, for the action lines. */
  labels: SummaryLabels;
  canSurveys?: boolean;
  onClose: () => void;
}

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <Box>
      <Typography variant="caption" color="text.secondary" component="div">
        {label}
      </Typography>
      <Typography variant="body2" component="div">
        {children}
      </Typography>
    </Box>
  );
}

/** What a run is about: a card, or for a survey row the survey, which links to its results and never to a card. */
function Subject({ run, results }: { run: AutomationRun; results: (text: string) => ReactNode }) {
  if (!run.subject_id || !run.subject_name) return "–";
  return surveyRef(run).about ? results(run.subject_name) : <CardLink id={run.subject_id} name={run.subject_name} />;
}

/** One run: who and what started it, how it ended, and each action in words. */
export default function RunDetailDialog({ run, labels, canSurveys, onClose }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  const { formatDateTime } = useDateFormat();
  const actions = runActions(run);
  const sent = sentSummary(t, run);
  const survey = surveyRef(run);
  const results = (text: string) =>
    canSurveys && survey.id ? (
      <Link component={RouterLink} to={resultsPath(survey.id)} underline="hover">
        {text}
      </Link>
    ) : (
      text
    );
  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth disableRestoreFocus aria-labelledby="run-detail-title">
      <DialogTitle id="run-detail-title">{t("runDetail.title")}</DialogTitle>
      <DialogContent>
        <Box sx={{ display: "grid", gridTemplateColumns: "repeat(2, minmax(0, 1fr))", gap: 2, mb: 2 }}>
          <Fact label={t("activity.col.rule")}>{run.rule_name}</Fact>
          <Fact label={t("activity.col.card")}>
            <Subject run={run} results={results} />
          </Fact>
          <Fact label={t("activity.col.trigger")}>{triggerWord(t, run.trigger_kind)}</Fact>
          <Fact label={t("activity.col.state")}>
            <OptionChip
              option={{ key: run.state, label: outcomeWord(t, run.state), color: OUTCOME_COLORS[run.state] }}
            />
          </Fact>
          <Fact label={t("activity.col.started")}>{formatDateTime(run.started_at)}</Fact>
          <Fact label={t("runDetail.finished")}>{run.finished_at ? formatDateTime(run.finished_at) : "–"}</Fact>
        </Box>
        <Typography variant="subtitle2" component="h3" sx={{ mb: 1 }}>
          {t("runDetail.actions")}
        </Typography>
        {actions.length ? (
          <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none", display: "flex", flexDirection: "column", gap: 0.75 }}>
            {actions.map((a, i) => (
              <li key={`${a.kind}:${i}`}>
                <ActionLine action={a} labels={labels} />
              </li>
            ))}
          </Box>
        ) : (
          <Typography variant="body2" color="text.secondary">
            {!sent ? t("runDetail.none") : survey.about ? sent : results(sent)}
          </Typography>
        )}
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("common:actions.close")}</Button>
      </DialogActions>
    </Dialog>
  );
}

import { useEffect, useRef } from "react";
import { useTranslation } from "react-i18next";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import Typography from "@mui/material/Typography";
import type { AutomationRuleDraft } from "@/types";
import { startDraftTestRun, startTestRun } from "./api";
import JobPanel from "./JobPanel";
import { toPayload } from "./ruleModel";
import type { SummaryLabels } from "./summary";
import { useStartedJob } from "./useStartedJob";

interface Props {
  draft: AutomationRuleDraft;
  /** The saved rule the draft belongs to; none for a rule never saved. */
  ruleId?: string;
  /** The draft differs from what is saved (or nothing is saved): test the draft, not the stored rule. */
  useDraft: boolean;
  labels: SummaryLabels;
  onClose: () => void;
}

/** Starts a test run as soon as it opens and shows what the rule would do. Nothing is written. */
export default function TestRunDialog({ draft, ruleId, useDraft, labels, onClose }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  const { state, begin, follow } = useStartedJob(() =>
    ruleId && !useDraft ? startTestRun(ruleId) : startDraftTestRun(toPayload(draft), ruleId),
  );
  // Once per opening, also under React's double-run of effects in development: a second start would be refused as busy.
  const started = useRef(false);
  useEffect(() => {
    if (started.current) return;
    started.current = true;
    void begin();
  }, [begin]);

  return (
    <Dialog open onClose={onClose} maxWidth="sm" fullWidth disableRestoreFocus>
      <DialogTitle>{t("automations:testRun.title")}</DialogTitle>
      <DialogContent>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
          {t("automations:testRun.intro")}
        </Typography>
        <JobPanel state={state} mode="test" labels={labels} onFollow={follow} />
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("common:actions.close")}</Button>
      </DialogActions>
    </Dialog>
  );
}

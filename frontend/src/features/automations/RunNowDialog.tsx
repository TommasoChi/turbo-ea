import { useState } from "react";
import { Link as RouterLink } from "react-router";
import { useTranslation } from "react-i18next";
import Button from "@mui/material/Button";
import Checkbox from "@mui/material/Checkbox";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import FormControlLabel from "@mui/material/FormControlLabel";
import { startRun } from "./api";
import JobPanel from "./JobPanel";
import { useStartedJob } from "./useStartedJob";

interface Props {
  ruleId: string;
  ruleName: string;
  onClose: () => void;
}

/** Says what Run now will do, asks whether to include cards the rule already acted on, then follows the run. */
export default function RunNowDialog({ ruleId, ruleName, onClose }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  const [again, setAgain] = useState(false);
  const { state, begin, follow } = useStartedJob(() => startRun(ruleId, again));
  const asked = state.phase !== "idle";

  return (
    <Dialog open onClose={onClose} maxWidth="xs" fullWidth disableRestoreFocus>
      <DialogTitle>{t("automations:run.title")}</DialogTitle>
      <DialogContent>
        {asked ? (
          <JobPanel state={state} mode="run" onFollow={follow} />
        ) : (
          <>
            <DialogContentText>{t("automations:run.body", { name: ruleName })}</DialogContentText>
            <FormControlLabel
              control={<Checkbox checked={again} onChange={(e) => setAgain(e.target.checked)} />}
              label={t("automations:run.include")}
            />
          </>
        )}
      </DialogContent>
      <DialogActions>
        {state.phase === "started" && (
          <Button component={RouterLink} to={`/admin/automations/activity?rule=${ruleId}`}>
            {t("automations:run.activity")}
          </Button>
        )}
        <Button onClick={onClose}>{t(asked ? "common:actions.close" : "common:actions.cancel")}</Button>
        {!asked && (
          <Button variant="contained" onClick={() => void begin()}>
            {t("automations:run.confirm")}
          </Button>
        )}
      </DialogActions>
    </Dialog>
  );
}

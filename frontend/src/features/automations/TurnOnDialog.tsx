import { useTranslation } from "react-i18next";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";

interface Props {
  open: boolean;
  onClose: () => void;
  onTest: () => void;
  onTurnOn: () => void;
}

/** Offered before a rule goes live: a test run first, or on right away. */
export default function TurnOnDialog({ open, onClose, onTest, onTurnOn }: Props) {
  const { t } = useTranslation(["automations", "common"]);
  return (
    <Dialog open={open} onClose={onClose} maxWidth="xs" fullWidth disableRestoreFocus>
      <DialogTitle>{t("automations:turnOn.title")}</DialogTitle>
      <DialogContent>
        <DialogContentText>{t("automations:turnOn.body")}</DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>{t("common:actions.cancel")}</Button>
        <Button onClick={onTurnOn}>{t("automations:turnOn.now")}</Button>
        <Button variant="contained" onClick={onTest}>
          {t("automations:turnOn.test")}
        </Button>
      </DialogActions>
    </Dialog>
  );
}

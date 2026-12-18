import { useTranslation } from "react-i18next";
import Typography from "@mui/material/Typography";

/** The run log; its body comes with the Activity task. */
export default function ActivityPage() {
  const { t } = useTranslation("automations");
  return <Typography variant="h6">{t("tabs.activity")}</Typography>;
}

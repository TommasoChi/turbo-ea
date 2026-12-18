import { useTranslation } from "react-i18next";
import Typography from "@mui/material/Typography";

/** The Automations settings form; its body comes with the Settings task. */
export default function SettingsPage() {
  const { t } = useTranslation("automations");
  return <Typography variant="h6">{t("tabs.settings")}</Typography>;
}

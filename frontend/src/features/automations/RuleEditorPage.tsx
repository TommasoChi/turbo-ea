import { useTranslation } from "react-i18next";
import Typography from "@mui/material/Typography";

/**
 * The rule editor; its body comes with the editor task.
 * Contract with the Rules list: `?test=1` on the URL means "open the rule and start a test run at once".
 */
export default function RuleEditorPage() {
  const { t } = useTranslation("automations");
  return <Typography variant="h5">{t("editor.title")}</Typography>;
}

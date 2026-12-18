import { useTranslation } from "react-i18next";
import Typography from "@mui/material/Typography";

/** The rule editor; its body comes with the editor task. */
export default function RuleEditorPage() {
  const { t } = useTranslation("automations");
  return <Typography variant="h5">{t("editor.title")}</Typography>;
}

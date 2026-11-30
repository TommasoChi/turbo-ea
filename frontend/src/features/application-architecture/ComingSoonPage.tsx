/** Placeholder using the navigation label and a translated availability message. */
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";

interface Props {
  /** A `nav` namespace key — the same label the menu entry shows. */
  titleKey: string;
  bodyKey?: string;
}

export default function ComingSoonPage({ titleKey, bodyKey = "comingSoon.body" }: Props) {
  const { t } = useTranslation("nav");

  return (
    <Box sx={{ maxWidth: 600, mx: "auto", textAlign: "center", py: 8 }}>
      <Typography variant="h5" fontWeight={600} gutterBottom>
        {t(titleKey)}
      </Typography>
      <Chip label={t("comingSoon.badge")} color="default" size="small" sx={{ mb: 2 }} />
      <Typography color="text.secondary">{t(bodyKey)}</Typography>
    </Box>
  );
}

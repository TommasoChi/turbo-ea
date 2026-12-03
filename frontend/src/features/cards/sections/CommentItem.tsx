import type { ReactNode } from "react";
import Box from "@mui/material/Box";
import MuiCard from "@mui/material/Card";
import CardContent from "@mui/material/CardContent";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import LinkifiedText from "@/components/LinkifiedText";
import OriginChip from "@/components/OriginChip";
import { useDateFormat } from "@/hooks/useDateFormat";
import type { Comment as CommentType } from "@/types";

/**
 * One comment as the Comments tab draws it; the card page's latest-comments group reuses it.
 * `actions` sit at the end of the header row, `children` under the text (the tab's delete
 * control and its confirmation).
 */
export default function CommentItem({
  comment: c,
  actions,
  children,
}: {
  comment: CommentType;
  actions?: ReactNode;
  children?: ReactNode;
}) {
  const { t } = useTranslation("cards");
  const { formatDateTime } = useDateFormat();
  return (
    <MuiCard sx={{ mb: 1 }}>
      <CardContent sx={{ py: 1, "&:last-child": { pb: 1 } }}>
        <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 0.5 }}>
          <Typography variant="subtitle2">{c.user_display_name || t("stakeholders.user")}</Typography>
          <OriginChip origin={c.created_via} />
          <Typography variant="caption" color="text.secondary">
            {c.created_at ? formatDateTime(c.created_at) : ""}
          </Typography>
          {actions}
        </Box>
        <Typography variant="body2" sx={{ whiteSpace: "pre-wrap" }}>
          <LinkifiedText text={c.content} />
        </Typography>
        {children}
      </CardContent>
    </MuiCard>
  );
}

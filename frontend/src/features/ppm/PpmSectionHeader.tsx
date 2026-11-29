import type { ReactNode } from "react";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";

interface Props {
  title: string;
  action?: ReactNode;
  titleId?: string;
  /** Draw it like an attribute group header (subtitle2, underlined) for a group of a card section. */
  group?: boolean;
}

/** The heading row of an Overview/card-page section: title left, optional action right. */
export default function PpmSectionHeader({ title, action, titleId, group }: Props) {
  return (
    <Stack
      direction="row"
      alignItems="center"
      justifyContent="space-between"
      sx={group ? { borderBottom: 1, borderColor: "divider", pb: 0.5, mb: 1 } : { mb: 1 }}
    >
      <Typography
        variant={group ? "subtitle2" : "subtitle1"}
        sx={{ fontWeight: 600, color: group ? "text.secondary" : undefined }}
        id={titleId}
      >
        {title}
      </Typography>
      {action}
    </Stack>
  );
}

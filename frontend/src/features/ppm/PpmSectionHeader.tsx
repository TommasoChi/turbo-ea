import type { ReactNode } from "react";
import Stack from "@mui/material/Stack";
import Typography from "@mui/material/Typography";
import { GROUP_HEADER_SX, GROUP_TITLE_SX } from "@/features/cards/sections/groupHeaderStyle";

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
      sx={group ? GROUP_HEADER_SX : { mb: 1 }}
    >
      <Typography
        variant={group ? "subtitle2" : "subtitle1"}
        sx={group ? GROUP_TITLE_SX : { fontWeight: 600 }}
        id={titleId}
      >
        {title}
      </Typography>
      {action}
    </Stack>
  );
}

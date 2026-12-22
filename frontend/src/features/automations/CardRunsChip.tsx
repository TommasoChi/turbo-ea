import Chip from "@mui/material/Chip";
import Tooltip from "@mui/material/Tooltip";
import { useTranslation } from "react-i18next";
import { Link } from "react-router";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useDateFormat } from "@/hooks/useDateFormat";
import type { AutomationCardRuns } from "@/types";
import { cardRunsPath } from "./api";
import Glyph from "./Glyph";
import { OUTCOME_COLORS } from "./runWords";

const OUTCOME_ICONS: Record<string, string> = {
  done: "check_circle",
  failed: "error",
  running: "sync",
};

/** "3 automation runs" on a card header. Renders nothing without runs, so the
 *  header row's `&:empty` still hides it. Mount it keyed by card id. */
export default function CardRunsChip({
  cardId,
  updatedAt,
}: {
  cardId: string;
  updatedAt?: string;
}) {
  const { t } = useTranslation("automations");
  const { formatDateTime } = useDateFormat();
  const { data, error } = useApiQuery<AutomationCardRuns>(cardRunsPath(cardId), {
    refetchKey: updatedAt,
  });
  if (error || !data?.count) return null;
  const { count, last_state, last_rule_name: rule, last_started_at } = data;
  const color = OUTCOME_COLORS[last_state ?? ""];
  const when = last_started_at ? formatDateTime(last_started_at) : "";
  return (
    <Tooltip
      // Describes the link, so the count stays its accessible name.
      describeChild
      title={when && (rule ? t("chip.last", { rule, when }) : when)}
    >
      <Chip
        component={Link}
        to={`/admin/automations/activity?card=${cardId}`}
        clickable
        size="small"
        variant="outlined"
        icon={<Glyph icon={OUTCOME_ICONS[last_state ?? ""] ?? "bolt"} />}
        label={t("chip.runs", { count })}
        sx={{ borderColor: color, "& .MuiChip-icon": { color } }}
      />
    </Tooltip>
  );
}

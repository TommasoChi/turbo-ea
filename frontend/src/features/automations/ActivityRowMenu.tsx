import { useState } from "react";
import { useTranslation } from "react-i18next";
import IconButton from "@mui/material/IconButton";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import MaterialSymbol from "@/components/MaterialSymbol";
import type { AutomationRun } from "@/types";

interface Props {
  run: AutomationRun;
  onDetails: (run: AutomationRun) => void;
  onCard: (run: AutomationRun) => void;
  onRule: (run: AutomationRun) => void;
}

/** The row's actions, always visible as a button so they do not depend on a click on the row. */
export default function ActivityRowMenu({ run, onDetails, onCard, onRule }: Props) {
  const { t } = useTranslation("automations");
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const pick = (action: (run: AutomationRun) => void) => () => {
    setAnchor(null);
    action(run);
  };
  return (
    <>
      <IconButton size="small" aria-label={t("activity.rowMenu")} aria-haspopup="menu" onClick={(e) => setAnchor(e.currentTarget)}>
        <MaterialSymbol icon="more_vert" size={20} />
      </IconButton>
      <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
        <MenuItem onClick={pick(onDetails)}>{t("activity.menu.details")}</MenuItem>
        {run.subject_id && <MenuItem onClick={pick(onCard)}>{t("activity.menu.card")}</MenuItem>}
        <MenuItem onClick={pick(onRule)}>{t("activity.menu.rule")}</MenuItem>
      </Menu>
    </>
  );
}

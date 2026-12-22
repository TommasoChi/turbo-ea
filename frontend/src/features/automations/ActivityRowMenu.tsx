import { useState } from "react";
import { Link as RouterLink } from "react-router";
import { useTranslation } from "react-i18next";
import IconButton from "@mui/material/IconButton";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import MaterialSymbol from "@/components/MaterialSymbol";
import type { AutomationRun } from "@/types";
import { surveyRef } from "./runWords";

interface Props {
  run: AutomationRun;
  onDetails: (run: AutomationRun) => void;
}

/** The row's actions, always visible as a button so they do not depend on a click on the row. */
export default function ActivityRowMenu({ run, onDetails }: Props) {
  const { t } = useTranslation("automations");
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const close = () => setAnchor(null);
  return (
    <>
      <IconButton size="small" aria-label={t("activity.rowMenu")} aria-haspopup="menu" onClick={(e) => setAnchor(e.currentTarget)}>
        <MaterialSymbol icon="more_vert" size={20} />
      </IconButton>
      <Menu anchorEl={anchor} open={!!anchor} onClose={() => setAnchor(null)}>
        <MenuItem
          onClick={() => {
            close();
            onDetails(run);
          }}
        >
          {t("activity.menu.details")}
        </MenuItem>
        {run.subject_id && !surveyRef(run).about && (
          <MenuItem component={RouterLink} to={`/cards/${run.subject_id}`} onClick={close}>
            {t("activity.menu.card")}
          </MenuItem>
        )}
        <MenuItem component={RouterLink} to={`/admin/automations/rules/${run.rule_id}`} onClick={close}>
          {t("activity.menu.rule")}
        </MenuItem>
      </Menu>
    </>
  );
}

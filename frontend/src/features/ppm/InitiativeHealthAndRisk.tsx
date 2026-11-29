import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import { useState } from "react";
import { useTranslation } from "react-i18next";
import PpmHealthSummary from "./PpmHealthSummary";
import PpmRiskSummary from "./PpmRiskSummary";
import PpmSectionHeader from "./PpmSectionHeader";
import StatusReportDialog from "./StatusReportDialog";
import { usePpmLatestReport, usePpmRisks } from "./usePpmFinancials";

const GROUP_SX = { mb: 1.5, mt: 1 } as const;

/** The Initiative card page's Health Summary group, drawn inside the Cost & Timeline section. */
export function InitiativeHealthGroup({
  initiativeId,
  revision,
  canManage,
  onChanged,
}: {
  initiativeId: string;
  revision: number;
  /** ppm.manage with card edit: the Manage button exists only when true. */
  canManage?: boolean;
  /** A status report was saved: the caller bumps `revision`. */
  onChanged: () => void;
}) {
  const { t } = useTranslation("ppm");
  const [editing, setEditing] = useState(false);
  const { data: report, error } = usePpmLatestReport(initiativeId, revision);
  return (
    <Box sx={GROUP_SX}>
      {error ? (
        <>
          <PpmSectionHeader
            group
            title={t("healthSummary")}
            action={
              canManage && (
                <Button
                  size="small"
                  aria-label={t("manageSection", { section: t("healthSummary") })}
                  onClick={() => setEditing(true)}
                >
                  {t("manage")}
                </Button>
              )
            }
          />
          <Alert severity="error">{error.message || t("common:errors.generic")}</Alert>
        </>
      ) : (
        <PpmHealthSummary
          groupHeader
          report={report}
          costHealth={report?.cost_health}
          onManage={canManage ? () => setEditing(true) : undefined}
        />
      )}
      {editing && (
        <StatusReportDialog
          initiativeId={initiativeId}
          onClose={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            onChanged();
          }}
        />
      )}
    </Box>
  );
}

/** The Initiative card page's Risk Management group, drawn inside the Cost & Timeline section. */
export function InitiativeRiskGroup({
  initiativeId,
  revision,
  canManage,
  onManageRisks,
}: {
  initiativeId: string;
  revision: number;
  canManage?: boolean;
  onManageRisks: () => void;
}) {
  const { t } = useTranslation("ppm");
  const { data: risks, error } = usePpmRisks(initiativeId, revision);
  return (
    <Box sx={GROUP_SX}>
      {error ? (
        <>
          <PpmSectionHeader
            group
            title={t("riskManagement")}
            action={
              canManage && (
                <Button size="small" aria-label={t("riskSummaryManage")} onClick={onManageRisks}>
                  {t("manage")}
                </Button>
              )
            }
          />
          <Alert severity="error">{error.message || t("common:errors.generic")}</Alert>
        </>
      ) : (
        <PpmRiskSummary groupHeader risks={risks} onManage={canManage ? onManageRisks : undefined} />
      )}
    </Box>
  );
}

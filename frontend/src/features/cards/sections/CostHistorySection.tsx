import Alert from "@mui/material/Alert";
import Accordion from "@mui/material/Accordion";
import AccordionDetails from "@mui/material/AccordionDetails";
import AccordionSummary from "@mui/material/AccordionSummary";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import { useFieldLabel } from "@/hooks/useResolveLabel";
import type { FieldDef } from "@/types";
import { useApiQuery } from "@/hooks/useApiQuery";
import CostHistoryEditor, { type CostHistoryRow } from "./CostHistoryEditor";

interface Props {
  cardId: string;
  fields: FieldDef[];
  canEdit: boolean;
  refreshKey?: number;
}

/** Collapsed "History by fiscal year" for a card's hand-entered cost fields. */
export default function CostHistorySection({ cardId, fields, canEdit, refreshKey }: Props) {
  const { t } = useTranslation("cards");
  if (fields.length === 0) return null;
  return (
    <Accordion disableGutters variant="outlined" slotProps={{ transition: { unmountOnExit: true } }}>
      <AccordionSummary expandIcon={<MaterialSymbol icon="expand_more" size={20} />}>
        <Typography variant="body2" fontWeight={600}>
          {t("costHistory.title")}
        </Typography>
      </AccordionSummary>
      <AccordionDetails sx={{ display: "flex", flexDirection: "column", gap: 2 }}>
        <CostHistoryFields cardId={cardId} fields={fields} canEdit={canEdit} refreshKey={refreshKey} />
      </AccordionDetails>
    </Accordion>
  );
}

/** Mounted only while the accordion is open: one read of the history for every field. */
function CostHistoryFields({ cardId, fields, canEdit, refreshKey }: Props) {
  const { t } = useTranslation("cards");
  const fieldLabel = useFieldLabel();
  const { data, error, refetch } = useApiQuery<{ rows: CostHistoryRow[] }, CostHistoryRow[]>(
    `/cards/${cardId}/cost-history`,
    { refetchKey: refreshKey, select: (r) => r.rows ?? [] },
  );
  return (
    <>
      {error && <Alert severity="error">{t("costHistory.loadFailed")}</Alert>}
      {fields.map((f) => (
        <Box key={f.key}>
          <CostHistoryEditor
            cardId={cardId}
            fieldKey={f.key}
            fieldLabel={fieldLabel(f)}
            canEdit={canEdit}
            rows={data ?? []}
            onChanged={refetch}
          />
        </Box>
      ))}
    </>
  );
}

import { useState } from "react";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import TextField from "@mui/material/TextField";
import { useTranslation } from "react-i18next";
import MaterialSymbol from "@/components/MaterialSymbol";
import { api, apiErrorMessage } from "@/api/client";
import { useCurrency } from "@/hooks/useCurrency";
import { useTrackOwnCardWrite } from "@/features/cards/ownCardWrite";

export interface CostHistoryRow {
  fiscal_year: number;
  field_key: string;
  value: number;
}

interface CostHistoryEditorProps {
  cardId: string;
  fieldKey: string;
  fieldLabel: string;
  canEdit: boolean;
  /** The card's whole history, loaded once by the section; this field's rows are picked here. */
  rows: CostHistoryRow[];
  /** Called after a write, so the section re-reads the history. */
  onChanged: () => void;
}

/** One cost field's per-fiscal-year history (add/edit/delete). The current
 * year is synced automatically from the field, so this only deals with others. */
export default function CostHistoryEditor({
  cardId,
  fieldKey,
  fieldLabel,
  canEdit,
  rows,
  onChanged,
}: CostHistoryEditorProps) {
  const { t } = useTranslation("cards");
  const { fmt } = useCurrency();
  const trackOwnWrite = useTrackOwnCardWrite();
  const [newYear, setNewYear] = useState("");
  const [newValue, setNewValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const fieldRows = rows
    .filter((row) => row.field_key === fieldKey)
    .sort((a, b) => b.fiscal_year - a.fiscal_year);

  const write = async (op: () => Promise<unknown>) => {
    setError(null);
    try {
      await trackOwnWrite(op);
      onChanged();
    } catch (e) {
      setError(apiErrorMessage(e, t("costHistory.saveFailed")));
    }
  };

  const handleAdd = async () => {
    const fiscal_year = Number(newYear);
    const value = Number(newValue);
    if (!newYear || !newValue || !Number.isFinite(fiscal_year) || !Number.isFinite(value)) return;
    await write(async () => {
      await api.put(`/cards/${cardId}/cost-history`, { fiscal_year, field_key: fieldKey, value });
      setNewYear("");
      setNewValue("");
    });
  };

  return (
    <Box>
      {error && (
        <Alert severity="error" sx={{ mb: 1 }}>
          {error}
        </Alert>
      )}
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>{t("costHistory.fiscalYear")}</TableCell>
            <TableCell>{fieldLabel}</TableCell>
            {canEdit && <TableCell />}
          </TableRow>
        </TableHead>
        <TableBody>
          {fieldRows.map((row) => (
            <TableRow key={row.fiscal_year}>
              <TableCell>{row.fiscal_year}</TableCell>
              <TableCell>{fmt.format(row.value)}</TableCell>
              {canEdit && (
                <TableCell>
                  <IconButton
                    size="small"
                    aria-label={t("costHistory.delete", { year: row.fiscal_year })}
                    onClick={() =>
                      write(() => api.delete(`/cards/${cardId}/cost-history/${row.fiscal_year}/${fieldKey}`))
                    }
                  >
                    <MaterialSymbol icon="delete" size={18} />
                  </IconButton>
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
      {canEdit && (
        <Box sx={{ display: "flex", gap: 1, mt: 1, alignItems: "center" }}>
          <TextField
            size="small"
            type="number"
            label={t("costHistory.fiscalYear")}
            value={newYear}
            onChange={(e) => setNewYear(e.target.value)}
            sx={{ width: 120 }}
          />
          <TextField
            size="small"
            type="number"
            label={t("costHistory.value")}
            value={newValue}
            onChange={(e) => setNewValue(e.target.value)}
            slotProps={{ htmlInput: { min: 0 } }}
            sx={{ width: 140 }}
          />
          <Button size="small" variant="outlined" onClick={handleAdd}>
            {t("costHistory.add")}
          </Button>
        </Box>
      )}
    </Box>
  );
}

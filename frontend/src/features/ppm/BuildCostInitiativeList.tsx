import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Chip from "@mui/material/Chip";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router";
import { fetchCardsByIds } from "@/api/cardsByIds";
import { useCurrency } from "@/hooks/useCurrency";
import { useDateFormat } from "@/hooks/useDateFormat";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useFieldLabel } from "@/hooks/useResolveLabel";
import type { BuildCostInitiative, BuildCostRow, FieldDef } from "@/types";
import { type ChartSelection, initiativeFigures } from "./buildCostModel";

const INITIATIVE = "Initiative";

/** The Initiative attributes the list shows, in column order. */
const ATTRIBUTES = [
  { key: "projectID", date: false },
  { key: "startDate", date: true },
  { key: "endDate", date: true },
  { key: "actualStart", date: true },
  { key: "actualEnd", date: true },
] as const;

type Attributes = Record<string, unknown>;

interface Props {
  /** The initiatives of the report's scope and fiscal year. */
  initiatives: BuildCostInitiative[];
  rows: BuildCostRow[];
  /** Narrows the list to the initiatives behind a clicked chart element. */
  selection: ChartSelection | null;
  onClear: () => void;
}

export default function BuildCostInitiativeList({ initiatives, rows, selection, onClear }: Props) {
  const { t } = useTranslation("ppm");
  const titleId = useId();
  const { fmt } = useCurrency();
  const { formatDate } = useDateFormat();
  const { types } = useMetamodel();
  const fieldLabel = useFieldLabel();
  const [attributes, setAttributes] = useState<Map<string, Attributes>>(new Map());
  const [loadFailed, setLoadFailed] = useState(false);

  const idsKey = useMemo(
    () =>
      initiatives
        .map((i) => i.id)
        .sort()
        .join(","),
    [initiatives],
  );
  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      if (idsKey === "") return;
      try {
        const cards = await fetchCardsByIds(idsKey.split(","), { signal });
        if (!isCurrent()) return;
        setAttributes(new Map(cards.map((c) => [c.id, c.attributes ?? {}])));
        setLoadFailed(false);
      } catch {
        if (isCurrent()) setLoadFailed(true);
      }
    },
    [idsKey],
  );

  const defs = useMemo(() => {
    const all = new Map<string, FieldDef>(
      types
        .find((tp) => tp.key === INITIATIVE)
        ?.fields_schema.flatMap((s) => s.fields)
        .map((f): [string, FieldDef] => [f.key, f]),
    );
    return ATTRIBUTES.flatMap((a) => {
      const def = all.get(a.key);
      return def ? [{ ...a, label: fieldLabel(def) }] : [];
    });
  }, [types, fieldLabel]);

  const figures = useMemo(() => initiativeFigures(rows, initiatives), [rows, initiatives]);
  const shown = useMemo(
    () =>
      initiatives
        .filter((i) => selection === null || selection.ids.has(i.id))
        .sort((a, b) => a.name.localeCompare(b.name)),
    [initiatives, selection],
  );

  const attribute = (id: string, key: string, date: boolean) => {
    const value = attributes.get(id)?.[key];
    if (value === undefined || value === null || value === "") return "—";
    return date ? formatDate(String(value)) : String(value);
  };

  return (
    <Paper
      variant="outlined"
      component="section"
      aria-labelledby={titleId}
      sx={{ p: 2, mt: 2, minWidth: 0 }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 1, flexWrap: "wrap", mb: 1 }}>
        <Typography variant="subtitle2" id={titleId}>
          {t("buildCost.list.title")}
        </Typography>
        {selection && (
          <Chip
            size="small"
            label={t("buildCost.list.filteredBy", { label: selection.label })}
            onDelete={onClear}
          />
        )}
      </Box>
      {loadFailed && (
        <Alert severity="warning" sx={{ mb: 1 }}>
          {t("buildCost.list.loadError")}
        </Alert>
      )}
      {shown.length === 0 ? (
        <Typography color="text.secondary">{t("buildCost.list.empty")}</Typography>
      ) : (
        <TableContainer sx={{ maxHeight: 480 }}>
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>
                <TableCell>{t("buildCost.list.name")}</TableCell>
                {defs.map((d) => (
                  <TableCell key={d.key}>{d.label}</TableCell>
                ))}
                <TableCell align="right">{t("buildCost.charts.budget")}</TableCell>
                <TableCell align="right">{t("buildCost.charts.cost")}</TableCell>
                <TableCell align="right">{t("buildCost.charts.erp")}</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {shown.map((i) => {
                const f = figures.get(i.id);
                return (
                  <TableRow key={i.id} hover>
                    <TableCell>
                      <Link component={RouterLink} to={`/cards/${i.id}`} underline="hover">
                        {i.name}
                      </Link>
                    </TableCell>
                    {defs.map((d) => (
                      <TableCell key={d.key}>{attribute(i.id, d.key, d.date)}</TableCell>
                    ))}
                    <TableCell align="right">{fmt.format(f?.budget ?? 0)}</TableCell>
                    <TableCell align="right">{fmt.format(f?.cost ?? 0)}</TableCell>
                    <TableCell align="right">{fmt.format(f?.erp ?? 0)}</TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </TableContainer>
      )}
    </Paper>
  );
}

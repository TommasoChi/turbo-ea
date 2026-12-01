import Alert from "@mui/material/Alert";
import Link from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableContainer from "@mui/material/TableContainer";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { useId, useMemo } from "react";
import { useTranslation } from "react-i18next";
import { Link as RouterLink } from "react-router";
import {
  customSectionsOf,
  hiddenFieldKeys,
  makeSectionConfigReader,
} from "@/features/cards/sectionConfig";
import { FieldValue } from "@/features/cards/sections/cardDetailUtils";
import { useCurrency } from "@/hooks/useCurrency";
import { useDateFormat } from "@/hooks/useDateFormat";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useFieldLabel } from "@/hooks/useResolveLabel";
import type { BuildCostInitiative, FieldDef } from "@/types";
import { useInitiativeAttributes } from "./useInitiativeAttributes";

const INITIATIVE = "Initiative";
const PROJECT_ID = "projectID";
const EMPTY = "—";

interface Props {
  /** The initiatives of the report's scope and fiscal year. */
  initiatives: BuildCostInitiative[];
}

/** Every field of the Initiative card type, one column each, beside Name and ID. */
export default function BuildCostInitiativeTable({ initiatives }: Props) {
  const { t } = useTranslation("ppm");
  const titleId = useId();
  const { fmt } = useCurrency();
  const { formatDate } = useDateFormat();
  const { types } = useMetamodel();
  const fieldLabel = useFieldLabel();
  const { attributes, subtypes, loadFailed } = useInitiativeAttributes(initiatives);

  // Only what the card page would show: sections the layout hides and fields the subtype hides stay out.
  const initiativeType = types.find((tp) => tp.key === INITIATIVE);
  const fields = useMemo(() => {
    const customSections = customSectionsOf(initiativeType?.fields_schema);
    const sectionConfig = makeSectionConfigReader(initiativeType?.section_config, customSections);
    const shownSections = customSections.filter((_, index) => !sectionConfig.hidden(`custom:${index}`));
    const description = sectionConfig.hidden("description")
      ? []
      : (initiativeType?.fields_schema ?? []).filter((s) => s.section === "__description");
    return [...description, ...shownSections]
      .flatMap((s) => s.fields)
      .filter((f) => f.key !== PROJECT_ID)
      .filter((f) =>
        initiatives.some((i) => {
          const hidden = hiddenFieldKeys(initiativeType?.subtypes, subtypes.get(i.id), {}, []);
          return !hidden.has(f.key);
        }),
      );
  }, [initiativeType, initiatives, subtypes]);
  const isHidden = (id: string, field: FieldDef) =>
    hiddenFieldKeys(initiativeType?.subtypes, subtypes.get(id), {}, []).has(field.key);
  const shown = useMemo(
    () => [...initiatives].sort((a, b) => a.name.localeCompare(b.name)),
    [initiatives],
  );

  const cell = (id: string, field: FieldDef) => {
    if (isHidden(id, field)) return EMPTY;
    const value = attributes.get(id)?.[field.key];
    if (field.type === "date" && typeof value === "string" && value !== "")
      return formatDate(value);
    return <FieldValue field={field} value={value} currencyFmt={fmt} />;
  };

  return (
    <Paper
      variant="outlined"
      component="section"
      aria-labelledby={titleId}
      sx={{ p: 2, mt: 2, minWidth: 0 }}
    >
      <Typography variant="subtitle2" id={titleId} sx={{ mb: 1 }}>
        {t("buildCost.list.title")}
      </Typography>
      {loadFailed && (
        <Alert severity="warning" sx={{ mb: 1 }}>
          {t("buildCost.list.loadError")}
        </Alert>
      )}
      {shown.length === 0 ? (
        <Typography color="text.secondary">{t("buildCost.table.empty")}</Typography>
      ) : (
        <TableContainer sx={{ maxHeight: 600 }}>
          <Table size="small" stickyHeader>
            <TableHead>
              <TableRow>
                <TableCell>{t("buildCost.list.name")}</TableCell>
                <TableCell>{t("buildCost.table.id")}</TableCell>
                {fields.map((f) => (
                  <TableCell key={f.key}>{fieldLabel(f)}</TableCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {shown.map((i) => {
                const code = attributes.get(i.id)?.[PROJECT_ID];
                return (
                  <TableRow key={i.id} hover>
                    <TableCell>
                      <Link component={RouterLink} to={`/cards/${i.id}`} underline="hover">
                        {i.name}
                      </Link>
                    </TableCell>
                    <TableCell>{code ? String(code) : EMPTY}</TableCell>
                    {fields.map((f) => (
                      <TableCell key={f.key}>{cell(i.id, f)}</TableCell>
                    ))}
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

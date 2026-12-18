/** The columns of the run log. Each one shows words, never a code, and its filter and sort read the same words. */
import { useState } from "react";
import { useTranslation } from "react-i18next";
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import type { TFunction } from "i18next";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import MaterialSymbol from "@/components/MaterialSymbol";
import { OptionChip } from "@/components/OptionChip";
import type { AutomationRun } from "@/types";
import { CardLink } from "./ActionLine";
import { OUTCOME_COLORS, outcomeWord, runSummary, triggerWord } from "./runWords";
import type { SummaryLabels } from "./summary";

type T = TFunction<["automations", "common"]>;
type Def = ColDef<AutomationRun>;
type Cell = ICellRendererParams<AutomationRun>;

export interface ColumnContext {
  t: T;
  formatDate: (iso: string) => string;
  formatDateTime: (iso: string) => string;
  labelsOf: (run: AutomationRun) => SummaryLabels;
  canAudit: boolean;
  onDetails: (run: AutomationRun) => void;
  onCard: (run: AutomationRun) => void;
  onRule: (run: AutomationRun) => void;
  onAudit: (batchId: string) => void;
}

/** The row's actions, always visible as a button so they do not depend on a click on the row. */
function RowMenu({ run, c }: { run: AutomationRun; c: ColumnContext }) {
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
        <MenuItem onClick={pick(c.onDetails)}>{t("activity.menu.details")}</MenuItem>
        {run.subject_id && <MenuItem onClick={pick(c.onCard)}>{t("activity.menu.card")}</MenuItem>}
        <MenuItem onClick={pick(c.onRule)}>{t("activity.menu.rule")}</MenuItem>
      </Menu>
    </>
  );
}

const started = ({ t, formatDateTime }: ColumnContext): Def => ({
  colId: "started",
  headerName: t("activity.col.started"),
  field: "started_at",
  width: 190,
  valueFormatter: (p) => (p.value ? formatDateTime(p.value as string) : ""),
  // The shown text is a formatted date; the order is the instant.
  comparator: (a: string, b: string) => a.localeCompare(b),
});

const rule = ({ t }: ColumnContext): Def => ({
  colId: "rule",
  headerName: t("activity.col.rule"),
  field: "rule_name",
  flex: 1,
  minWidth: 160,
  valueFormatter: (p) => p.value ?? "",
});

const card = ({ t }: ColumnContext): Def => ({
  colId: "card",
  headerName: t("activity.col.card"),
  field: "subject_name",
  flex: 1,
  minWidth: 160,
  valueFormatter: (p) => (p.data?.subject_id ? (p.value ?? "") : ""),
  cellRenderer: ({ data }: Cell) => (data?.subject_id && data.subject_name ? <CardLink id={data.subject_id} name={data.subject_name} /> : null),
});

const trigger = ({ t }: ColumnContext): Def => ({
  colId: "trigger",
  headerName: t("activity.col.trigger"),
  field: "trigger_kind",
  width: 170,
  valueFormatter: (p) => (p.value ? triggerWord(t, p.value as string) : ""),
});

const state = ({ t }: ColumnContext): Def => ({
  colId: "state",
  headerName: t("activity.col.state"),
  field: "state",
  width: 130,
  valueFormatter: (p) => (p.value ? outcomeWord(t, p.value as string) : ""),
  cellRenderer: ({ value }: Cell) =>
    value ? <OptionChip option={{ key: value, label: outcomeWord(t, value), color: OUTCOME_COLORS[value] }} /> : null,
});

const summary = ({ t, formatDate, labelsOf }: ColumnContext): Def => ({
  colId: "summary",
  headerName: t("activity.col.summary"),
  field: "summary",
  flex: 2,
  minWidth: 260,
  valueFormatter: (p) => (p.data ? runSummary(t, labelsOf(p.data), formatDate, p.data) : ""),
});

const audit = ({ t, onAudit }: ColumnContext): Def => ({
  colId: "audit",
  headerName: t("activity.col.audit"),
  field: "batch_id",
  width: 130,
  valueFormatter: (p) => (p.value ? t("activity.auditLink") : ""),
  cellRenderer: ({ data }: Cell) =>
    data?.batch_id ? (
      <Button size="small" onClick={() => onAudit(data.batch_id as string)}>
        {t("activity.auditLink")}
      </Button>
    ) : null,
});

const menu = (c: ColumnContext): Def => ({
  colId: "menu",
  headerName: "",
  width: 64,
  sortable: false,
  filter: false,
  resizable: false,
  cellRenderer: ({ data }: Cell) => (data ? <RowMenu run={data} c={c} /> : null),
});

/** Every column the reader may see: the Audit Log link only for a holder of `admin.events`. */
export const buildColumns = (c: ColumnContext): Def[] => [
  started(c),
  rule(c),
  card(c),
  trigger(c),
  state(c),
  summary(c),
  ...(c.canAudit ? [audit(c)] : []),
  menu(c),
];

/** The columns the grid knows, for the saved freeze and order to be checked against. */
export const COLUMN_IDS = ["started", "rule", "card", "trigger", "state", "summary", "audit", "menu"];

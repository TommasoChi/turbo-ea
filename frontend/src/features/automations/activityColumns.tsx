/** The columns of the run log. Each one shows words, never a code, and its filter and sort read the same words. */
import type { ColDef, ICellRendererParams } from "ag-grid-community";
import type { TFunction } from "i18next";
import { Link as RouterLink } from "react-router";
import Button from "@mui/material/Button";
import Link from "@mui/material/Link";
import { OptionChip } from "@/components/OptionChip";
import type { AutomationRun } from "@/types";
import { CardLink } from "./ActionLine";
import ActivityRowMenu from "./ActivityRowMenu";
import { OUTCOME_COLORS, outcomeWord, resultsPath, runSummary, surveyRef, triggerWord } from "./runWords";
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
  /** Holds `surveys.manage`: a survey row links to its results. */
  canSurveys: boolean;
  onDetails: (run: AutomationRun) => void;
  onAudit: (batchId: string) => void;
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

const resultsLink = (surveyId: string, text: string) => (
  <Link component={RouterLink} to={resultsPath(surveyId)} underline="hover">
    {text}
  </Link>
);

const card = ({ t, canSurveys }: ColumnContext): Def => ({
  colId: "card",
  headerName: t("activity.col.card"),
  field: "subject_name",
  flex: 1,
  minWidth: 160,
  valueFormatter: (p) => (p.data?.subject_id ? (p.value ?? "") : ""),
  cellRenderer: ({ data }: Cell) => {
    if (!data?.subject_id || !data.subject_name) return null;
    if (!surveyRef(data).about) return <CardLink id={data.subject_id} name={data.subject_name} />;
    return canSurveys ? resultsLink(data.subject_id, data.subject_name) : data.subject_name;
  },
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

const summary = ({ t, formatDate, labelsOf, canSurveys }: ColumnContext): Def => ({
  colId: "summary",
  headerName: t("activity.col.summary"),
  field: "summary",
  flex: 2,
  minWidth: 260,
  valueFormatter: (p) => (p.data ? runSummary(t, labelsOf(p.data), formatDate, p.data) : ""),
  cellRenderer: ({ data }: Cell) => {
    if (!data) return null;
    const words = runSummary(t, labelsOf(data), formatDate, data);
    const survey = surveyRef(data);
    // A row about a survey links from its name; only a sent survey's own row links from here.
    return canSurveys && !survey.about && survey.id ? resultsLink(survey.id, words) : words;
  },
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
  cellRenderer: ({ data }: Cell) => (data ? <ActivityRowMenu run={data} onDetails={c.onDetails} /> : null),
});

/** The columns in grid order; the ids the saved freeze and order are checked against are its keys. */
const BUILDERS = { started, rule, card, trigger, state, summary, audit, menu };
export const columnIds = (): string[] => Object.keys(BUILDERS);

/** Every column the reader may see: the Audit Log link only for a holder of `admin.events`. */
export const buildColumns = (c: ColumnContext): Def[] =>
  Object.entries(BUILDERS)
    .filter(([id]) => id !== "audit" || c.canAudit)
    .map(([, build]) => build(c));

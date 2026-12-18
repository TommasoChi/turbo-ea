import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { useTranslation } from "react-i18next";
import { AgGridReact } from "ag-grid-react";
import type { ColDef } from "ag-grid-community";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import Snackbar from "@mui/material/Snackbar";
import Typography from "@mui/material/Typography";
import { api } from "@/api/client";
import { hasPermission } from "@/components/RequirePermission";
import { displayColumns } from "@/components/grid/displayColumns";
import { useColumnFreeze } from "@/components/grid/useColumnFreeze";
import { useColumnOrder } from "@/components/grid/useColumnOrder";
import AuditLogBatchDrawer from "@/features/admin/AuditLogBatchDrawer";
import type { AuditBatch } from "@/features/admin/AuditLogTypes";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useDateFormat } from "@/hooks/useDateFormat";
import { useIsRtl } from "@/hooks/useIsRtl";
import { useThemeMode } from "@/hooks/useThemeMode";
import { gridThemeDark, gridThemeLight } from "@/lib/agGridSetup";
import type { AutomationConditionGroup, AutomationRule, AutomationRun } from "@/types";
import ActivityFilters, { type FilterKey, type RunFilterValues } from "./ActivityFilters";
import { buildColumns, COLUMN_IDS } from "./activityColumns";
import { batchPath, RUNS_PAGE, rulesPath, runsPath } from "./api";
import RunDetailDialog from "./RunDetailDialog";
import { RUN_STATES } from "./runWords";
import { useSentenceLabels, useSentenceNames } from "./useSentenceNames";

const PREFS_KEY = "turboea.automations.activity.prefs";
const NO_CONDITIONS: AutomationConditionGroup = { mode: "all", members: [] };

interface Prefs {
  frozen: string[];
  order: string[];
}

const known = (v: unknown): string[] =>
  Array.isArray(v) ? v.filter((id): id is string => typeof id === "string" && COLUMN_IDS.includes(id)) : [];

function loadPrefs(): Prefs {
  try {
    const parsed = JSON.parse(localStorage.getItem(PREFS_KEY) ?? "null") as Partial<Prefs> | null;
    return { frozen: known(parsed?.frozen), order: known(parsed?.order) };
  } catch {
    return { frozen: [], order: [] };
  }
}

/** The filters live in the address, so a reload, the back button and a shared link keep them. */
function useRunFilters() {
  const [params, setParams] = useSearchParams();
  const asked = params.get("state") ?? "";
  const values: RunFilterValues = {
    rule: params.get("rule") ?? "",
    state: (RUN_STATES as readonly string[]).includes(asked) ? asked : "",
    card: params.get("card") ?? "",
  };
  const set = (key: FilterKey, value: string) =>
    setParams(
      (p) => {
        if (value) p.set(key, value);
        else p.delete(key);
        return p;
      },
      { replace: true },
    );
  return { values, set };
}

interface GridProps {
  runs: AutomationRun[];
  loading: boolean;
  columns: ColDef<AutomationRun>[];
}

/** The grid, with the column freeze and order the reader chose kept in this browser. */
function RunsGrid({ runs, loading, columns }: GridProps) {
  const { t, i18n } = useTranslation("automations");
  const { mode } = useThemeMode();
  const isRtl = useIsRtl();
  const gridRef = useRef<AgGridReact<AutomationRun> | null>(null);
  const initial = useMemo(loadPrefs, []);
  const [frozen, setFrozen] = useState(initial.frozen);
  const [order, setOrder] = useState(initial.order);
  const columnFreeze = useColumnFreeze<AutomationRun>(gridRef, { frozen, onFrozenChange: setFrozen });
  const columnOrder = useColumnOrder<AutomationRun>(gridRef, { order, onOrderChange: setOrder });
  useEffect(() => {
    try {
      localStorage.setItem(PREFS_KEY, JSON.stringify({ frozen, order }));
    } catch {
      // Storage may be full or disabled: the preference is only lost.
    }
  }, [frozen, order]);
  const handleDragStopped = useCallback(() => {
    columnOrder.syncFromGrid();
    columnFreeze.syncFrozenFromGrid();
  }, [columnOrder, columnFreeze]);
  const defaultColDef = useMemo<ColDef>(
    () => ({ sortable: true, filter: true, resizable: true, headerComponentParams: columnFreeze.headerComponentParams }),
    [columnFreeze.headerComponentParams],
  );
  const columnDefs = useMemo(
    () => columnOrder.applyOrder(columnFreeze.applyFrozen(displayColumns(columns, { locale: i18n.language }))),
    [columns, columnFreeze, columnOrder, i18n.language],
  );
  return (
    <>
      <Box ref={columnFreeze.containerRef} sx={{ height: "calc(100vh - 380px)", minHeight: 320, width: "100%", ...columnFreeze.sx }}>
        <AgGridReact<AutomationRun>
          theme={mode === "dark" ? gridThemeDark : gridThemeLight}
          key={isRtl ? "rtl" : "ltr"}
          enableRtl={isRtl}
          ref={gridRef}
          rowData={runs}
          columnDefs={columnDefs}
          defaultColDef={defaultColDef}
          loading={loading}
          animateRows
          getRowId={(p) => p.data.id}
          onDragStopped={handleDragStopped}
        />
      </Box>
      {runs.length >= RUNS_PAGE && (
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 1 }}>
          {t("activity.latest", { limit: RUNS_PAGE })}
        </Typography>
      )}
    </>
  );
}

interface BodyProps {
  query: ReturnType<typeof useApiQuery<AutomationRun[]>>;
  runs: AutomationRun[];
  /** Whether a filter is on, so an empty answer says "no match" rather than "nothing yet". */
  filtered: boolean;
  columns: ColDef<AutomationRun>[];
}

/** What the log shows: the load error, a spinner on the first load, an empty state, or the grid. */
function RunsBody({ query, runs, filtered, columns }: BodyProps) {
  const { t } = useTranslation(["automations", "common"]);
  if (query.error) {
    return (
      <Alert severity="error" action={<Button onClick={query.refetch}>{t("list.tryAgain")}</Button>}>
        {t("activity.loadFailed")}
      </Alert>
    );
  }
  if (!query.data) {
    return (
      <Box sx={{ display: "flex", justifyContent: "center", py: 6 }}>
        <CircularProgress aria-label={t("common:labels.loading")} />
      </Box>
    );
  }
  if (!runs.length && !query.loading) {
    return (
      <Typography color="text.secondary" sx={{ py: 4 }}>
        {filtered ? t("activity.noMatch") : t("activity.empty")}
      </Typography>
    );
  }
  return <RunsGrid runs={runs} loading={query.loading} columns={columns} />;
}

/** The run log: what every rule did to which card, newest first, filtered by rule, outcome and card in the address. */
export default function ActivityPage() {
  const { t } = useTranslation(["automations", "common"]);
  const navigate = useNavigate();
  const { user } = useAuthContext();
  const { formatDate, formatDateTime } = useDateFormat();
  const { values, set } = useRunFilters();

  const runsQuery = useApiQuery<AutomationRun[]>(runsPath(values));
  const rulesQuery = useApiQuery<AutomationRule[]>(rulesPath);
  const runs = useMemo(() => runsQuery.data ?? [], [runsQuery.data]);
  const rules = useMemo(() => rulesQuery.data ?? [], [rulesQuery.data]);

  const { labelsFor } = useSentenceLabels();
  const { vocabularies } = useSentenceNames(
    useMemo(
      () =>
        runs
          .filter((r) => r.subject_type)
          .map((r) => ({ subject_type: r.subject_type as string, conditions: NO_CONDITIONS, actions: [] })),
      [runs],
    ),
  );
  const labelsOf = useCallback(
    (run: AutomationRun) =>
      labelsFor(run.subject_type ?? "", vocabularies[run.subject_type ?? ""], { tagNames: {}, userNames: {}, cardNames: {} }),
    [labelsFor, vocabularies],
  );

  const [detail, setDetail] = useState<AutomationRun | null>(null);
  const [batch, setBatch] = useState<AuditBatch | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const openBatch = useCallback(
    async (id: string) => {
      try {
        setBatch(await api.get<AuditBatch>(batchPath(id)));
      } catch {
        setNotice(t("activity.auditGone"));
      }
    },
    [t],
  );

  const columns = useMemo(
    () =>
      buildColumns({
        t,
        formatDate,
        formatDateTime,
        labelsOf,
        canAudit: hasPermission(user?.permissions, "admin.events"),
        onDetails: setDetail,
        onCard: (run) => navigate(`/cards/${run.subject_id}`),
        onRule: (run) => navigate(`/admin/automations/rules/${run.rule_id}`),
        onAudit: openBatch,
      }),
    [t, formatDate, formatDateTime, labelsOf, user?.permissions, navigate, openBatch],
  );

  return (
    <Box>
      <ActivityFilters
        values={values}
        rules={rules}
        cardName={runs.find((r) => r.subject_id === values.card)?.subject_name ?? undefined}
        onChange={set}
      />
      <RunsBody
        query={runsQuery}
        runs={runs}
        filtered={!!(values.rule || values.state || values.card)}
        columns={columns}
      />
      {detail && <RunDetailDialog run={detail} labels={labelsOf(detail)} onClose={() => setDetail(null)} />}
      <AuditLogBatchDrawer batch={batch} open={!!batch} onClose={() => setBatch(null)} onRolledBack={runsQuery.refetch} />
      {notice && (
        <Snackbar open autoHideDuration={6000} onClose={() => setNotice(null)}>
          <Alert severity="info" onClose={() => setNotice(null)}>
            {notice}
          </Alert>
        </Snackbar>
      )}
    </Box>
  );
}

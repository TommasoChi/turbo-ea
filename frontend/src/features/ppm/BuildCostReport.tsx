import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import Button from "@mui/material/Button";
import CircularProgress from "@mui/material/CircularProgress";
import LinearProgress from "@mui/material/LinearProgress";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { useEffect, useMemo, useState } from "react";
import { useSearchParams } from "react-router";
import { useTranslation } from "react-i18next";
import CardScopeFilter from "@/components/CardScopeFilter";
import FiscalYearTimeTravel from "@/components/FiscalYearTimeTravel";
import CardFilterSection from "@/features/reports/CardFilterSection";
import {
  type CardFilterValue,
  EMPTY_CARD_FILTERS,
  restoreCardFilters,
} from "@/features/reports/cardFilters";
import { costCardFiltersParam } from "@/features/reports/costCardFilters";
import ReportShell from "@/features/reports/ReportShell";
import SaveReportDialog from "@/features/reports/SaveReportDialog";
import { useCardFilterOptions } from "@/features/reports/useCardFilterOptions";
import {
  INITIATIVE_SCOPE_SOURCE,
  initiativeScopeSource,
  useCostReportScope,
} from "@/features/reports/useCostReportScope";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useCurrency } from "@/hooks/useCurrency";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useTypeLabel } from "@/hooks/useResolveLabel";
import { useSavedReport } from "@/hooks/useSavedReport";
import { useThumbnailCapture } from "@/hooks/useThumbnailCapture";
import { costFiscalYearName } from "@/lib/fiscalYear";
import { RAG_COLORS } from "@/theme/tokens";
import type { PpmGroupOption } from "@/types";
import BuildCostCharts from "./BuildCostCharts";
import BuildCostRadar from "./BuildCostRadar";
import BuildCostTiles from "./BuildCostTiles";
import { buildCostTotals, inScope, undatedTotal } from "./buildCostModel";
import type { PpmFilterData } from "./ppmBoardFilters";
import { DEFAULT_RADAR_STATE, type RadarState, restoreRadarState } from "./radarState";
import { useBuildCostData } from "./useBuildCostData";

const INITIATIVE = "Initiative";
const INITIATIVE_TYPES = [INITIATIVE];
const NO_RELATION_TYPES: NonNullable<PpmFilterData["relation_types"]> = [];
const NO_GROUPABLE: PpmFilterData["groupable_types"] = {};

type View = "chart" | "radar";

export default function BuildCostReport() {
  const { t } = useTranslation(["ppm", "reports", "common"]);
  const { types } = useMetamodel();
  const typeLabel = useTypeLabel();
  const { fmt } = useCurrency();
  const saved = useSavedReport("build-cost");
  const hasSavedReportId = useSearchParams()[0].has("saved_report_id");
  const { chartRef, thumbnail, captureAndSave } = useThumbnailCapture(() =>
    saved.setSaveDialogOpen(true),
  );
  const scope = useCostReportScope(INITIATIVE_TYPES, INITIATIVE_SCOPE_SOURCE);
  const { scopeIds, effectiveScopeIds, restore: restoreScope } = scope;

  const [view, setView] = useState<View>("chart");
  const [radar, setRadar] = useState<RadarState>(DEFAULT_RADAR_STATE);
  const [radarEpoch, setRadarEpoch] = useState(0);
  const [groupBy, setGroupBy] = useState<string | null>(null);
  const [fiscalYear, setFiscalYear] = useState<number | null>(null);
  // A saved year waits here until the first answer names the current year it is judged against.
  const [pendingYear, setPendingYear] = useState<number | null>(null);
  const [cardFilters, setCardFilters] = useState<CardFilterValue>(EMPTY_CARD_FILTERS);
  const [filtersCollapsed, setFiltersCollapsed] = useState(true);
  // False until the saved config had its say: a request before it would be for the defaults.
  const [restored, setRestored] = useState(false);
  // Latched: a path that returns to null would clear the payload and refetch on every re-open.
  const [filtersRequested, setFiltersRequested] = useState(false);

  const groupOptionsQuery = useApiQuery<PpmGroupOption[]>("/reports/ppm/group-options");
  const groupOptions = groupOptionsQuery.data;
  const offeredGroups = useMemo(
    () =>
      (groupOptions ?? []).map((o) => ({
        value: o.type_key,
        label:
          typeLabel(
            types.find((tp) => tp.key === o.type_key) ?? {
              key: o.type_key,
              label: o.type_label,
              translations: o.translations,
            },
          ) || o.type_label,
      })),
    [groupOptions, types, typeLabel],
  );
  const effectiveGroupBy =
    groupBy !== null && offeredGroups.some((o) => o.value === groupBy) ? groupBy : null;
  useEffect(() => {
    if (groupOptions && groupBy !== null && effectiveGroupBy === null) setGroupBy(null);
  }, [groupOptions, groupBy, effectiveGroupBy]);

  const cardFiltersParam = useMemo(
    () => costCardFiltersParam({ [INITIATIVE]: cardFilters }, INITIATIVE_TYPES),
    [cardFilters],
  );
  const { data, servedGroupBy, loading, error, retry } = useBuildCostData({
    fiscalYear,
    groupBy: effectiveGroupBy,
    cardFilters: cardFiltersParam,
    // A saved Group by is judged against the offered groups: asking first would load the report twice.
    hold:
      !restored ||
      (groupBy !== null && groupOptions === undefined && groupOptionsQuery.error === null),
  });

  useEffect(() => {
    if (pendingYear === null || !data) return;
    if (pendingYear !== data.current_fiscal_year && data.years.includes(pendingYear))
      setFiscalYear(pendingYear);
    setPendingYear(null);
  }, [pendingYear, data]);

  useEffect(() => {
    const cfg = saved.consumeConfig();
    // A linked report that has not arrived yet answers null too; a failed fetch must not hold forever.
    if (cfg || !hasSavedReportId || saved.loadFailed) setRestored(true);
    if (!cfg) return;
    setView(cfg.view === "radar" ? "radar" : "chart");
    setRadar(restoreRadarState(cfg.radar));
    setRadarEpoch((n) => n + 1);
    if (typeof cfg.groupBy === "string") setGroupBy(cfg.groupBy);
    if (typeof cfg.fiscalYear === "number") setPendingYear(cfg.fiscalYear);
    if (cfg.cardFilters && typeof cfg.cardFilters === "object" && !Array.isArray(cfg.cardFilters))
      setCardFilters(restoreCardFilters(cfg.cardFilters as Record<string, unknown>));
    if (typeof cfg.filtersCollapsed === "boolean") setFiltersCollapsed(cfg.filtersCollapsed);
    if (Array.isArray(cfg.scopeIds))
      restoreScope(cfg.scopeIds.filter((v): v is string => typeof v === "string"));
  }, [saved.loadedConfig, saved.loadFailed, restoreScope]); // eslint-disable-line react-hooks/exhaustive-deps

  const getConfig = () => ({
    view,
    radar,
    scopeIds: scope.loading || scope.error ? scopeIds : effectiveScopeIds,
    groupBy,
    fiscalYear: pendingYear ?? fiscalYear,
    cardFilters,
    filtersCollapsed,
  });
  useEffect(() => {
    saved.persistConfig(getConfig());
  }, [view, radar, scopeIds, effectiveScopeIds, scope.loading, scope.error, groupBy, fiscalYear, pendingYear, cardFilters, filtersCollapsed]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleReset = () => {
    saved.resetAll();
    setView("chart");
    setRadar(DEFAULT_RADAR_STATE);
    setGroupBy(null);
    setFiscalYear(null);
    setPendingYear(null);
    setCardFilters(EMPTY_CARD_FILTERS);
    setFiltersCollapsed(true);
    scope.clear();
  };

  const filterQuery = useApiQuery<PpmFilterData>(
    filtersRequested || !filtersCollapsed ? "/reports/ppm/filter-data" : null,
  );
  const filterData = filterQuery.data;
  const { relationOptions, relSubtypes, facetFields } = useCardFilterOptions({
    cardTypeKey: INITIATIVE,
    relationTypes: filterData?.relation_types ?? NO_RELATION_TYPES,
    groupableTypes: filterData?.groupable_types ?? NO_GROUPABLE,
    includeDescendants: cardFilters.includeDescendants,
  });
  const initiativeLabel = typeLabel(types.find((tp) => tp.key === INITIATIVE));

  const scoped = useMemo(() => (data ? inScope(data, scope.closure) : null), [data, scope.closure]);

  const totals = useMemo(
    () => (scoped ? buildCostTotals(scoped.rows, scoped.initiatives) : null),
    [scoped],
  );

  const printParams = [
    ...(data
      ? [
          {
            label: t("reports:cost.fiscalYear"),
            value: costFiscalYearName(data.fiscal_year, data.current_fiscal_year),
          },
        ]
      : []),
    ...(effectiveScopeIds.length > 0
      ? [
          {
            label: t("reports:common.scope"),
            value: t("buildCost.toolbar.scopeCount", { count: effectiveScopeIds.length }),
          },
        ]
      : []),
    ...(servedGroupBy && view !== "radar"
      ? [
          {
            label: t("buildCost.toolbar.groupBy"),
            value: offeredGroups.find((o) => o.value === servedGroupBy)?.label ?? servedGroupBy,
          },
        ]
      : []),
  ];

  const failed = scope.error || error;
  const body = (() => {
    if (failed)
      return (
        <Alert
          severity="error"
          action={
            <Button color="inherit" size="small" onClick={scope.error ? scope.retry : retry}>
              {t("common:actions.retry")}
            </Button>
          }
        >
          {scope.error ? t("buildCost.scopeLoadError") : t("buildCost.loadError")}
        </Alert>
      );
    if (!data || !scoped || !totals)
      return (
        <Box sx={{ display: "flex", justifyContent: "center", alignItems: "center", gap: 2, py: 8 }}>
          <CircularProgress />
          {scope.loading && (
            <Button onClick={scope.clear}>{t("common:cardScope.clearAll")}</Button>
          )}
        </Box>
      );
    if (scoped.allInitiatives.length === 0)
      return (
        <Typography color="text.secondary" sx={{ py: 8, textAlign: "center" }}>
          {t("buildCost.empty")}
        </Typography>
      );
    const undated = undatedTotal(scoped.allInitiatives);
    const notes = [
      t("buildCost.notes.parentOwnLines"),
      undated > 0 && t("buildCost.notes.undated", { amount: fmt.format(undated) }),
      data.fiscal_year === data.current_fiscal_year + 1 && t("buildCost.notes.forecast"),
      data.narrowed_by_child_provider && t("buildCost.notes.childProvider"),
    ].filter((n): n is string => Boolean(n));
    return (
      <>
        <BuildCostTiles totals={totals} initiatives={scoped.allInitiatives} />
        <Box sx={{ my: 2 }}>
          {notes.map((note) => (
            <Typography key={note} variant="body2" color="text.secondary">
              {note}
            </Typography>
          ))}
        </Box>
        {view === "radar" ? (
          <BuildCostRadar key={radarEpoch} data={data} scoped={scoped} state={radar} onStateChange={setRadar} />
        ) : (
          <BuildCostCharts
            rows={scoped.rows}
            initiatives={scoped.initiatives}
            totals={totals}
            grouped={servedGroupBy !== null}
            startMonth={data.fiscal_year_start}
          />
        )}
      </>
    );
  })();

  return (
    <ReportShell
      title={t("buildCost.title")}
      icon="payments"
      iconColor={RAG_COLORS.green}
      hasTableToggle={false}
      view={view}
      onViewChange={setView}
      extraViews={[{ value: "radar", icon: "radar", label: t("buildCost.radar.viewLabel") }]}
      chartRef={chartRef}
      onSaveReport={captureAndSave}
      saveDisabled={scope.loading}
      savedReportName={saved.savedReportName ?? undefined}
      onResetSavedReport={saved.resetSavedReport}
      onReset={handleReset}
      printParams={printParams}
      toolbar={
        <>
          <CardScopeFilter
            types={INITIATIVE_TYPES}
            value={effectiveScopeIds}
            onChange={scope.setScopeIds}
            labelAll={t("buildCost.toolbar.scopeAll")}
            labelCount={(count) => t("buildCost.toolbar.scopeCount", { count })}
            dialogTitle={t("buildCost.toolbar.scopeDialogTitle")}
            helperText={t("buildCost.toolbar.scopeHelper")}
            tooltip={t("buildCost.toolbar.scopeTooltip")}
            searchSource={initiativeScopeSource}
          />
          <Tooltip title={view === "radar" ? t("buildCost.radar.groupByIgnored") : ""}>
            <span>
              <TextField
                select
                size="small"
                label={t("buildCost.toolbar.groupBy")}
                value={effectiveGroupBy ?? ""}
                onChange={(e) => setGroupBy(e.target.value || null)}
                disabled={view === "radar"}
                sx={{ minWidth: 150 }}
              >
                <MenuItem value="">{t("buildCost.toolbar.groupByNone")}</MenuItem>
                {offeredGroups.map((o) => (
                  <MenuItem key={o.value} value={o.value}>
                    {o.label}
                  </MenuItem>
                ))}
              </TextField>
            </span>
          </Tooltip>
          <CardFilterSection
            label={
              initiativeLabel
                ? t("reports:portfolio.typeFilters", { type: initiativeLabel })
                : t("reports:common.filters")
            }
            collapsed={filtersCollapsed && filterQuery.error === null}
            onToggle={() => {
              setFiltersCollapsed((v) => !v);
              setFiltersRequested(true);
            }}
            value={cardFilters}
            onChange={setCardFilters}
            relationOptions={relationOptions}
            tagGroups={[]}
            subtypeOptions={[]}
            fields={facetFields}
            relSubtypes={relSubtypes}
            onClearAll={() =>
              setCardFilters((prev) => ({
                ...EMPTY_CARD_FILTERS,
                includeDescendants: prev.includeDescendants,
              }))
            }
            disabledReason={
              filterQuery.error
                ? t("filtersLoadFailed")
                : filterData
                  ? undefined
                  : t("common:labels.loading")
            }
          />
        </>
      }
    >
      {data && (
        <Box sx={{ "@media print": { display: "none" } }}>
          <FiscalYearTimeTravel
            years={data.years}
            currentFy={data.current_fiscal_year}
            value={fiscalYear ?? data.current_fiscal_year}
            onChange={(fy) => setFiscalYear(fy === data.current_fiscal_year ? null : fy)}
            servedYear={data.fiscal_year}
          />
        </Box>
      )}
      {(loading || scope.loading) && data && !failed && <LinearProgress />}
      {scope.loading && data && !failed && (
        <Button onClick={scope.clear}>{t("common:cardScope.clearAll")}</Button>
      )}
      <Box
        aria-busy={scope.loading}
        sx={(theme) => ({ opacity: scope.loading ? theme.palette.action.disabledOpacity : 1 })}
      >
        {body}
      </Box>
      <SaveReportDialog
        open={saved.saveDialogOpen}
        onClose={() => saved.setSaveDialogOpen(false)}
        reportType="build-cost"
        config={getConfig()}
        thumbnail={thumbnail}
      />
    </ReportShell>
  );
}

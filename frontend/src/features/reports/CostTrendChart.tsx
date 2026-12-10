import { useMemo, useState } from "react";
import Box from "@mui/material/Box";
import EChart from "@/components/charts/EChart";
import { useEChartsTheme } from "@/components/charts/echartsTheme";
import { api } from "@/api/client";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { useCurrency } from "@/hooks/useCurrency";
import { costFiscalYearName } from "@/lib/fiscalYear";
import { buildCostTrendOption, type CostTrendRow } from "./costTrendOption";
import { costTrendValues, type TrendSankey, type TrendSelection } from "./costTrendRows";

/** Stacked history of the cost field's components (the keys of its calculation), one bar per year. */
export default function CostTrendChart({
  typeParam,
  components,
  labelOf,
  colorOf,
  years,
  currentFiscalYear,
  groupBy,
  cardFilters,
  selection,
  scopeIds,
  refreshVersion,
  getReport = api.get,
}: {
  typeParam: string;
  components: string[];
  /** A component's display label; the key itself when omitted. */
  labelOf?: (component: string) => string;
  /** A component's colour; by position when omitted. */
  colorOf?: (component: string) => string;
  years: number[];
  currentFiscalYear: number;
  /** Sent as `group_by` so group members can be told apart. */
  groupBy?: string;
  /** The `card_filters` query value of the report's field and relation filters. */
  cardFilters?: string;
  selection?: TrendSelection;
  /** Cards in scope; null/undefined = all. */
  scopeIds?: Set<string> | null;
  refreshVersion?: number;
  getReport?: typeof api.get;
}) {
  // One Sankey answer per year, with the grouping it was asked under (the answers' shape depends on it);
  // components, selection and scope derive the rows locally, without a refetch.
  const [fetched, setFetched] = useState<{
    byProvider: boolean;
    years: { fiscalYear: number; sankey: TrendSankey }[];
  }>({ byProvider: false, years: [] });
  const chrome = useEChartsTheme();
  const { fmt } = useCurrency();

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      const results = await Promise.all(
        years.map(async (year) => {
          const params = new URLSearchParams({ type: typeParam, cost_field: "costTotalAnnual" });
          if (year !== currentFiscalYear) params.set("fiscal_year", String(year));
          if (cardFilters) params.set("card_filters", cardFilters);
          if (groupBy) params.set("group_by", groupBy);
          const sankey = await getReport<TrendSankey>(`/reports/cost-sankey?${params}`, { signal });
          return { fiscalYear: year, sankey };
        }),
      );
      if (isCurrent()) setFetched({ byProvider: groupBy === "provider", years: results });
    },
    [typeParam, years, currentFiscalYear, groupBy, cardFilters, refreshVersion, getReport],
  );

  const rows = useMemo<CostTrendRow[]>(
    () =>
      fetched.years.map(({ fiscalYear, sankey }) => ({
        fiscalYear,
        ...costTrendValues(sankey, components, { byProvider: fetched.byProvider, selection, scopeIds }),
      })),
    [fetched, components, selection, scopeIds],
  );

  const option = useMemo(
    () =>
      buildCostTrendOption(rows, components, {
        chrome,
        isRtl: chrome.isRtl,
        format: (v) => fmt.format(v),
        yearLabel: (year) => costFiscalYearName(year, currentFiscalYear),
        componentLabel: labelOf,
        colorOf,
      }),
    [rows, components, chrome, fmt, currentFiscalYear, labelOf, colorOf],
  );

  return (
    <Box data-testid="cost-trend-chart">
      <EChart option={option} style={{ height: 300 }} ariaLabel={components.map((c) => labelOf?.(c) ?? c).join(", ")} />
    </Box>
  );
}

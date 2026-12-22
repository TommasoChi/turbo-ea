/**
 * The generic chart widget. It draws either a `DashboardQuery` aggregated by
 * the backend (`GET /dashboards/query`, or `/dashboards/kpi-history` for a
 * KPI's line) or one series of a module's shared report (`config.source`,
 * read through the dashboard's shared sources). Labels and colours are
 * resolved here from the metamodel, the module vocabularies and the tokens;
 * the option itself is built by the pure `buildOption`. A click on a mark
 * drills to the card, inventory or report behind it when `drill` is on.
 *
 * A sankey names each side through its own end of the relation type — the
 * two ends are different types whose fields may share a key.
 * A map reads cards by place (`GET /dashboards/places`) on the bundled world
 * outline and drills to the card a dot holds when it holds one.
 */
import { useCallback, useMemo, type ReactNode } from "react";
import { useTranslation } from "react-i18next";
import { useNavigate } from "react-router";
import Alert from "@mui/material/Alert";
import Box from "@mui/material/Box";
import LinearProgress from "@mui/material/LinearProgress";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { EChartsCoreOption } from "echarts/core";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useComplianceRegulations } from "@/hooks/useComplianceRegulations";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useFieldLabel, useTypeLabel } from "@/hooks/useResolveLabel";
import { fiscalYearLabel } from "@/lib/fiscalYear";
import type { DashboardKeyRow, DashboardQuery, DashboardQueryRow } from "@/types";
import EChart, { type EChartClickParams } from "@/components/charts/EChart";
import { useWorldMap } from "@/components/charts/worldMap";
import {
  buildOption,
  type BubbleMeasures,
  type MapLabels,
  drawnKind,
  isCellRow,
  defaultValueFormatter,
  foldGrid,
  foldModeOf,
  foldRows,
  hasDrawableRows,
  orderRows,
  OTHER_KEY,
} from "../charts/buildOption";
import { calendarMonthName, calendarWeekdayName, dimensionResolver, sideTypes, type ResolverDeps } from "../charts/dimensions";
import { useEChartsTheme } from "@/components/charts/echartsTheme";
import { useDashboardSource } from "../DashboardSources";
import { drillUrl } from "../dashboardQuery";
import { problemOfError, queryErrorMessage } from "../queryProblems";
import {
  PART_TO_WHOLE,
  PERCENT_SERIES,
  hasSecondDimension,
  chartPath,
  isPercentMeasure,
  normalizeChartResult,
  normalizePlacesResult,
  readChartConfig,
  type ChartConfig,
} from "./chartConfig";
import { extractSeries, seriesLabelKey, sourceSeriesResolver } from "./sourceSeries";
import { useConfigLabels } from "../customize/sections/useConfigLabels";
import { widgetTitle, type WidgetProps } from "./widgetMeta";

export default function ChartWidget({ widget }: WidgetProps) {
  const { t } = useTranslation("common");
  const config = useMemo(() => readChartConfig(widget.config), [widget.config]);
  if (widget.map_unavailable) return <Alert severity="info" variant="outlined">{t("dashboard.chart.mapUnavailable")}</Alert>;
  if (config.chart === "calendar") return <CalendarChart key={chartPath(config)} widget={widget} config={config} />;
  if (config.source === "compliance_overview") return <ComplianceSourceChart widget={widget} config={config} />;
  if (config.source) return <SourceChart widget={widget} config={config} />;
  if (config.chart === "bubble") return <BubbleChart key={chartPath(config)} widget={widget} config={config} />;
  if (config.chart === "map") return <MapChart key={chartPath(config)} widget={widget} config={config} />;
  return <QueryChart widget={widget} config={config} />;
}

interface ChartProps extends WidgetProps {
  config: ChartConfig;
}

/** The labels and colours every resolver needs. */
function useResolverDeps(cardLabels?: Record<string, string>): ResolverDeps {
  const { t, i18n } = useTranslation("common");
  const theme = useEChartsTheme();
  const { types } = useMetamodel();
  const typeLabel = useTypeLabel();
  const inlineLabel = useFieldLabel();
  return useMemo(
    () => ({ types, t, locale: i18n.language, typeLabel, inlineLabel, categorical: theme.categorical, cardLabels }),
    [types, t, i18n.language, typeLabel, inlineLabel, theme.categorical, cardLabels],
  );
}

// A part-to-whole chart without colours of its own folds past the palette.
function categoryLimit(chart: ChartConfig["chart"], max: number | undefined, colorByCategory: boolean, paletteSize: number) {
  return max ?? (PART_TO_WHOLE.includes(chart) && !colorByCategory ? paletteSize : undefined);
}

const percentFormatter = (v: number) => `${defaultValueFormatter(v)}%`;

/**
 * What a gauge reads against: a rate on 0–100 in `%`, or a count / sum
 * against its target ("of N"), with its bands and reading direction. Empty
 * for other kinds except percentage radars.
 */
function useScaleContext(config: ChartConfig) {
  const { t } = useTranslation("common");
  const { types } = useMetamodel();
  return useMemo(() => {
    if (config.chart !== "gauge" && config.chart !== "radar") return {};
    const percent = isPercentMeasure(config, types);
    const rate = percent ? { unit: "%", valueFormatter: percentFormatter } : {};
    if (config.chart === "radar") return rate;
    return {
      ...rate,
      thresholds: config.thresholds,
      goodDirection: config.goodDirection,
      targetLabel:
        !percent && config.max !== undefined
          ? t("dashboard.config.ofTarget", { target: defaultValueFormatter(config.max) })
          : undefined,
    };
  }, [config, types, t]);
}

/** Loading, error and empty states around the chart, and the caption under it. */
function ChartBody({
  option,
  onClick,
  title,
  loading,
  error,
  drawable,
  emptyText,
  caption,
  footer,
}: {
  option: EChartsCoreOption;
  onClick?: (params: EChartClickParams) => void;
  title: string;
  loading: boolean;
  error: string | null;
  drawable: boolean;
  emptyText: string;
  caption?: string | null;
  /** Shown under the caption, and under the empty text too: what the chart could not draw. */
  footer?: ReactNode;
}) {
  if (error) {
    return (
      <Alert severity="error" variant="outlined" sx={{ py: 0 }}>
        {error}
      </Alert>
    );
  }
  if (loading) return <LinearProgress sx={{ my: 2 }} />;
  if (!drawable) {
    return (
      <>
        <Typography variant="body2" color="text.secondary">
          {emptyText}
        </Typography>
        {footer}
      </>
    );
  }
  return (
    <Box sx={{ flex: 1, minHeight: 0, height: "100%", display: "flex", flexDirection: "column" }}>
      <Box sx={{ flex: 1, minHeight: 0 }}>
        <EChart option={option} onClick={onClick} ariaLabel={title} />
      </Box>
      {caption && (
        <Typography variant="caption" color="text.secondary" data-testid="chart-caption" sx={{ display: "block", mt: 0.5 }}>
          {caption}
        </Typography>
      )}
      {footer}
    </Box>
  );
}

function QueryChart({ widget, config }: ChartProps) {
  const { t } = useTranslation("common");
  const navigate = useNavigate();
  const theme = useEChartsTheme();
  const { relationTypes } = useMetamodel();
  const title = widgetTitle(widget, t);
  const query = config.query;
  const isSankey = config.chart === "sankey";

  const { data: raw, loading, error } = useApiQuery<unknown>(chartPath(config));
  const result = useMemo(() => normalizeChartResult(raw, config), [raw, config]);
  const deps = useResolverDeps(result?.labels);

  // A sankey's sides are the relation type's two ends, each grouped by its
  // own dimension (`type` when none is set).
  const sides = useMemo(
    () => sideTypes(isSankey ? relationTypes.find((rt) => rt.key === query.relation_type) : null),
    [isSankey, relationTypes, query.relation_type],
  );
  const dimension = result?.dimension ?? (isSankey ? "type" : null);
  const dimension2 = result?.dimension2 ?? (isSankey ? "type" : null);
  const dim = useMemo(
    () => dimensionResolver(dimension, query, deps, isSankey ? sides.source : undefined),
    [dimension, query, deps, isSankey, sides.source],
  );
  const dim2 = useMemo(
    () => dimensionResolver(dimension2, query, deps, isSankey ? sides.target : undefined),
    [dimension2, query, deps, isSankey, sides.target],
  );

  const rows = useMemo<DashboardQueryRow[]>(() => {
    if (!result) return [];
    if (config.chart === "gauge") return [{ key: "total", value: result.total }];
    if (isSankey || config.chart === "heatmap") return result.rows;
    if (hasSecondDimension(config.chart) && result.rows.some(isCellRow)) {
      return foldGrid(result.rows.filter(isCellRow), config.max, foldModeOf(query.metric));
    }
    const keyed = result.rows.filter((r): r is DashboardKeyRow => "key" in r);
    const max = categoryLimit(config.chart, config.max, dim.colorByCategory, theme.categorical.length);
    return orderRows(result.dimension, keyed, max, foldModeOf(query.metric));
  }, [result, config.chart, config.max, isSankey, dim.colorByCategory, theme.categorical.length, query.metric]);

  const metric = query.metric ?? "count";
  // Even when drawn as bars, a radar has no drill target.
  const drillable = config.drill && !["gauge", "heatmap", "radar"].includes(config.chart);
  const scale = useScaleContext(config);

  const kind = useMemo(() => drawnKind(config.chart, rows), [config.chart, rows]);
  const option = useMemo(
    () =>
      buildOption(kind, rows, {
        labels: dim.label,
        labels2: dim2.label,
        colors: dim.color,
        colors2: dim2.color,
        colorByCategory: dim.colorByCategory,
        theme,
        isRtl: theme.isRtl,
        max: config.max,
        seriesName: metric === "count" ? t("labels.cards") : t(`dashboard.query.metric.${metric}`),
        valueFormatter: metric === "share" ? percentFormatter : undefined,
        cursor: drillable ? "pointer" : "default",
        showValues: config.showValues,
        ...scale,
      }),
    [kind, config.max, config.showValues, rows, dim, dim2, theme, metric, t, drillable, scale],
  );

  const handleClick = useCallback(
    (params: EChartClickParams) => {
      if (!drillable) return;
      const data = params.data as { key?: unknown; side?: unknown } | undefined;
      const key = data?.key;
      if (typeof key !== "string" || key === OTHER_KEY) return;
      let url: string | null;
      if (isSankey) {
        // Only a node drills (a flow joins two cards, not one); each side
        // reads its own dimension inside its own card type.
        if (data?.side !== "source" && data?.side !== "target") return;
        const source = data.side === "source";
        const sideQuery: DashboardQuery = { ...query, card_type: source ? sides.source : sides.target };
        url = drillUrl(source ? dimension : dimension2, key, sideQuery);
      } else {
        url = drillUrl(result?.dimension, key, query);
      }
      if (url) void navigate(url);
    },
    [drillable, isSankey, query, sides, dimension, dimension2, result?.dimension, navigate],
  );

  const fiscalLine =
    result?.fiscalYear != null
      ? t("dashboard.config.fiscalYear", {
          year: fiscalYearLabel(result.fiscalYear, result.fiscalYearStart ?? 1, t),
        })
      : null;
  // A card-keyed result keeps its largest cards: the rest are merged into
  // Other for a count or sum, and dropped for an average or share.
  const folded = result?.folded;
  const foldLine = folded
    ? t(metric === "avg" || metric === "share" ? "dashboard.chart.foldedDropped" : "dashboard.chart.folded", {
        count: folded.cards,
        top: folded.top,
      })
    : null;
  const caption = [fiscalLine, foldLine].filter(Boolean).join(" · ") || null;

  return (
    <ChartBody
      option={option}
      onClick={handleClick}
      title={title}
      loading={loading && !raw}
      error={error && !raw ? queryErrorMessage(error, t) : null}
      drawable={hasDrawableRows(kind, rows)}
      emptyText={result?.dimension === "type" ? t("dashboard.noCardsYet") : t("emptyStates.noData")}
      caption={caption}
    />
  );
}

function ComplianceSourceChart(props: ChartProps) {
  const { t } = useTranslation("admin");
  const { byKey } = useComplianceRegulations();
  // The admin-managed label first, then the built-in one, then the key —
  // the compliance scanner's own resolution.
  const regulationLabel = useCallback(
    (key: string) => byKey[key]?.label ?? t(`compliance_regulation_${key}`, { defaultValue: key }),
    [byKey, t],
  );
  return <SourceChart {...props} regulationLabel={regulationLabel} />;
}

function SourceChart({
  widget,
  config,
  regulationLabel,
}: ChartProps & { regulationLabel?: (key: string) => string }) {
  const { t } = useTranslation("common");
  const theme = useEChartsTheme();
  const title = widgetTitle(widget, t);
  const source = config.source!;
  const series = config.series ?? "";
  const { data, loading, error } = useDashboardSource(source);
  const deps = useResolverDeps();
  const scale = useScaleContext(config);
  const resolver = useMemo(
    () => sourceSeriesResolver(source, series, { ...deps, regulationLabel }),
    [source, series, deps, regulationLabel],
  );

  const rows = useMemo<DashboardQueryRow[]>(() => {
    const extracted = extractSeries(source, series, data);
    if (!extracted) return [];
    if (extracted.shape === "single") return [{ key: series, value: extracted.value }];
    const max = categoryLimit(config.chart, config.max, resolver.colorByCategory, theme.categorical.length);
    return foldRows(extracted.rows, max, PERCENT_SERIES.has(series) ? "drop" : "sum");
  }, [source, series, data, config.max, config.chart, resolver.colorByCategory, theme.categorical.length]);

  const kind = useMemo(() => drawnKind(config.chart, rows), [config.chart, rows]);
  const option = useMemo(
    () =>
      buildOption(kind, rows, {
        labels: resolver.label,
        colors: resolver.color,
        colorByCategory: resolver.colorByCategory,
        theme,
        isRtl: theme.isRtl,
        max: config.max,
        seriesName: t(seriesLabelKey(source, series)),
        showValues: config.showValues,
        ...scale,
      }),
    [kind, config.max, config.showValues, rows, resolver, theme, t, source, series, scale],
  );

  return (
    <ChartBody
      option={option}
      title={title}
      loading={loading && !data}
      error={error && !data ? queryErrorMessage(error, t) : null}
      drawable={hasDrawableRows(kind, rows)}
      emptyText={t("emptyStates.noData")}
    />
  );
}

function CalendarChart({ widget, config }: ChartProps) {
  const { t, i18n } = useTranslation("common");
  const theme = useEChartsTheme();
  const { data: raw, loading, error } = useApiQuery<unknown>(chartPath(config));
  const result = useMemo(() => normalizeChartResult(raw, config), [raw, config]);
  const deps = useResolverDeps();
  const dates = useMemo(() => dimensionResolver("date", {}, deps), [deps]);
  const rows = useMemo(() => orderRows("date", (result?.rows ?? []).filter((r): r is DashboardKeyRow => "key" in r)), [result]);
  const option = useMemo(() => buildOption("calendar", rows, {
    labels: dates.label,
    theme,
    isRtl: theme.isRtl,
    monthName: (m) => calendarMonthName(i18n.language, m),
    weekdayName: (d) => calendarWeekdayName(i18n.language, d),
    seriesName: t("labels.cards"),
  }), [rows, dates, theme, i18n.language, t]);
  return <ChartBody
    option={option}
    title={widgetTitle(widget, t)}
    loading={loading}
    error={error ? queryErrorMessage(error, t) : null}
    drawable={hasDrawableRows("calendar", rows)}
    emptyText={t("emptyStates.noData")}
    caption={result ? t("dashboard.chart.calendarTotal", { count: result.total }) : null}
  />;
}

function BubbleChart({ widget, config }: ChartProps) {
  const { t } = useTranslation("common");
  const navigate = useNavigate();
  const theme = useEChartsTheme();
  const { types } = useMetamodel();
  const labels = useConfigLabels();
  const title = widgetTitle(widget, t);
  const query = config.query;

  const { data: raw, loading, error } = useApiQuery<unknown>(chartPath(config));
  const result = useMemo(() => normalizeChartResult(raw, config), [raw, config]);
  const deps = useResolverDeps(result?.labels);
  const cards = useMemo(() => dimensionResolver("card", query, deps), [query, deps]);
  const colour = useMemo(
    () => dimensionResolver(result?.dimension2 ?? null, query, deps),
    [result?.dimension2, query, deps],
  );

  const measures = useMemo<BubbleMeasures>(() => {
    const percent = (field: string | undefined) =>
      !!field && isPercentMeasure({ query: { ...query, metric: "avg", metric_field: field } }, types);
    const x = query.metric_field ?? "";
    return {
      x: x ? labels.measure(x, query.card_type) : "",
      y: config.yField ? labels.measure(config.yField, query.card_type) : "",
      size: config.sizeField ? labels.measure(config.sizeField, query.card_type) : undefined,
      xPercent: percent(x),
      yPercent: percent(config.yField),
    };
  }, [query, config.yField, config.sizeField, labels, types]);

  const rows = useMemo(() => result?.rows ?? [], [result]);
  const drillable = config.drill;
  const typeColour = types.find((ct) => ct.key === query.card_type)?.color;
  const option = useMemo(
    () =>
      buildOption("bubble", rows, {
        labels: cards.label,
        labels2: colour.label,
        colors2: colour.color,
        theme,
        isRtl: theme.isRtl,
        seriesColor: typeColour || undefined,
        seriesName: t("labels.cards"),
        cursor: drillable ? "pointer" : "default",
        measures,
      }),
    [rows, cards, colour, theme, typeColour, t, drillable, measures],
  );

  const handleClick = useCallback(
    (params: EChartClickParams) => {
      if (!drillable) return;
      const card = (params.data as { card?: unknown } | undefined)?.card;
      if (typeof card !== "string") return;
      const url = drillUrl("card", card, query);
      if (url) void navigate(url);
    },
    [drillable, query, navigate],
  );

  const fiscalLine =
    result?.fiscalYear != null
      ? t("dashboard.config.fiscalYear", {
          year: fiscalYearLabel(result.fiscalYear, result.fiscalYearStart ?? 1, t),
        })
      : null;
  // `top` keeps the largest cards; the rest are not drawn.
  const folded = result?.folded;
  const foldLine = folded
    ? t("dashboard.chart.foldedDropped", { count: folded.cards, top: folded.top })
    : null;
  const caption = [fiscalLine, foldLine].filter(Boolean).join(" · ") || null;

  return (
    <ChartBody
      option={option}
      onClick={handleClick}
      title={title}
      loading={loading && !raw}
      error={error && !raw ? queryErrorMessage(error, t) : null}
      drawable={hasDrawableRows("bubble", rows)}
      emptyText={t("dashboard.chart.noPoints")}
      caption={caption}
    />
  );
}

/**
 * A country's name in the reader's language from its ISO code. Nothing when
 * the browser has no region names, cannot read the locale or refuses the
 * code: the builder then shows the code as it came.
 */
function regionNamer(locale: string): MapLabels["region"] {
  try {
    const names = new Intl.DisplayNames([locale, "en"], { type: "region" });
    return (iso2) => {
      try {
        return names.of(iso2.toUpperCase());
      } catch {
        // A code the browser refuses has no name.
      }
    };
  } catch {
    // No region names here, or a locale the browser cannot read.
  }
}

/**
 * Cards by place (`GET /dashboards/places`) on the world outline: one dot per
 * city — or per country when a location names no city — sized by the
 * config's `size_field` summed over the cards with nothing placed beneath
 * them, else by its card count; narrowed to one card's subtree by `beneath`.
 * The cards it could not place are counted under it, the texts that failed
 * in a hover. A click on a dot holding one card opens it when `drill` is on.
 */
function MapChart({ widget, config }: ChartProps) {
  const { t, i18n } = useTranslation("common");
  const navigate = useNavigate();
  const theme = useEChartsTheme();
  const { types } = useMetamodel();
  const labels = useConfigLabels();
  const world = useWorldMap();
  const title = widgetTitle(widget, t);
  const query = config.query;

  const { data: raw, loading, error } = useApiQuery<unknown>(chartPath(config));
  const result = useMemo(() => normalizePlacesResult(raw), [raw]);
  const rows = useMemo(() => result?.rows ?? [], [result]);

  const mapLabels = useMemo<MapLabels>(
    () => ({
      cards: t("labels.cards"),
      size: config.sizeField ? labels.measure(config.sizeField, query.card_type) : undefined,
      more: (count: number) => t("dashboard.chart.moreCards", { count }),
      region: regionNamer(i18n.language),
    }),
    [t, i18n.language, config.sizeField, labels, query.card_type],
  );
  const drillable = config.drill;
  const typeColour = types.find((ct) => ct.key === query.card_type)?.color;
  const option = useMemo(
    () =>
      world.ready
        ? buildOption("map", rows, {
            labels: (k) => k,
            theme,
            isRtl: theme.isRtl,
            seriesColor: typeColour || undefined,
            cursor: drillable ? "pointer" : "default",
            map: mapLabels,
          })
        : {},
    [world.ready, rows, theme, typeColour, drillable, mapLabels],
  );

  const handleClick = useCallback(
    (params: EChartClickParams) => {
      if (!drillable) return;
      const card = (params.data as { card?: unknown } | undefined)?.card;
      if (typeof card !== "string") return;
      const url = drillUrl("card", card, query);
      if (url) void navigate(url);
    },
    [drillable, query, navigate],
  );

  const fiscalLine =
    result?.fiscalYear != null
      ? t("dashboard.config.fiscalYear", {
          year: fiscalYearLabel(result.fiscalYear, result.fiscalYearStart ?? 1, t),
        })
      : null;
  const problem = problemOfError(error);
  const mapError = problem ? t(`dashboard.config.problem.${problem}`) : t("dashboard.chart.mapUnavailable");
  return (
    <ChartBody
      option={option}
      onClick={handleClick}
      title={title}
      loading={(loading && !raw) || (!world.ready && !world.error)}
      // The last answer's map is never left standing under a refusal: a
      // parent the server cannot match would read as "matched" on the old dots.
      error={error ? mapError : world.error ? t("dashboard.chart.mapLoadFailed") : null}
      drawable={hasDrawableRows("map", rows)}
      emptyText={t("dashboard.chart.noPlaces")}
      caption={fiscalLine}
      footer={<MapFooter result={result} />}
    />
  );
}

function MapFooter({ result }: { result: ReturnType<typeof normalizePlacesResult> }) {
  const { t } = useTranslation("common");
  const unplaced = result?.unplaced;
  const noLocation = result?.noLocation ?? 0;
  return (unplaced && unplaced.count > 0) || noLocation > 0 ? (
    <Box data-testid="map-unplaced" sx={{ display: "flex", flexWrap: "wrap", columnGap: 1.5 }}>
      {unplaced && unplaced.count > 0 && (
        <Tooltip
          title={
            <>
              {t("dashboard.chart.notPlacedHelp")}
              {unplaced.samples.map((text) => (
                <Box key={text} component="span" sx={{ display: "block" }}>
                  {`• ${text}`}
                </Box>
              ))}
            </>
          }
        >
          <Typography
            variant="caption"
            color="text.secondary"
            tabIndex={0}
            sx={{ textDecoration: "underline dotted", cursor: "help" }}
          >
            {t("dashboard.chart.notPlaced", { count: unplaced.count })}
          </Typography>
        </Tooltip>
      )}
      {noLocation > 0 && (
        <Typography variant="caption" color="text.secondary">
          {t("dashboard.chart.noLocation", { count: noLocation })}
        </Typography>
      )}
    </Box>
  ) : null;
}

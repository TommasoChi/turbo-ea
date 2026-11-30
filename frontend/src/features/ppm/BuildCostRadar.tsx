import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { type ReactNode, useCallback, useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  axisLabel,
  base,
  type ChartChromeContext,
  escapeHtml,
  grid,
  legend,
  splitLine,
  tooltip,
  wrappedAxisLabel,
} from "@/components/charts/chrome";
import EChart, { type EChartClickParams } from "@/components/charts/EChart";
import { useEChartsTheme } from "@/components/charts/echartsTheme";
import MaterialSymbol from "@/components/MaterialSymbol";
import { useCurrency } from "@/hooks/useCurrency";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useFieldLabel, useOptionLabel, useTypeLabel } from "@/hooks/useResolveLabel";
import { CHART_OTHER, COST_UNSPECIFIED } from "@/theme/tokens";
import type { BuildCostResponse, FieldDef, RadarCatalogue, RadarField } from "@/types";
import { type ChartSelection, type inScope, OTHER, UNSPECIFIED } from "./buildCostModel";
import {
  type RadarData,
  type RadarSeries,
  radar1,
  radar2,
  radarMembers,
  seriesFieldsFor,
} from "./radarModel";
import { effectiveRadarState, MEASURES_1, MEASURES_2, type RadarState, SCALES } from "./radarState";

const CHART_HEIGHT = 320;
const NO_CATALOGUE: RadarCatalogue = { spoke_fields: [], series_fields: [] };

type Selected = Record<string, boolean>;

/** The catalogue's labels, with the metamodel's own (translated) names where the metamodel has them. */
function useLabelledCatalogue(catalogue: RadarCatalogue): RadarCatalogue {
  const { t } = useTranslation("ppm");
  const { types } = useMetamodel();
  const typeLabel = useTypeLabel();
  const fieldLabel = useFieldLabel();
  const optionLabel = useOptionLabel();
  return useMemo(() => {
    const defs = new Map<string, FieldDef>(
      types
        .find((tp) => tp.key === "Initiative")
        ?.fields_schema.flatMap((s) => s.fields)
        .map((f): [string, FieldDef] => [`initiative:${f.key}`, f]),
    );
    const named = (key: string, fallback: string) => {
      const type = types.find((tp) => tp.key === key);
      return type ? typeLabel(type) : fallback;
    };
    const relabel = (f: RadarField): RadarField => {
      if (f.source === "organization") return { ...f, label: named("Organization", f.label) };
      if (f.source === "provider") return { ...f, label: named("Provider", f.label) };
      if (f.source === "category") {
        const known: Record<string, string> = { capex: t("capex"), opex: t("opex") };
        return {
          ...f,
          label: t("category"),
          options: f.options.map((o) => ({ ...o, label: known[o.id] ?? o.label })),
        };
      }
      const def = f.source === "initiative" ? defs.get(f.key) : undefined;
      if (!def) return f;
      return {
        ...f,
        label: fieldLabel(def),
        options: f.options.map((o) => {
          const option = def.options?.find((x) => x.key === o.id);
          return option ? { ...o, label: optionLabel(option) } : o;
        }),
      };
    };
    return {
      spoke_fields: catalogue.spoke_fields.map(relabel),
      series_fields: catalogue.series_fields.map(relabel),
    };
  }, [catalogue, types, typeLabel, fieldLabel, optionLabel, t]);
}

function RadarSelect<T extends string>({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (v: T) => void;
}) {
  return (
    <TextField
      select
      size="small"
      label={label}
      value={value}
      onChange={(e) => onChange(e.target.value as T)}
      sx={{ minWidth: 150 }}
    >
      {options.map((o) => (
        <MenuItem key={o.value} value={o.value}>
          {o.label}
        </MenuItem>
      ))}
    </TextField>
  );
}

interface PanelProps {
  title: string;
  selectors: ReactNode;
  info?: string;
  option: Record<string, unknown> | null;
  onLegendSelectChanged?: (p: { selected: Selected }) => void;
  onClick?: (p: EChartClickParams) => void;
  children: ReactNode;
}

function RadarPanel({
  title,
  selectors,
  info,
  option,
  onLegendSelectChanged,
  onClick,
  children,
}: PanelProps) {
  const titleId = useId();
  return (
    <Paper
      variant="outlined"
      component="section"
      aria-labelledby={titleId}
      sx={{ p: 2, minWidth: 0 }}
    >
      <Box sx={{ display: "flex", alignItems: "center", gap: 0.5 }}>
        <Typography variant="subtitle2" id={titleId}>
          {title}
        </Typography>
        {info && (
          <Tooltip title={info}>
            <IconButton size="small">
              <MaterialSymbol icon="info" size={16} />
            </IconButton>
          </Tooltip>
        )}
      </Box>
      <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, my: 1 }}>{selectors}</Box>
      {option && (
        <EChart
          option={option}
          labelledBy={titleId}
          style={{ height: CHART_HEIGHT }}
          onLegendSelectChanged={onLegendSelectChanged}
          onClick={onClick}
        />
      )}
      {children}
    </Paper>
  );
}

interface Drawing {
  data: RadarData;
  selected: Selected;
  /** Stacked (Radar 1): series add up per spoke and the legend toggles. Reference (Radar 2): independent polygons, fixed legend. */
  variant: "stacked" | "reference";
  /** Spokes and stacked series: the Unspecified / Other markers by key, the rest as labelled. */
  markerLabel: (s: { key: string; label: string }) => string;
  /** A reference series is named by the measure it shows. */
  referenceLabels?: Record<string, string>;
  color: (s: RadarSeries, index: number) => string;
  /** Exact figures for the tooltip. */
  format: (v: number) => string;
  /** Compact figures for the axis. */
  formatShort: (v: number) => string;
}

function drawingOption(ctx: ChartChromeContext, d: Drawing): Record<string, unknown> | null {
  const { data } = d;
  if (data.spokes.length === 0 || data.series.length === 0) return null;
  const labels = Object.fromEntries(
    data.series.map((s) => [
      s.key,
      d.variant === "reference" ? (d.referenceLabels?.[s.key] ?? s.key) : d.markerLabel(s),
    ]),
  );
  const colors = Object.fromEntries(data.series.map((s, i) => [s.key, d.color(s, i)]));
  const labelOf = (key: string) => labels[key] ?? key;
  const spokeNames = data.spokes.map(d.markerLabel);
  const legendOption = legend(
    ctx,
    data.series.map((s) => s.key),
    {
      selected: d.selected,
      ...(d.variant === "stacked" ? {} : { selectedMode: false }),
      formatter: labelOf,
      tooltip: { show: true, formatter: (p: { name: string }) => escapeHtml(labelOf(p.name)) },
    },
  );

  if (data.fallback) {
    return {
      ...base(ctx),
      tooltip: tooltip(ctx, {
        trigger: "item",
        formatter: (p: { name?: string; seriesName?: string; value?: unknown; marker?: string }) =>
          `${p.marker ?? ""} ${escapeHtml(labelOf(p.seriesName ?? ""))} · ${escapeHtml(
            p.name ?? "",
          )}: ${escapeHtml(d.format(Number(p.value)))}`,
      }),
      legend: legendOption,
      grid: grid(ctx, 16, 56),
      xAxis: {
        type: "category",
        inverse: ctx.isRtl,
        data: spokeNames,
        axisLabel: wrappedAxisLabel(ctx, 80),
      },
      yAxis: {
        type: "value",
        position: ctx.isRtl ? "right" : "left",
        axisLabel: axisLabel(ctx, { formatter: (v: number) => d.formatShort(v) }),
        splitLine: splitLine(ctx),
      },
      series: data.series.map((s) => ({
        name: s.key,
        type: "bar",
        barMaxWidth: 32,
        itemStyle: { color: colors[s.key] },
        data: s.values,
      })),
    };
  }

  const running = data.spokes.map(() => 0);
  const polygons = data.series.map((s) => {
    const shown = d.selected[s.key] !== false;
    const value = s.values.map((v, i) => {
      if (d.variant === "stacked" && shown) running[i] += v;
      return d.variant === "stacked" ? running[i] : v;
    });
    const color = colors[s.key];
    return {
      name: s.key,
      value,
      itemStyle: { color },
      lineStyle: { color, width: 2 },
      areaStyle: { color, opacity: 0.22 },
    };
  });
  return {
    ...base(ctx),
    tooltip: tooltip(ctx, {
      trigger: "item",
      formatter: (p: { name?: string; marker?: string }) => {
        const s = data.series.find((x) => x.key === p.name);
        if (!s) return "";
        const lines = spokeNames.map(
          (name, i) => `${escapeHtml(name)}: ${escapeHtml(d.format(s.values[i]))}`,
        );
        return [`${p.marker ?? ""} ${escapeHtml(labelOf(s.key))}`, ...lines].join("<br/>");
      },
    }),
    legend: legendOption,
    radar: {
      indicator: spokeNames.map((name) => ({ name, max: data.max > 0 ? data.max : 1 })),
      center: ["50%", "46%"],
      radius: "60%",
      triggerEvent: true,
      axisName: { color: ctx.theme.textSecondary, fontFamily: ctx.theme.fontFamily },
      axisLine: { lineStyle: { color: ctx.theme.divider } },
      splitLine: { lineStyle: { color: ctx.theme.divider } },
      splitArea: { show: false },
    },
    series: [{ type: "radar", data: polygons }],
  };
}

/**
 * What a click on a radar or on its bars selects: an axis name is a spoke, a stacked polygon a
 * series, a bar of the few-spokes chart its series within its spoke. A reference polygon is a
 * measure, not a group of initiatives, so it selects nothing.
 */
function clickSelection(
  d: Pick<Drawing, "data" | "variant" | "markerLabel">,
  radarKey: string,
  p: EChartClickParams,
): ChartSelection | null {
  const { data } = d;
  const stacked = d.variant === "stacked";
  const spokeLabel = (i: number) => d.markerLabel(data.spokes[i]);
  const seriesLabel = (key: string) => {
    const s = data.series.find((x) => x.key === key);
    return s ? d.markerLabel(s) : key;
  };
  if (p.componentType === "radar") {
    const at = data.spokes.map(d.markerLabel).indexOf(p.name ?? "");
    if (at < 0) return null;
    return {
      key: `${radarKey}:spoke:${data.spokes[at].key}`,
      label: spokeLabel(at),
      ids: radarMembers(data, { spoke: at }),
    };
  }
  if (p.seriesType === "radar" && stacked && data.members.has(p.name ?? "")) {
    const key = p.name as string;
    return { key: `${radarKey}:series:${key}`, label: seriesLabel(key), ids: radarMembers(data, { series: key }) };
  }
  if (p.seriesType === "bar" && data.fallback) {
    const at = p.dataIndex ?? -1;
    const key = p.seriesName ?? "";
    if (!data.spokes[at] || !data.members.has(key)) return null;
    return stacked
      ? {
          key: `${radarKey}:cell:${key}:${data.spokes[at].key}`,
          label: `${seriesLabel(key)} · ${spokeLabel(at)}`,
          ids: radarMembers(data, { spoke: at, series: key }),
        }
      : {
          key: `${radarKey}:spoke:${data.spokes[at].key}`,
          label: spokeLabel(at),
          ids: radarMembers(data, { spoke: at }),
        };
  }
  return null;
}

interface Props {
  data: BuildCostResponse;
  scoped: ReturnType<typeof inScope>;
  /** As saved or as last picked: judged against the catalogue here, never trusted. */
  state: RadarState;
  onStateChange: (next: RadarState) => void;
  /** A click on a spoke, a series or a bar: the initiatives that make it up. */
  onSelect: (selection: ChartSelection) => void;
}

export default function BuildCostRadar({ data, scoped, state, onStateChange, onSelect }: Props) {
  const { t, i18n } = useTranslation("ppm");
  const { fmt, fmtShort } = useCurrency();
  const chartTheme = useEChartsTheme();
  const catalogue = useLabelledCatalogue(data.radar ?? NO_CATALOGUE);
  const [selected, setSelected] = useState<Selected>({});

  const eff = effectiveRadarState(state, catalogue);
  const { spokeField, measure1, seriesField, scale1, measure2, scale2 } = eff;
  const { rows, initiatives } = scoped;

  const radarOne = useMemo(() => {
    const run = (visible: ReadonlySet<string> | null) =>
      radar1(rows, initiatives, catalogue, spokeField, measure1, seriesField, scale1, visible);
    const all = run(null);
    const visible = new Set(all.series.filter((s) => selected[s.key] !== false).map((s) => s.key));
    return visible.size === all.series.length ? all : run(visible);
  }, [rows, initiatives, catalogue, spokeField, measure1, seriesField, scale1, selected]);
  const radarTwo = useMemo(
    () => radar2(rows, initiatives, catalogue, spokeField, measure2, scale2),
    [rows, initiatives, catalogue, spokeField, measure2, scale2],
  );

  const mode = chartTheme.mode;
  const count = useMemo(() => new Intl.NumberFormat(i18n.language), [i18n.language]);
  const spread = useMemo(
    () => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }),
    [i18n.language],
  );
  const counting = measure1 === "initiatives";
  const format1 = counting ? count.format : fmt.format;
  const formatShort1 = counting ? count.format : fmtShort;

  const markerLabel = useCallback(
    (s: { key: string; label: string; inactive?: boolean }) =>
      s.key === UNSPECIFIED
        ? t("buildCost.charts.unspecified")
        : s.key === OTHER
          ? t("buildCost.charts.other")
          : s.inactive
            ? t("buildCost.radar.inactive", { label: s.label })
            : s.label,
    [t],
  );
  const measureLabel = useMemo<Record<string, string>>(
    () => ({
      initiatives: t("buildCost.radar.measureInitiatives"),
      budget: t("buildCost.charts.budget"),
      cost: t("buildCost.charts.cost"),
      erp: t("buildCost.charts.erp"),
    }),
    [t],
  );

  // One memo each: a legend click on Radar 1 must not redraw Radar 2, nor the reverse.
  const optionOne = useMemo(
    () =>
      drawingOption(
        { theme: chartTheme, isRtl: chartTheme.isRtl, valueFormatter: formatShort1 },
        {
          data: radarOne,
          selected,
          variant: "stacked",
          markerLabel,
          color: (s, i) =>
            s.key === UNSPECIFIED
              ? COST_UNSPECIFIED[mode]
              : s.key === OTHER
                ? CHART_OTHER[mode]
                : chartTheme.categorical[i % chartTheme.categorical.length],
          format: format1,
          formatShort: formatShort1,
        },
      ),
    [radarOne, selected, markerLabel, chartTheme, mode, format1, formatShort1],
  );
  const optionTwo = useMemo(() => {
    const colors: Record<string, string> = {
      cost: chartTheme.categorical[0],
      erp: chartTheme.categorical[1],
      budget: CHART_OTHER[mode],
    };
    return drawingOption(
      { theme: chartTheme, isRtl: chartTheme.isRtl, valueFormatter: fmtShort },
      {
        data: radarTwo,
        selected: {},
        variant: "reference",
        markerLabel,
        referenceLabels: measureLabel,
        color: (s) => colors[s.key],
        format: fmt.format,
        formatShort: fmtShort,
      },
    );
  }, [radarTwo, markerLabel, measureLabel, chartTheme, mode, fmt, fmtShort]);

  if (!data.radar) return null;

  const change = (p: Partial<RadarState>) => {
    if (p.measure1 !== undefined || p.seriesField !== undefined) setSelected({});
    onStateChange(effectiveRadarState({ ...eff, ...p }, catalogue));
  };
  const scaleOptions = SCALES.map((s) => ({
    value: s,
    label: t(s === "total" ? "buildCost.radar.scaleTotal" : "buildCost.radar.scaleSubtotal"),
  }));
  const spokeSelect = (
    <RadarSelect
      label={t("buildCost.radar.spokeField")}
      value={spokeField}
      options={catalogue.spoke_fields.map((f) => ({ value: f.key, label: f.label }))}
      onChange={(v) => change({ spokeField: v })}
    />
  );
  const forecast = data.fiscal_year === data.current_fiscal_year + 1;

  const allHidden =
    radarOne.series.length > 0 && radarOne.series.every((s) => selected[s.key] === false);
  const notes = (d: RadarData, format: (v: number) => string, hidden = false) => {
    const { spokes, fallback, minMax, zeroSpokes } = d;
    if (spokes.length === 0) return null;
    if (hidden)
      return (
        <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
          {t("buildCost.radar.allHidden")}
        </Typography>
      );
    return (
      <>
        {fallback && (
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
            {t("buildCost.radar.fewSpokes")}
          </Typography>
        )}
        {minMax.max && minMax.min ? (
          <Typography
            variant="caption"
            component="div"
            sx={{ mt: 1, display: "flex", gap: 2, flexWrap: "wrap" }}
          >
            <span>
              {t("buildCost.radar.min", {
                spoke: markerLabel(minMax.min.spoke),
                value: format(minMax.min.value),
              })}
            </span>
            <span>
              {t("buildCost.radar.max", {
                spoke: markerLabel(minMax.max.spoke),
                value: format(minMax.max.value),
              })}
            </span>
            {minMax.spread !== null && (
              <span>{t("buildCost.radar.spread", { value: spread.format(minMax.spread) })}</span>
            )}
          </Typography>
        ) : (
          <Typography
            variant="caption"
            color="text.secondary"
            component="div"
            sx={{ mt: 1, display: "flex", gap: 2, flexWrap: "wrap" }}
          >
            <span>{forecast ? t("buildCost.notes.forecast") : t("buildCost.radar.allZero")}</span>
            <span>{t("buildCost.radar.spreadNone")}</span>
          </Typography>
        )}
        {zeroSpokes.length > 0 && (
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>
            {t("buildCost.radar.zeroSpokes", { items: zeroSpokes.map(markerLabel).join(", ") })}
          </Typography>
        )}
      </>
    );
  };

  const info = [
    t("buildCost.radar.infoStacked"),
    seriesField.startsWith("cost_item:") && t("buildCost.radar.infoCostItem"),
  ]
    .filter(Boolean)
    .join(" ");

  if (catalogue.spoke_fields.length === 0)
    return (
      <Typography variant="caption" color="text.secondary" component="div">
        {t("buildCost.radar.noSpokeFields")}
      </Typography>
    );

  return (
    <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "minmax(0, 1fr)" }}>
      <RadarPanel
        title={t("buildCost.radar.titleWhere")}
        info={info}
        selectors={
          <>
            {spokeSelect}
            <RadarSelect
              label={t("buildCost.radar.measure")}
              value={measure1}
              options={MEASURES_1.map((m) => ({ value: m, label: measureLabel[m] }))}
              onChange={(v) => change({ measure1: v })}
            />
            <RadarSelect
              label={t("buildCost.radar.series")}
              value={seriesField}
              options={seriesFieldsFor(measure1, catalogue).map((f) => ({
                value: f.key,
                label: f.label,
              }))}
              onChange={(v) => change({ seriesField: v })}
            />
            <RadarSelect
              label={t("buildCost.radar.scale")}
              value={scale1}
              options={scaleOptions}
              onChange={(v) => change({ scale1: v })}
            />
          </>
        }
        option={optionOne}
        onLegendSelectChanged={(p) => setSelected(p.selected)}
        onClick={(p) => {
          const picked = clickSelection(
            { data: radarOne, variant: "stacked", markerLabel },
            "radar1",
            p,
          );
          if (picked) onSelect(picked);
        }}
      >
        {notes(radarOne, format1, allHidden)}
      </RadarPanel>
      <RadarPanel
        title={t("buildCost.radar.titleHow")}
        selectors={
          <>
            {spokeSelect}
            <RadarSelect
              label={t("buildCost.radar.measure")}
              value={measure2}
              options={MEASURES_2.map((m) => ({ value: m, label: measureLabel[m] }))}
              onChange={(v) => change({ measure2: v })}
            />
            <RadarSelect
              label={t("buildCost.radar.scale")}
              value={scale2}
              options={scaleOptions}
              onChange={(v) => change({ scale2: v })}
            />
          </>
        }
        option={optionTwo}
        onClick={(p) => {
          const picked = clickSelection(
            { data: radarTwo, variant: "reference", markerLabel },
            "radar2",
            p,
          );
          if (picked) onSelect(picked);
        }}
      >
        {notes(radarTwo, fmt.format)}
      </RadarPanel>
    </Box>
  );
}

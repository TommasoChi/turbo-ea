import Box from "@mui/material/Box";
import IconButton from "@mui/material/IconButton";
import MenuItem from "@mui/material/MenuItem";
import Paper from "@mui/material/Paper";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { type ReactNode, useId, useMemo, useState } from "react";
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
import EChart from "@/components/charts/EChart";
import { useEChartsTheme } from "@/components/charts/echartsTheme";
import MaterialSymbol from "@/components/MaterialSymbol";
import { useCurrency } from "@/hooks/useCurrency";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useFieldLabel, useOptionLabel, useTypeLabel } from "@/hooks/useResolveLabel";
import { CHART_OTHER, COST_UNSPECIFIED } from "@/theme/tokens";
import type { BuildCostResponse, FieldDef, RadarCatalogue, RadarField } from "@/types";
import { type inScope, OTHER, UNSPECIFIED } from "./buildCostModel";
import {
  type RadarData,
  type RadarSeries,
  type RadarSpoke,
  radar1,
  radar2,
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
        return { ...f, options: f.options.map((o) => ({ ...o, label: known[o.id] ?? o.label })) };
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

function Pick<T extends string>({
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
  children: ReactNode;
}

function RadarPanel({
  title,
  selectors,
  info,
  option,
  onLegendSelectChanged,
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
        />
      )}
      {children}
    </Paper>
  );
}

interface Drawing {
  data: RadarData;
  selected: Selected;
  /** Radar 1 stacks its series per spoke; Radar 2 draws each as its own polygon. */
  stacked: boolean;
  selectable: boolean;
  seriesLabel: (s: RadarSeries) => string;
  spokeLabel: (s: RadarSpoke) => string;
  color: (s: RadarSeries, index: number) => string;
  /** Exact figures for the tooltip. */
  format: (v: number) => string;
  /** Compact figures for the axis. */
  formatShort: (v: number) => string;
}

function drawingOption(ctx: ChartChromeContext, d: Drawing): Record<string, unknown> | null {
  const { data } = d;
  if (data.spokes.length === 0 || data.series.length === 0) return null;
  const labels = Object.fromEntries(data.series.map((s) => [s.key, d.seriesLabel(s)]));
  const colors = Object.fromEntries(data.series.map((s, i) => [s.key, d.color(s, i)]));
  const labelOf = (key: string) => labels[key] ?? key;
  const spokeNames = data.spokes.map(d.spokeLabel);
  const legendOption = legend(
    ctx,
    data.series.map((s) => s.key),
    {
      selected: d.selected,
      ...(d.selectable ? {} : { selectedMode: false }),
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
      if (d.stacked && shown) running[i] += v;
      return d.stacked ? running[i] : v;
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
      axisName: { color: ctx.theme.textSecondary, fontFamily: ctx.theme.fontFamily },
      axisLine: { lineStyle: { color: ctx.theme.divider } },
      splitLine: { lineStyle: { color: ctx.theme.divider } },
      splitArea: { show: false },
    },
    series: [{ type: "radar", data: polygons }],
  };
}

interface Props {
  data: BuildCostResponse;
  scoped: ReturnType<typeof inScope>;
  /** As saved or as last picked: judged against the catalogue here, never trusted. */
  state: RadarState;
  onStateChange: (next: RadarState) => void;
}

export default function BuildCostRadar({ data, scoped, state, onStateChange }: Props) {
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

  const ctxFor = (valueFormatter: (v: number) => string): ChartChromeContext => ({
    theme: chartTheme,
    isRtl: chartTheme.isRtl,
    valueFormatter,
  });
  const mode = chartTheme.mode;
  const count = useMemo(() => new Intl.NumberFormat(i18n.language), [i18n.language]);
  const counting = measure1 === "initiatives";

  const spokeLabel = (s: RadarSpoke) =>
    s.key === UNSPECIFIED
      ? t("buildCost.charts.unspecified")
      : s.key === OTHER
        ? t("buildCost.charts.other")
        : s.label;
  const measureLabel: Record<string, string> = {
    initiatives: t("buildCost.radar.measureInitiatives"),
    budget: t("buildCost.charts.budget"),
    cost: t("buildCost.charts.cost"),
    invoiced: t("buildCost.charts.invoiced"),
  };
  const fixedSeries: Record<string, string> = {
    cost: measureLabel.cost,
    budget: measureLabel.budget,
    invoiced: measureLabel.invoiced,
  };
  const fixedColors: Record<string, string> = {
    cost: chartTheme.categorical[0],
    invoiced: chartTheme.categorical[1],
    budget: CHART_OTHER[mode],
  };

  const one: Drawing = {
    data: radarOne,
    selected,
    stacked: true,
    selectable: true,
    seriesLabel: (s) =>
      s.key === UNSPECIFIED
        ? t("buildCost.charts.unspecified")
        : s.key === OTHER
          ? t("buildCost.charts.other")
          : s.label,
    spokeLabel,
    color: (s, i) =>
      s.key === UNSPECIFIED
        ? COST_UNSPECIFIED[mode]
        : s.key === OTHER
          ? CHART_OTHER[mode]
          : chartTheme.categorical[i % chartTheme.categorical.length],
    format: counting ? count.format : fmt.format,
    formatShort: counting ? count.format : fmtShort,
  };
  const two: Drawing = {
    data: radarTwo,
    selected: {},
    stacked: false,
    selectable: false,
    seriesLabel: (s) => fixedSeries[s.key] ?? s.key,
    spokeLabel,
    color: (s) => fixedColors[s.key],
    format: fmt.format,
    formatShort: fmtShort,
  };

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
    <Pick
      label={t("buildCost.radar.spokeField")}
      value={spokeField}
      options={catalogue.spoke_fields.map((f) => ({ value: f.key, label: f.label }))}
      onChange={(v) => change({ spokeField: v })}
    />
  );
  const forecast = data.fiscal_year === data.current_fiscal_year + 1;

  const notes = (d: Drawing) => {
    const { spokes, fallback, minMax, zeroSpokes } = d.data;
    if (spokes.length === 0) return null;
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
                spoke: d.spokeLabel(minMax.min.spoke),
                value: d.format(minMax.min.value),
              })}
            </span>
            <span>
              {t("buildCost.radar.max", {
                spoke: d.spokeLabel(minMax.max.spoke),
                value: d.format(minMax.max.value),
              })}
            </span>
            {minMax.spread !== null && (
              <span>
                {t("buildCost.radar.spread", {
                  value: `${new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }).format(minMax.spread)}×`,
                })}
              </span>
            )}
          </Typography>
        ) : (
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
            {forecast ? t("buildCost.notes.forecast") : t("buildCost.radar.allZero")}
          </Typography>
        )}
        {zeroSpokes.length > 0 && (
          <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 0.5 }}>
            {t("buildCost.radar.zeroSpokes", { items: zeroSpokes.map(d.spokeLabel).join(", ") })}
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

  return (
    <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "minmax(0, 1fr)" }}>
      <RadarPanel
        title={t("buildCost.radar.titleWhere")}
        info={info}
        selectors={
          <>
            {spokeSelect}
            <Pick
              label={t("buildCost.radar.measure")}
              value={measure1}
              options={MEASURES_1.map((m) => ({ value: m, label: measureLabel[m] }))}
              onChange={(v) => change({ measure1: v })}
            />
            <Pick
              label={t("buildCost.radar.series")}
              value={seriesField}
              options={seriesFieldsFor(measure1, catalogue).map((f) => ({
                value: f.key,
                label: f.label,
              }))}
              onChange={(v) => change({ seriesField: v })}
            />
            <Pick
              label={t("buildCost.radar.scale")}
              value={scale1}
              options={scaleOptions}
              onChange={(v) => change({ scale1: v })}
            />
          </>
        }
        option={drawingOption(ctxFor(one.formatShort), one)}
        onLegendSelectChanged={(p) => setSelected(p.selected)}
      >
        {notes(one)}
      </RadarPanel>
      <RadarPanel
        title={t("buildCost.radar.titleHow")}
        selectors={
          <>
            {spokeSelect}
            <Pick
              label={t("buildCost.radar.measure")}
              value={measure2}
              options={MEASURES_2.map((m) => ({ value: m, label: measureLabel[m] }))}
              onChange={(v) => change({ measure2: v })}
            />
            <Pick
              label={t("buildCost.radar.scale")}
              value={scale2}
              options={scaleOptions}
              onChange={(v) => change({ scale2: v })}
            />
          </>
        }
        option={drawingOption(ctxFor(two.formatShort), two)}
      >
        {notes(two)}
      </RadarPanel>
    </Box>
  );
}

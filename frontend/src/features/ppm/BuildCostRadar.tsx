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
import { type RadarData, radar1, radar2, radarMembers, seriesFieldsFor } from "./radarModel";
import { effectiveRadarState, MEASURES, type RadarState, SCALES } from "./radarState";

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
  /** Spokes and series: the Unspecified / Other markers by key, the rest as labelled. */
  markerLabel: (s: { key: string; label: string }) => string;
  color: (key: string, index: number) => string;
  /** Exact figures for the tooltip. */
  format: (v: number) => string;
  /** Compact figures for the axis. */
  formatShort: (v: number) => string;
}

function drawingOption(ctx: ChartChromeContext, d: Drawing): Record<string, unknown> | null {
  const { data } = d;
  if (data.spokes.length === 0 || data.series.length === 0) return null;
  const labels = Object.fromEntries(data.series.map((s) => [s.key, d.markerLabel(s)]));
  const colors = Object.fromEntries(data.series.map((s, i) => [s.key, d.color(s.key, i)]));
  const labelOf = (key: string) => labels[key] ?? key;
  const spokeNames = data.spokes.map(d.markerLabel);
  const legendOption = legend(
    ctx,
    data.series.map((s) => s.key),
    {
      selected: d.selected,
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
      if (shown) running[i] += v;
      return running[i];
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
 * What a click on a radar or on its bars selects: an axis name is a spoke, a polygon a series, a
 * bar of the few-spokes chart its series within its spoke.
 */
function clickSelection(
  d: Pick<Drawing, "data" | "markerLabel">,
  radarKey: string,
  p: EChartClickParams,
): ChartSelection | null {
  const { data } = d;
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
  if (p.seriesType === "radar" && data.members.has(p.name ?? "")) {
    const key = p.name as string;
    return {
      key: `${radarKey}:series:${key}`,
      label: seriesLabel(key),
      ids: radarMembers(data, { series: key }),
    };
  }
  if (p.seriesType === "bar" && data.fallback) {
    const at = p.dataIndex ?? -1;
    const key = p.seriesName ?? "";
    if (!data.spokes[at] || !data.members.has(key)) return null;
    return {
      key: `${radarKey}:cell:${key}:${data.spokes[at].key}`,
      label: `${seriesLabel(key)} · ${spokeLabel(at)}`,
      ids: radarMembers(data, { spoke: at, series: key }),
    };
  }
  return null;
}

interface StackedProps {
  title: string;
  info: string;
  selectors: ReactNode;
  /** The radar for the series the legend leaves visible (null: all of them). */
  compute: (visible: ReadonlySet<string> | null) => RadarData;
  counting: boolean;
  forecast: boolean;
  radarKey: string;
  /** A new value starts the legend again: the series on offer are not the ones it described. */
  resetKey: string;
  onSelect: (selection: ChartSelection) => void;
}

/** One stacked radar with its own legend selection: Radar 1 and Radar 2 differ only in `compute`. */
function StackedRadar({
  title,
  info,
  selectors,
  compute,
  counting,
  forecast,
  radarKey,
  resetKey,
  onSelect,
}: StackedProps) {
  const { t, i18n } = useTranslation("ppm");
  const { fmt, fmtShort } = useCurrency();
  const chartTheme = useEChartsTheme();
  const [selected, setSelected] = useState<Selected>({});
  const [seenResetKey, setSeenResetKey] = useState(resetKey);
  if (seenResetKey !== resetKey) {
    setSeenResetKey(resetKey);
    setSelected({});
  }

  const data = useMemo(() => {
    const all = compute(null);
    const visible = new Set(all.series.filter((s) => selected[s.key] !== false).map((s) => s.key));
    return visible.size === all.series.length ? all : compute(visible);
  }, [compute, selected]);

  const mode = chartTheme.mode;
  const count = useMemo(() => new Intl.NumberFormat(i18n.language), [i18n.language]);
  const spread = useMemo(
    () => new Intl.NumberFormat(i18n.language, { maximumFractionDigits: 1 }),
    [i18n.language],
  );
  const format = counting ? count.format : fmt.format;
  const formatShort = counting ? count.format : fmtShort;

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
  const color = useCallback(
    (key: string, i: number) =>
      key === UNSPECIFIED
        ? COST_UNSPECIFIED[mode]
        : key === OTHER
          ? CHART_OTHER[mode]
          : chartTheme.categorical[i % chartTheme.categorical.length],
    [mode, chartTheme],
  );
  const option = useMemo(
    () =>
      drawingOption(
        { theme: chartTheme, isRtl: chartTheme.isRtl, valueFormatter: formatShort },
        { data, selected, markerLabel, color, format, formatShort },
      ),
    [data, selected, markerLabel, color, chartTheme, format, formatShort],
  );

  const { spokes, fallback, minMax, zeroSpokes } = data;
  const allHidden = data.series.length > 0 && data.series.every((s) => selected[s.key] === false);
  let notes: ReactNode = null;
  if (spokes.length > 0 && allHidden)
    notes = (
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
        {t("buildCost.radar.allHidden")}
      </Typography>
    );
  else if (spokes.length > 0)
    notes = (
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

  return (
    <RadarPanel
      title={title}
      info={info}
      selectors={selectors}
      option={option}
      onLegendSelectChanged={(p) => setSelected(p.selected)}
      onClick={(p) => {
        const picked = clickSelection({ data, markerLabel }, radarKey, p);
        if (picked) onSelect(picked);
      }}
    >
      {notes}
    </RadarPanel>
  );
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
  const { t } = useTranslation("ppm");
  const catalogue = useLabelledCatalogue(data.radar ?? NO_CATALOGUE);

  const eff = effectiveRadarState(state, catalogue);
  const { spokeField, measure, seriesField, scale1, radar2Series, radar2Scale } = eff;
  const { rows, initiatives } = scoped;

  const computeOne = useCallback(
    (visible: ReadonlySet<string> | null) =>
      radar1(rows, initiatives, catalogue, spokeField, measure, seriesField, scale1, visible),
    [rows, initiatives, catalogue, spokeField, measure, seriesField, scale1],
  );
  const computeTwo = useCallback(
    (visible: ReadonlySet<string> | null) =>
      radar2(rows, initiatives, catalogue, spokeField, measure, radar2Series, radar2Scale, visible),
    [rows, initiatives, catalogue, spokeField, measure, radar2Series, radar2Scale],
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

  if (!data.radar) return null;
  if (catalogue.spoke_fields.length === 0)
    return (
      <Typography variant="caption" color="text.secondary" component="div">
        {t("buildCost.radar.noSpokeFields")}
      </Typography>
    );

  const change = (p: Partial<RadarState>) =>
    onStateChange(effectiveRadarState({ ...eff, ...p }, catalogue));
  const scaleOptions = SCALES.map((s) => ({
    value: s,
    label: t(s === "total" ? "buildCost.radar.scaleTotal" : "buildCost.radar.scaleSubtotal"),
  }));
  const spokeOptions = catalogue.spoke_fields.map((f) => ({ value: f.key, label: f.label }));
  // Radial axes and Measure: one state, shown on both radars.
  const shared = (
    <>
      <RadarSelect
        label={t("buildCost.radar.spokeField")}
        value={spokeField}
        options={spokeOptions}
        onChange={(v) => change({ spokeField: v })}
      />
      <RadarSelect
        label={t("buildCost.radar.measure")}
        value={measure}
        options={MEASURES.map((m) => ({ value: m, label: measureLabel[m] }))}
        onChange={(v) => change({ measure: v })}
      />
    </>
  );
  const forecast = data.fiscal_year === data.current_fiscal_year + 1;
  const counting = measure === "initiatives";
  const infoStacked = t("buildCost.radar.infoStacked");
  const infoOne = [
    infoStacked,
    seriesField.startsWith("cost_item:") && t("buildCost.radar.infoCostItem"),
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "minmax(0, 1fr)" }}>
      <StackedRadar
        resetKey={`${measure}|${seriesField}`}
        title={t("buildCost.radar.titleWhere")}
        info={infoOne}
        selectors={
          <>
            {shared}
            <RadarSelect
              label={t("buildCost.radar.series")}
              value={seriesField}
              options={seriesFieldsFor(measure, catalogue).map((f) => ({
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
        compute={computeOne}
        counting={counting}
        forecast={forecast}
        radarKey="radar1"
        onSelect={onSelect}
      />
      <StackedRadar
        resetKey={`${measure}|${radar2Series}`}
        title={t("buildCost.radar.titleHow")}
        info={infoStacked}
        selectors={
          <>
            {shared}
            <RadarSelect
              label={t("buildCost.radar.series")}
              value={radar2Series}
              options={spokeOptions}
              onChange={(v) => change({ radar2Series: v })}
            />
            <RadarSelect
              label={t("buildCost.radar.scale")}
              value={radar2Scale}
              options={scaleOptions}
              onChange={(v) => change({ radar2Scale: v })}
            />
          </>
        }
        compute={computeTwo}
        counting={counting}
        forecast={forecast}
        radarKey="radar2"
        onSelect={onSelect}
      />
    </Box>
  );
}

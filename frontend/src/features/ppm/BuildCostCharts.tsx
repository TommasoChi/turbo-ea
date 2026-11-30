import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { type ReactNode, useCallback, useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  axisLabel,
  base,
  escapeHtml,
  type ChartChromeContext,
  grid,
  legend,
  splitLine,
  tooltip,
  wrappedAxisLabel,
} from "@/components/charts/chrome";
import EChart, { type EChartClickParams } from "@/components/charts/EChart";
import { type EChartsThemeValue, useEChartsTheme } from "@/components/charts/echartsTheme";
import { useCurrency } from "@/hooks/useCurrency";
import { CHART_OTHER, COST_UNSPECIFIED } from "@/theme/tokens";
import type { BuildCostInitiative, BuildCostRow, ProviderShare } from "@/types";
import {
  type ChartSelection,
  donutSlices,
  OTHER,
  perInitiative,
  providerColors,
  providerShareInitiatives,
  providerShares,
  toCents,
  UNSPECIFIED,
} from "./buildCostModel";

const CHART_HEIGHT = 280;

type Selected = Record<string, boolean>;

/** A legend selection keyed by series / slice name, so it survives a redraw with new rows. */
function useLegendSelection() {
  const [selected, setSelected] = useState<Selected>({});
  return [selected, (p: { selected: Selected }) => setSelected(p.selected)] as const;
}

const isShown = (selected: Selected, name: string) => selected[name] !== false;

/** `key` names the series / slice (a Provider id never collides with another's label); `label` is what is shown. */
interface Slice {
  key: string;
  label: string;
  value: number;
  color: string;
}

const labelsOf = (slices: Slice[]) => Object.fromEntries(slices.map((s) => [s.key, s.label]));

const visibleTotal = (slices: Slice[], selected: Selected) =>
  toCents(slices.reduce((s, x) => s + (isShown(selected, x.key) ? x.value : 0), 0));

function valueAxis(ctx: ChartChromeContext, format: (v: number) => string) {
  return {
    type: "value",
    position: ctx.isRtl ? "right" : "left",
    axisLabel: axisLabel(ctx, { formatter: (v: number) => format(v) }),
    splitLine: splitLine(ctx),
  };
}

/** Legend entries are named by key: show the label in the entry and in its hover tooltip. */
function legendLabels(labels: Record<string, string>, selected: Selected) {
  const labelOf = (key: string) => labels[key] ?? key;
  return {
    selected,
    formatter: labelOf,
    tooltip: { show: true, formatter: (p: { name: string }) => escapeHtml(labelOf(p.name)) },
  };
}

function itemTooltip(
  ctx: ChartChromeContext,
  labels: Record<string, string>,
  keyOf: (p: { name?: string; seriesName?: string }) => string,
) {
  return tooltip(ctx, {
    trigger: "item",
    formatter: (p: { name?: string; seriesName?: string; value?: unknown; marker?: string }) => {
      const key = keyOf(p);
      const amount = ctx.valueFormatter?.(Number(p.value)) ?? "";
      return `${p.marker ?? ""} ${escapeHtml(labels[key] ?? key)}: ${escapeHtml(amount)}`;
    },
  });
}

interface CardProps {
  title: string;
  subtitle: string;
  /** Left out when there is nothing to draw: the card then holds its children alone. */
  option?: Record<string, unknown>;
  onLegendSelectChanged?: (p: { selected: Selected }) => void;
  onClick?: (p: EChartClickParams) => void;
  children?: ReactNode;
}

function ChartCard({ title, subtitle, option, onLegendSelectChanged, onClick, children }: CardProps) {
  const titleId = useId();
  return (
    <Paper variant="outlined" sx={{ p: 2, minWidth: 0 }}>
      <Typography variant="subtitle2" id={titleId}>
        {title}
      </Typography>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mb: 1 }}>
        {subtitle}
      </Typography>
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

function ChartNote({ children }: { children: ReactNode }) {
  return (
    <Typography variant="caption" color="text.secondary" component="div" sx={{ mt: 1 }}>
      {children}
    </Typography>
  );
}

function donutOption(
  ctx: ChartChromeContext,
  chartTheme: EChartsThemeValue,
  slices: Slice[],
  selected: Selected,
) {
  const visible = visibleTotal(slices, selected);
  const labels = labelsOf(slices);
  return {
    ...base(ctx),
    tooltip: itemTooltip(ctx, labels, (p) => p.name ?? ""),
    legend: legend(
      ctx,
      slices.map((s) => s.key),
      legendLabels(labels, selected),
    ),
    title: {
      text: ctx.valueFormatter?.(visible),
      left: "center",
      top: "38%",
      textStyle: { color: chartTheme.textPrimary, fontSize: 22, fontFamily: chartTheme.fontFamily },
    },
    series: [
      {
        type: "pie",
        radius: ["50%", "72%"],
        center: ["50%", "45%"],
        label: { show: false },
        data: slices.map((s) => ({ name: s.key, value: s.value, itemStyle: { color: s.color } })),
      },
    ],
  };
}

export default function BuildCostCharts({
  rows,
  initiatives,
  onSelect,
}: {
  rows: BuildCostRow[];
  initiatives: BuildCostInitiative[];
  /** A click on a bar or slice: the initiatives that make it up. */
  onSelect: (selection: ChartSelection) => void;
}) {
  const { t } = useTranslation("ppm");
  const { fmt, fmtShort } = useCurrency();
  const chartTheme = useEChartsTheme();
  const [parentSel, onParentSel] = useLegendSelection();
  const [providerSel, onProviderSel] = useLegendSelection();
  const [initiativeSel, onInitiativeSel] = useLegendSelection();

  const ctx = useMemo<ChartChromeContext>(
    () => ({ theme: chartTheme, isRtl: chartTheme.isRtl, valueFormatter: fmtShort }),
    [chartTheme, fmtShort],
  );
  const mode = chartTheme.mode;
  const colors = useMemo(
    () =>
      providerColors(rows, {
        categorical: chartTheme.categorical,
        other: CHART_OTHER[mode],
        unspecified: COST_UNSPECIFIED[mode],
      }),
    [rows, chartTheme.categorical, mode],
  );
  const listLeftOut = (items: Slice[]) =>
    items.map((s) => `${s.label}: ${fmt.format(s.value)}`).join(", ");

  const labelOf = useCallback(
    (key: string, name: string | null) =>
      key === OTHER
        ? t("buildCost.charts.other")
        : key === UNSPECIFIED || name === null
          ? t("buildCost.charts.unspecified")
          : name,
    [t],
  );

  const { parent, providers } = useMemo(() => {
    const toSlice = (s: ProviderShare): Slice => ({
      key: s.key,
      label: labelOf(s.key, s.name),
      value: s.value,
      color: colors[s.key],
    });
    const { shown, leftOut } = donutSlices(providerShares(rows, "parent").map(toSlice));
    return {
      parent: { slices: shown, leftOut },
      providers: providerShares(rows, "effective").map(toSlice),
    };
  }, [rows, colors, labelOf]);

  const parentMembers = useMemo(() => providerShareInitiatives(rows, "parent"), [rows]);
  const providerMembers = useMemo(() => providerShareInitiatives(rows, "effective"), [rows]);
  const selectProvider = (by: "parent" | "effective", slices: Slice[], key: string | undefined) => {
    const members = (by === "parent" ? parentMembers : providerMembers).get(key ?? "");
    const slice = slices.find((s) => s.key === key);
    if (members && slice) onSelect({ key: `${by}:${key}`, label: slice.label, ids: members });
  };

  const parentOption = useMemo(
    () => donutOption(ctx, chartTheme, parent.slices, parentSel),
    [ctx, chartTheme, parent.slices, parentSel],
  );

  const providersOption = useMemo(() => {
    const labels = labelsOf(providers);
    return {
      ...base(ctx),
      tooltip: itemTooltip(ctx, labels, (p) => p.seriesName ?? ""),
      legend: legend(
        ctx,
        providers.map((p) => p.key),
        legendLabels(labels, providerSel),
      ),
      grid: grid(ctx, 16, 56),
      xAxis: {
        type: "category",
        inverse: ctx.isRtl,
        data: providers.map((p) => p.label),
        axisLabel: wrappedAxisLabel(ctx, 80),
      },
      yAxis: valueAxis(ctx, fmtShort),
      series: providers.map((p, i) => ({
        name: p.key,
        type: "bar",
        stack: "providers",
        barMaxWidth: 40,
        itemStyle: { color: p.color },
        data: providers.map((_, j) => (j === i ? p.value : null)),
      })),
    };
  }, [ctx, providers, providerSel, fmtShort]);
  const providersShown = visibleTotal(providers, providerSel);

  const bars = useMemo(() => perInitiative(rows, initiatives), [rows, initiatives]);
  const initiativeOption = useMemo(() => {
    const names = bars.map((b) => b.name);
    const budget = t("buildCost.charts.budget");
    const cost = t("buildCost.charts.cost");
    const erp = t("buildCost.charts.erp");
    return {
      ...base(ctx),
      tooltip: tooltip(ctx, { trigger: "axis", axisPointer: { type: "shadow" } }),
      legend: legend(ctx, [budget, cost, erp], { selected: initiativeSel }),
      grid: grid(ctx, 16, 56),
      xAxis: {
        type: "category",
        inverse: ctx.isRtl,
        data: names,
        axisLabel: wrappedAxisLabel(ctx, 80),
      },
      yAxis: valueAxis(ctx, fmtShort),
      series: [
        {
          name: budget,
          type: "scatter",
          symbol: "rect",
          symbolSize: [28, 3],
          itemStyle: { color: chartTheme.textPrimary },
          z: 3,
          data: bars.map((b) => b.budget),
        },
        {
          name: cost,
          type: "bar",
          barMaxWidth: 24,
          itemStyle: { color: chartTheme.categorical[0] },
          data: bars.map((b) => b.cost),
        },
        {
          name: erp,
          type: "bar",
          barMaxWidth: 24,
          itemStyle: { color: chartTheme.categorical[1] },
          data: bars.map((b) => b.erp),
        },
      ],
    };
  }, [ctx, chartTheme, bars, initiativeSel, t, fmtShort]);

  return (
    <Box
      sx={{
        display: "grid",
        gap: 2,
        gridTemplateColumns: { xs: "minmax(0, 1fr)", md: "repeat(2, minmax(0, 1fr))" },
      }}
    >
      <ChartCard
        title={t("buildCost.charts.parentTitle")}
        subtitle={t("buildCost.charts.parentSubtitle")}
        option={parentOption}
        onLegendSelectChanged={onParentSel}
        onClick={(p) => selectProvider("parent", parent.slices, p.name)}
      >
        {parent.leftOut.length > 0 && (
          <ChartNote>
            {t("buildCost.charts.leftOut", { items: listLeftOut(parent.leftOut) })}
          </ChartNote>
        )}
      </ChartCard>
      <ChartCard
        title={t("buildCost.charts.providersTitle")}
        subtitle={t("buildCost.charts.providersSubtitle")}
        option={providersOption}
        onLegendSelectChanged={onProviderSel}
        onClick={(p) => selectProvider("effective", providers, p.seriesName)}
      >
        <ChartNote>
          {t("buildCost.charts.totalShown", { amount: fmtShort(providersShown) })}
        </ChartNote>
      </ChartCard>
      <Box sx={{ gridColumn: { md: "1 / -1" }, minWidth: 0 }}>
        <ChartCard
          title={t("buildCost.charts.perInitiativeTitle")}
          subtitle={t("buildCost.charts.perInitiativeSubtitle")}
          option={initiativeOption}
          onLegendSelectChanged={onInitiativeSel}
          onClick={(p) => {
            const bar = bars[p.dataIndex ?? -1];
            if (bar) onSelect({ key: `initiative:${bar.key}`, label: bar.name, ids: new Set([bar.key]) });
          }}
        />
      </Box>
    </Box>
  );
}

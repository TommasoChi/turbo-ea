/** Horizontal used + available stacks, with a neutral allocation when use is unknown. */
import type { EChartsCoreOption } from "echarts/core";
import {
  axisLabel,
  barRadius,
  base,
  type ChartChromeContext,
  escapeHtml,
  GRID_TRAILING_INSET,
  LABEL_CHAR_WIDTH,
  tooltip,
  VALUE_LABEL_FONT_SIZE,
} from "@/components/charts/chrome";
import type { EChartsChrome } from "@/components/charts/echartsTheme";

export interface PairBar {
  key: string;
  label: string;
  licensed: number;
  actual: number | null;
  color: string;
  /** The status as the user reads it (already translated). */
  status: string;
  /** The status's colour, for the chips; the bar text stays neutral. */
  statusColor: string;
  /** The utilisation as the user reads it (`80 %`, "no license"), empty when there is none to show. */
  pct: string;
  /** Optional exact, consumer-formatted value shown after the bars. */
  display?: string;
  licensedDisplay?: string;
  actualDisplay?: string;
}

export interface PairGroup {
  metric: string;
  label: string;
  /** The metric's status as the user reads it; empty with no status (the Forecast year). */
  status: string;
  statusColor: string | null;
  pairs: PairBar[];
}

export interface PairBarsOptions {
  selectedKey: string | null;
  /** The Forecast year: licensed counts only, no status. */
  forecast: boolean;
  /** False for a year carried forward and not confirmed yet: drawn faded. */
  confirmed: boolean;
  chrome: EChartsChrome;
  isRtl: boolean;
  licensedLabel: string;
  actualLabel: string;
  availableLabel: string;
  /** Printed for a cell with neither a licensed nor an actual count. */
  noDataLabel: string;
}

const ROW_HEIGHT = 32;
const GROUP_GAP = 8;
const BAR_WIDTH = 22;
const USED_OPACITY = { dimmed: 0.35, unconfirmed: 0.55, confirmed: 1 };
const ALLOCATION_OPACITY = { dimmed: 0.12, unconfirmed: 0.2, confirmed: 0.35 };

/** The height of the chart drawing these groups, in px. */
export function pairBarsHeight(groups: PairGroup[]): number {
  const rows = groups.reduce((n, g) => n + g.pairs.length, 0);
  return rows * ROW_HEIGHT + GROUP_GAP * Math.max(0, groups.length - 1);
}

/** The text at the end of a pair's bar: `80 / 100 (80 %)`, `— / 10` with no actual yet, the count alone in the Forecast. */
export function pairConsumption(
  p: PairBar,
  o: Pick<PairBarsOptions, "forecast" | "noDataLabel">,
): string {
  if (p.display !== undefined) return p.display;
  if (o.forecast) return String(p.licensed);
  if (p.actual == null) return p.licensed === 0 ? o.noDataLabel : `— / ${p.licensed}`;
  return `${p.actual} / ${p.licensed}${p.pct ? ` (${p.pct})` : ""}`;
}

export function pairBarsOption(groups: PairGroup[], o: PairBarsOptions): EChartsCoreOption {
  const ctx: ChartChromeContext = { theme: o.chrome, isRtl: o.isRtl };
  const end = o.isRtl ? "left" : "right";
  const consumption = (p: PairBar) => pairConsumption(p, o);
  const label = (p: PairBar) => ({
    show: true,
    position: end,
    color: o.chrome.textSecondary,
    fontSize: VALUE_LABEL_FONT_SIZE,
    formatter: () => consumption(p),
  });

  const grids: Record<string, unknown>[] = [];
  const series: Record<string, unknown>[] = [];
  let top = 0;
  groups.forEach((g, i) => {
    const height = g.pairs.length * ROW_HEIGHT;
    // The text is drawn past the bar's end, which a grid does not reserve room for.
    const chars = g.pairs.reduce((m, p) => Math.max(m, consumption(p).length), 0);
    const inset = Math.max(GRID_TRAILING_INSET, Math.ceil(chars * LABEL_CHAR_WIDTH) + 12);
    grids.push({
      top,
      height,
      containLabel: true,
      [o.isRtl ? "right" : "left"]: 8,
      [end]: inset,
    });
    top += height + GROUP_GAP;
    const known = (p: PairBar) => !o.forecast && p.actual != null;
    const common = {
      type: "bar",
      xAxisIndex: i,
      yAxisIndex: i,
      stack: g.metric,
      barWidth: BAR_WIDTH,
    };
    const pairStyles = g.pairs.map((p) => {
      const fade =
        o.selectedKey != null && p.key !== o.selectedKey
          ? "dimmed"
          : !o.confirmed
            ? "unconfirmed"
            : "confirmed";
      const available = { color: p.color, opacity: ALLOCATION_OPACITY[fade] };
      return {
        used: { color: p.color, opacity: USED_OPACITY[fade] },
        available,
        allocation: { ...available, color: o.chrome.textSecondary },
      };
    });
    const values = g.pairs.map((p) => [
      known(p) ? p.actual : null,
      known(p) ? Math.max(p.licensed - p.actual!, 0) : null,
      known(p) ? null : p.licensed,
    ]);
    // Only the outer ends of a row's non-zero segments are round.
    const style = (s: number, index: number, base: Record<string, unknown>) => {
      const present = values[index].map((v) => (v ?? 0) > 0);
      return present[s]
        ? {
            ...base,
            borderRadius: barRadius(s === present.indexOf(true), s === present.lastIndexOf(true), o.isRtl),
          }
        : base;
    };
    series.push({
      ...common,
      name: o.actualLabel,
      data: g.pairs.map((_p, index) => ({
        value: values[index][0],
        itemStyle: style(0, index, pairStyles[index].used),
      })),
    });
    series.push({
      ...common,
      name: o.availableLabel,
      data: g.pairs.map((_p, index) => ({
        value: values[index][1],
        itemStyle: style(1, index, pairStyles[index].available),
      })),
    });
    series.push({
      ...common,
      name: o.licensedLabel,
      data: g.pairs.map((_p, index) => ({
        value: values[index][2],
        itemStyle: style(2, index, pairStyles[index].allocation),
      })),
    });
    // Zero-width and transparent: it carries the text, which a coloured segment would fade.
    series.push({
      ...common,
      name: "",
      silent: true,
      tooltip: { show: false },
      itemStyle: { color: "transparent" },
      data: g.pairs.map((p) => ({ value: 0, label: label(p) })),
    });
  });

  return {
    ...base(ctx),
    animation: false,
    grid: grids,
    series,
    tooltip: tooltip(ctx, {
      trigger: "item",
      confine: false,
      // Out of the chart's wrapper so it is never clipped; ECharts 6 fixes the z-index itself.
      appendTo: "body",
      formatter: (p: { seriesIndex: number; dataIndex: number }) => {
        const g = groups[Math.floor(p.seriesIndex / 4)];
        const pair = g?.pairs[p.dataIndex];
        if (!pair) return "";
        return [
          `<b>${escapeHtml(g.label)}: ${escapeHtml(pair.label)}</b>`,
          `${escapeHtml(o.licensedLabel)}: ${escapeHtml(pair.licensedDisplay ?? String(pair.licensed))}`,
          ...(!o.forecast
            ? [
                `${escapeHtml(o.actualLabel)}: ${escapeHtml(pair.actualDisplay ?? String(pair.actual ?? "—"))}`,
                `${escapeHtml(o.availableLabel)}: ${pair.actual == null ? "—" : Math.max(pair.licensed - pair.actual, 0)}`,
                escapeHtml(pair.status),
              ]
            : []),
        ].join("<br/>");
      },
    }),
    xAxis: groups.map((_, i) => ({ type: "value", show: false, gridIndex: i, inverse: o.isRtl })),
    yAxis: groups.map((g, i) => ({
      type: "category",
      gridIndex: i,
      inverse: true,
      position: o.isRtl ? "right" : "left",
      data: g.pairs.map((p) => p.label),
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: axisLabel(ctx, { interval: 0 }),
    })),
  };
}

/** One pair over fiscal years: used + available, or neutral licensed allocation. */
import type { EChartsCoreOption } from "echarts/core";
import {
  axisLabel,
  base,
  type ChartChromeContext,
  escapeHtml,
  grid,
  legend,
  splitLine,
  tooltip,
} from "@/components/charts/chrome";
import type { EChartsChrome } from "@/components/charts/echartsTheme";

export interface PairHistoryRow {
  year: string;
  /** `null` for a year with no cell for the pair: nothing is drawn, not a zero. */
  licensed: number | null;
  actual: number | null;
  forecast: boolean;
}

export interface PairHistoryOptions {
  chrome: EChartsChrome;
  isRtl: boolean;
  color: string;
  licensedLabel: string;
  actualLabel: string;
  availableLabel: string;
  /** Marks the Forecast year's column. */
  forecastLabel: string;
}

export function pairHistoryOption(
  rows: PairHistoryRow[],
  o: PairHistoryOptions,
): EChartsCoreOption {
  const ctx: ChartChromeContext = { theme: o.chrome, isRtl: o.isRtl };
  const common = { type: "bar", stack: "licenses", barWidth: 28 };
  const known = (r: PairHistoryRow) => !r.forecast && r.actual != null;
  const yearLabel = (r: PairHistoryRow) => (r.forecast ? `${r.year} (${o.forecastLabel})` : r.year);
  return {
    ...base(ctx),
    animation: false,
    legend: legend(ctx, [o.actualLabel, o.availableLabel, o.licensedLabel], {
      selectedMode: false,
    }),
    // the bottom inset holds the legend band
    grid: grid(ctx, 8, 36),
    tooltip: tooltip(ctx, {
      trigger: "axis",
      confine: false,
      // Out of the chart's wrapper so it is never clipped; ECharts 6 fixes the z-index itself.
      appendTo: "body",
      formatter: (params: { dataIndex: number }[]) => {
        const r = rows[params[0]?.dataIndex];
        if (!r || r.licensed == null) return "";
        return [
          `<b>${escapeHtml(yearLabel(r))}</b>`,
          `${escapeHtml(o.licensedLabel)}: ${r.licensed}`,
          ...(!r.forecast
            ? [
                `${escapeHtml(o.actualLabel)}: ${r.actual ?? "—"}`,
                `${escapeHtml(o.availableLabel)}: ${r.actual == null ? "—" : Math.max(r.licensed - r.actual, 0)}`,
              ]
            : []),
        ].join("<br/>");
      },
    }),
    xAxis: {
      type: "category",
      inverse: o.isRtl,
      data: rows.map(yearLabel),
      axisLabel: axisLabel(ctx, { interval: 0 }),
      axisTick: { show: false },
    },
    yAxis: {
      type: "value",
      position: o.isRtl ? "right" : "left",
      splitLine: splitLine(ctx),
      axisLabel: axisLabel(ctx),
    },
    series: [
      {
        ...common,
        name: o.actualLabel,
        itemStyle: { color: o.color },
        data: rows.map((r) => (known(r) ? r.actual : null)),
      },
      {
        ...common,
        name: o.availableLabel,
        itemStyle: { color: o.color, opacity: 0.35 },
        data: rows.map((r) =>
          known(r) && r.licensed != null ? Math.max(r.licensed - r.actual!, 0) : null,
        ),
      },
      {
        ...common,
        name: o.licensedLabel,
        itemStyle: { color: o.chrome.textSecondary, opacity: 0.35 },
        data: rows.map((r) => (known(r) ? null : r.licensed)),
      },
    ],
  };
}

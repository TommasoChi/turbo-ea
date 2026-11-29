/**
 * The three Provider charts of the Budget & Costs tab (and of the printable
 * report): cost by parent Provider (donut), by Provider (stacked bars) and
 * cost against invoiced with the budget line (stacked columns).
 *
 * Each chart keeps its own legend selection as `Record<key, boolean>`; ECharts
 * names legend entries by label, so the option maps key to label and the
 * handler maps it back. `EChart` redraws with `notMerge`, so the selection
 * must be in every option it receives.
 */
import { useCallback, useMemo, useState, type ReactNode } from "react";
import Box from "@mui/material/Box";
import Typography from "@mui/material/Typography";
import { useTranslation } from "react-i18next";
import type { TFunction } from "i18next";
import EChart, { EXPORT_DPR } from "@/components/charts/EChart";
import {
  BAR_MAX_THICKNESS,
  axisLabel,
  base,
  escapeHtml,
  grid,
  legend,
  niceMax,
  splitLine,
  tooltip,
  type ChartChromeContext,
} from "@/components/charts/chrome";
import { useEChartsTheme } from "@/components/charts/echartsTheme";
import { useCurrency } from "@/hooks/useCurrency";
import { CHART_HIDDEN, CHART_OTHER, COST_UNSPECIFIED } from "@/theme/tokens";
import { BUDGET_DASH, budgetLabelPosition } from "./cumulativeChartOption";
import type { ProviderCostModel, SliceKind } from "./providerCostModel";

interface Props {
  model: ProviderCostModel;
  budget: number;
  providerSourceConfigured: boolean;
  /** The printable report: a fixed legend, drawn at the export scale. */
  readOnly?: boolean;
}

type Selection = Record<string, boolean>;
type Entry = { key: string; label: string; color: string };

const CHART_HEIGHT_SX = { xs: 200, sm: 260 };
/** Series drawn outside every legend (cost under a parent that has no slice): one dash. */
const OUTSIDE_LEGEND = "—";

function sliceLabel(e: { kind: SliceKind; name?: string }, t: TFunction<"ppm">): string {
  if (e.kind === "provider") return e.name ?? "";
  if (e.kind === "other") return t("providerOther");
  return t(e.kind === "unspecified" ? "providerUnspecified" : "providerHidden");
}

/**
 * ECharts names series by label, so a repeated label becomes "Name (2)", "Name (3)", …;
 * `reserved` labels belong to series drawn outside the entries and are never handed out.
 */
function distinctLabels<T>(
  items: readonly T[],
  labelOf: (item: T) => string,
  reserved: readonly string[] = [],
): string[] {
  const used = new Set<string>(reserved);
  return items.map((item) => {
    const plain = labelOf(item);
    let label = plain;
    for (let n = 2; used.has(label); n++) label = `${plain} (${n})`;
    used.add(label);
    return label;
  });
}

export default function ProviderCostCharts({
  model,
  budget,
  providerSourceConfigured,
  readOnly = false,
}: Props) {
  const { t } = useTranslation("ppm");
  const chrome = useEChartsTheme();
  const { fmt, fmtShort } = useCurrency();
  const [sel1, setSel1] = useState<Selection>({});
  const [sel2, setSel2] = useState<Selection>({});
  const [sel3, setSel3] = useState<Selection>({});

  const other = CHART_OTHER[chrome.mode];
  const unspecified = COST_UNSPECIFIED[chrome.mode];
  const hidden = CHART_HIDDEN[chrome.mode];
  const labelOf = useCallback((e: { kind: SliceKind; name?: string }) => sliceLabel(e, t), [t]);

  const entries = useMemo<Entry[]>(() => {
    const labels = distinctLabels(model.parents, labelOf, [t("budgetLine"), OUTSIDE_LEGEND]);
    let providerIndex = 0;
    return model.parents.map((p, i) => {
      const color =
        p.kind === "provider"
          ? chrome.categorical[providerIndex++ % chrome.categorical.length]
          : { other, unspecified, hidden }[p.kind];
      return { key: p.key, label: labels[i], color };
    });
  }, [model.parents, labelOf, t, chrome.categorical, other, unspecified, hidden]);

  const barLabels = useMemo(() => distinctLabels(model.bars, labelOf), [model.bars, labelOf]);

  const options = useMemo(() => {
    const ctx: ChartChromeContext = {
      theme: chrome,
      isRtl: chrome.isRtl,
      valueFormatter: (v) => fmt.format(v),
    };
    const labels = entries.map((e) => e.label);
    const legendFor = (sel: Selection) =>
      legend(
        ctx,
        labels,
        readOnly
          ? { selectedMode: false }
          : { selected: Object.fromEntries(entries.map((e) => [e.label, sel[e.key] !== false])) },
      );
    const on = (sel: Selection, key: string) => sel[key] !== false;
    const byKey = new Map(entries.map((e) => [e.key, e]));
    const segmentOf = (barKey: string, parentKey: string) =>
      model.segments.find((s) => s.barKey === barKey && s.parentKey === parentKey);

    const visibleTotal = model.parents.reduce((s, p) => s + (on(sel1, p.key) ? p.actual : 0), 0);
    const donut = {
      ...base(ctx),
      tooltip: tooltip(ctx, { trigger: "item" }),
      legend: legendFor(sel1),
      title: {
        text: fmtShort(visibleTotal),
        left: "center",
        top: "center",
        textStyle: { color: chrome.textPrimary, fontSize: 24, fontFamily: chrome.fontFamily },
      },
      series: [
        {
          type: "pie",
          radius: ["55%", "80%"],
          center: ["50%", "45%"],
          label: { show: false },
          data: entries.map((e, i) => ({
            name: e.label,
            value: model.parents[i].actual,
            itemStyle: { color: e.color },
          })),
        },
      ],
    };

    const outside = model.segments.filter((s) => !byKey.has(s.parentKey));
    const bars = {
      ...base(ctx),
      animation: false,
      grid: grid(ctx, 8, 40),
      tooltip: tooltip(ctx, {
        trigger: "axis",
        axisPointer: { type: "shadow" },
        formatter: (rows: { axisValueLabel?: string; marker?: string; seriesName?: string; value?: unknown }[]) =>
          [escapeHtml(rows[0]?.axisValueLabel ?? "")]
            .concat(
              rows
                .filter((r) => Number(r.value) !== 0)
                .map(
                  (r) =>
                    `${r.marker ?? ""}${escapeHtml(r.seriesName ?? "")}: ${escapeHtml(
                      fmt.format(Number(r.value)),
                    )}`,
                ),
            )
            .join("<br/>"),
      }),
      legend: legendFor(sel2),
      xAxis: {
        type: "value",
        inverse: chrome.isRtl,
        axisLabel: axisLabel(ctx, { formatter: (v: number) => fmtShort(v) }),
        splitLine: splitLine(ctx),
      },
      yAxis: {
        type: "category",
        inverse: true,
        position: chrome.isRtl ? "right" : "left",
        data: barLabels,
        axisTick: { show: false },
        axisLine: { lineStyle: { color: chrome.divider } },
        axisLabel: axisLabel(ctx, { interval: 0 }),
      },
      series: [
        ...entries.map((e) => ({
          type: "bar",
          name: e.label,
          stack: "cost",
          barMaxWidth: BAR_MAX_THICKNESS,
          itemStyle: { color: e.color },
          data: model.bars.map((b) => segmentOf(b.key, e.key)?.actual ?? 0),
        })),
        ...(outside.length > 0
          ? [
              {
                type: "bar",
                name: OUTSIDE_LEGEND,
                stack: "cost",
                barMaxWidth: BAR_MAX_THICKNESS,
                itemStyle: { color: hidden },
                data: model.bars.map((b) =>
                  outside.filter((s) => s.barKey === b.key).reduce((s, x) => s + x.actual, 0),
                ),
              },
            ]
          : []),
      ],
    };

    const stacks = model.segments.filter((s) => {
      const e = byKey.get(s.parentKey);
      return e === undefined || on(sel3, e.key);
    });
    const tallest = Math.max(
      stacks.reduce((s, x) => s + x.actual, 0),
      stacks.reduce((s, x) => s + x.invoiced, 0),
    );
    const max = budget > tallest ? niceMax(budget) : undefined;
    const barLabelOf = (barKey: string) =>
      barLabels[model.bars.findIndex((b) => b.key === barKey)] ?? "";
    const columns = {
      ...base(ctx),
      animation: false,
      grid: grid(ctx, 8, 40),
      tooltip: tooltip(ctx, { trigger: "item" }),
      legend: legendFor(sel3),
      xAxis: {
        type: "category",
        inverse: chrome.isRtl,
        data: [t("seriesCost"), t("seriesInvoiced")],
        axisTick: { show: false },
        axisLine: { lineStyle: { color: chrome.divider } },
        axisLabel: axisLabel(ctx, { interval: 0 }),
      },
      yAxis: {
        type: "value",
        position: chrome.isRtl ? "right" : "left",
        axisLabel: axisLabel(ctx, { formatter: (v: number) => fmtShort(v) }),
        splitLine: splitLine(ctx),
        ...(max !== undefined && { max }),
      },
      series: [
        ...model.segments.map((s) => {
          const e = byKey.get(s.parentKey);
          const parentLabel = e?.label ?? OUTSIDE_LEGEND;
          return {
            type: "bar",
            name: parentLabel,
            stack: "total",
            barMaxWidth: BAR_MAX_THICKNESS * 2,
            itemStyle: { color: e?.color ?? hidden },
            data: [s.actual, s.invoiced],
            tooltip: {
              formatter: () =>
                [
                  `${barLabelOf(s.barKey)} · ${parentLabel}`,
                  `${t("seriesCost")}: ${fmt.format(s.actual)}`,
                  `${t("seriesInvoiced")}: ${fmt.format(s.invoiced)}`,
                ]
                  .map(escapeHtml)
                  .join("<br/>"),
            },
          };
        }),
        ...(budget > 0
          ? [
              {
                type: "line",
                silent: true,
                data: [],
                markLine: {
                  silent: true,
                  symbol: "none",
                  animation: false,
                  data: [
                    {
                      yAxis: budget,
                      lineStyle: {
                        color: chrome.textSecondary,
                        type: BUDGET_DASH,
                        opacity: 0.8,
                        width: 1,
                      },
                      label: {
                        show: true,
                        formatter: t("budgetLine"),
                        position: budgetLabelPosition(budget, max ?? tallest),
                        color: chrome.textSecondary,
                        fontSize: 11,
                      },
                    },
                  ],
                },
              },
            ]
          : []),
      ],
    };
    return { donut, bars, columns };
  }, [model, entries, barLabels, budget, sel1, sel2, sel3, chrome, hidden, fmt, fmtShort, readOnly, t]);

  const handler = (set: (f: (prev: Selection) => Selection) => void) =>
    readOnly
      ? undefined
      : ({ selected }: { selected: Record<string, boolean> }) =>
          set((prev) => {
            const next = { ...prev };
            for (const e of entries) if (e.label in selected) next[e.key] = selected[e.label];
            return next;
          });

  if (!(model.total > 0) || model.segments.length === 0) {
    return (
      <Typography variant="body2" color="text.secondary" sx={{ mb: 3 }}>
        {t("noCostYet")}
      </Typography>
    );
  }

  const dpr = readOnly ? EXPORT_DPR : undefined;
  const excluded = (list: { kind: SliceKind; name?: string }[]) =>
    list.length > 0 && (
      <Typography variant="caption" color="text.secondary" display="block">
        {t("excludedGroups", { list: list.map(labelOf).join(", ") })}
      </Typography>
    );

  const panel = (
    id: string,
    title: string,
    option: Record<string, unknown>,
    onLegend: ReturnType<typeof handler>,
    note?: ReactNode,
  ) => (
    <Box data-export-keep flex="1 1 380px" minWidth={0}>
      <Typography data-export-heading variant="body2" fontWeight={600} mb={0.5} id={id}>
        {title}
      </Typography>
      <Box sx={{ height: CHART_HEIGHT_SX }}>
        <EChart
          option={option}
          labelledBy={id}
          devicePixelRatio={dpr}
          onLegendSelectChanged={onLegend}
        />
      </Box>
      {note}
    </Box>
  );

  return (
    <Box sx={{ mb: 3 }}>
      <Box display="flex" gap={2} flexWrap="wrap">
        {providerSourceConfigured ? (
          <>
            {panel(
              "ppm-provider-chart-1",
              t("chartCostByParentProvider"),
              options.donut,
              handler(setSel1),
              excluded(model.excludedParents),
            )}
            {panel(
              "ppm-provider-chart-2",
              t("chartCostByProvider"),
              options.bars,
              handler(setSel2),
              excluded(model.excludedBars),
            )}
          </>
        ) : (
          <Typography variant="body2" color="text.secondary" sx={{ flex: "1 1 100%" }}>
            {t("noProviderSource")}
          </Typography>
        )}
      </Box>
      <Box mt={2}>
        {panel("ppm-provider-chart-3", t("chartCostVsInvoiced"), options.columns, handler(setSel3))}
      </Box>
    </Box>
  );
}

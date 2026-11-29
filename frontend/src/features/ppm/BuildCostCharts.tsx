import Box from "@mui/material/Box";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { type ReactNode, useCallback, useId, useMemo, useState } from "react";
import { useTranslation } from "react-i18next";
import {
  axisLabel,
  base,
  type ChartChromeContext,
  grid,
  legend,
  splitLine,
  tooltip,
  wrappedAxisLabel,
} from "@/components/charts/chrome";
import EChart from "@/components/charts/EChart";
import { type EChartsThemeValue, useEChartsTheme } from "@/components/charts/echartsTheme";
import { useCurrency } from "@/hooks/useCurrency";
import { CHART_OTHER, COST_UNSPECIFIED } from "@/theme/tokens";
import type { BuildCostInitiative, BuildCostRow } from "@/types";
import {
  buildCostTotals,
  cumulativeByMonth,
  donutSlices,
  OTHER,
  perInitiative,
  providerColors,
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

interface Slice {
  name: string;
  value: number;
  color: string;
}

interface CardProps {
  title: string;
  subtitle: string;
  option: Record<string, unknown>;
  onLegendSelectChanged: (p: { selected: Selected }) => void;
  children?: ReactNode;
}

function ChartCard({ title, subtitle, option, onLegendSelectChanged, children }: CardProps) {
  const titleId = useId();
  return (
    <Paper variant="outlined" sx={{ p: 2, minWidth: 0 }}>
      <Typography variant="subtitle2" id={titleId}>
        {title}
      </Typography>
      <Typography variant="caption" color="text.secondary" component="div" sx={{ mb: 1 }}>
        {subtitle}
      </Typography>
      <EChart
        option={option}
        labelledBy={titleId}
        style={{ height: CHART_HEIGHT }}
        onLegendSelectChanged={onLegendSelectChanged}
      />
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
  const visible = toCents(
    slices.reduce((s, x) => s + (isShown(selected, x.name) ? x.value : 0), 0),
  );
  return {
    ...base(ctx),
    tooltip: tooltip(ctx, { trigger: "item" }),
    legend: legend(
      ctx,
      slices.map((s) => s.name),
      { selected },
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
        data: slices.map((s) => ({ name: s.name, value: s.value, itemStyle: { color: s.color } })),
      },
    ],
  };
}

export default function BuildCostCharts({
  rows,
  initiatives,
  grouped,
  startMonth,
}: {
  rows: BuildCostRow[];
  initiatives: BuildCostInitiative[];
  grouped: boolean;
  startMonth: number;
}) {
  const { t, i18n } = useTranslation("ppm");
  const { fmt, fmtShort } = useCurrency();
  const chartTheme = useEChartsTheme();
  const [parentSel, onParentSel] = useLegendSelection();
  const [providerSel, onProviderSel] = useLegendSelection();
  const [initiativeSel, onInitiativeSel] = useLegendSelection();
  const [invoicedSel, onInvoicedSel] = useLegendSelection();
  const [timelineSel, onTimelineSel] = useLegendSelection();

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
  const totals = useMemo(() => buildCostTotals(rows, initiatives), [rows, initiatives]);
  const listLeftOut = (items: { name: string; value: number }[]) =>
    items.map((s) => `${s.name}: ${fmt.format(s.value)}`).join(", ");

  const labelOf = useCallback(
    (key: string, name: string | null) =>
      key === OTHER
        ? t("buildCost.charts.other")
        : key === UNSPECIFIED || name === null
          ? t("buildCost.charts.unspecified")
          : name,
    [t],
  );

  const parent = useMemo(() => {
    const { shown, leftOut } = donutSlices(providerShares(rows, "parent"));
    const named = (s: { key: string; name: string | null; value: number }): Slice => ({
      name: labelOf(s.key, s.name),
      value: s.value,
      color: colors[s.key],
    });
    return { slices: shown.map(named), leftOut: leftOut.map(named) };
  }, [rows, colors, labelOf]);

  const providers = useMemo(
    () =>
      providerShares(rows, "effective").map((s) => ({
        name: labelOf(s.key, s.name),
        value: s.value,
        color: colors[s.key],
      })),
    [rows, colors, labelOf],
  );

  const parentOption = useMemo(
    () => donutOption(ctx, chartTheme, parent.slices, parentSel),
    [ctx, chartTheme, parent.slices, parentSel],
  );

  const providersOption = useMemo(() => {
    const names = providers.map((p) => p.name);
    return {
      ...base(ctx),
      tooltip: tooltip(ctx, { trigger: "item" }),
      legend: legend(ctx, names, { selected: providerSel }),
      grid: grid(ctx, 16, 56),
      xAxis: { type: "category", data: names, axisLabel: wrappedAxisLabel(ctx, 80) },
      yAxis: {
        type: "value",
        axisLabel: axisLabel(ctx, { formatter: (v: number) => fmtShort(v) }),
        splitLine: splitLine(ctx),
      },
      series: providers.map((p, i) => ({
        name: p.name,
        type: "bar",
        stack: "providers",
        barMaxWidth: 40,
        itemStyle: { color: p.color },
        data: names.map((_, j) => (j === i ? p.value : null)),
      })),
    };
  }, [ctx, providers, providerSel, fmtShort]);
  const providersShown = toCents(
    providers.reduce((s, p) => s + (isShown(providerSel, p.name) ? p.value : 0), 0),
  );

  const initiativeOption = useMemo(() => {
    const bars = perInitiative(rows, initiatives, grouped);
    const names = bars.map((b) => labelOf(b.key, b.name));
    const budget = t("buildCost.charts.budget");
    const cost = t("buildCost.charts.cost");
    const invoiced = t("buildCost.charts.invoiced");
    return {
      ...base(ctx),
      tooltip: tooltip(ctx, { trigger: "axis", axisPointer: { type: "shadow" } }),
      legend: legend(ctx, [budget, cost, invoiced], { selected: initiativeSel }),
      grid: grid(ctx, 16, 56),
      xAxis: { type: "category", data: names, axisLabel: wrappedAxisLabel(ctx, 80) },
      yAxis: {
        type: "value",
        axisLabel: axisLabel(ctx, { formatter: (v: number) => fmtShort(v) }),
        splitLine: splitLine(ctx),
      },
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
          name: invoiced,
          type: "bar",
          barMaxWidth: 24,
          itemStyle: { color: chartTheme.categorical[1] },
          data: bars.map((b) => b.invoiced),
        },
      ],
    };
  }, [ctx, chartTheme, rows, initiatives, grouped, initiativeSel, labelOf, t, fmtShort]);

  const invoicedDonut = useMemo(() => {
    const slices: Slice[] = [
      {
        name: t("buildCost.charts.invoiced"),
        value: totals.invoiced,
        color: chartTheme.categorical[0],
      },
      {
        name: t("buildCost.charts.stillToInvoice"),
        value: totals.remainingToInvoice,
        color: COST_UNSPECIFIED[mode],
      },
    ];
    const drawn = slices.map((s) => ({ ...s, value: Math.max(0, s.value) }));
    return {
      leftOut: slices.filter((s) => s.value < 0),
      option: donutOption(ctx, chartTheme, drawn, invoicedSel),
    };
  }, [ctx, chartTheme, mode, totals, invoicedSel, t]);

  const timelineOption = useMemo(() => {
    const { cost, invoiced } = cumulativeByMonth(rows, startMonth);
    const month = new Intl.DateTimeFormat(i18n.language, { month: "short" });
    const months = Array.from({ length: 12 }, (_, i) =>
      month.format(new Date(2000, (startMonth - 1 + i) % 12, 1)),
    );
    const costName = t("buildCost.charts.cost");
    const invoicedName = t("buildCost.charts.invoiced");
    const line = (name: string, data: number[], color: string) => ({
      name,
      type: "line",
      symbol: "circle",
      symbolSize: 7,
      itemStyle: { color },
      lineStyle: { color },
      data,
    });
    return {
      ...base(ctx),
      tooltip: tooltip(ctx, { trigger: "axis" }),
      legend: legend(ctx, [costName, invoicedName], { selected: timelineSel }),
      grid: grid(ctx, 16, 56),
      xAxis: { type: "category", data: months, axisLabel: axisLabel(ctx) },
      yAxis: {
        type: "value",
        axisLabel: axisLabel(ctx, { formatter: (v: number) => fmtShort(v) }),
        splitLine: splitLine(ctx),
      },
      series: [
        line(costName, cost, chartTheme.categorical[0]),
        line(invoicedName, invoiced, chartTheme.categorical[1]),
      ],
    };
  }, [ctx, chartTheme, rows, startMonth, timelineSel, i18n.language, t, fmtShort]);

  const percentInvoiced = Math.round((totals.invoiced / totals.cost) * 100);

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
      >
        <ChartNote>
          {t("buildCost.charts.totalShown", { amount: fmtShort(providersShown) })}
        </ChartNote>
      </ChartCard>
      <ChartCard
        title={t(
          grouped ? "buildCost.charts.perGroupTitle" : "buildCost.charts.perInitiativeTitle",
        )}
        subtitle={t("buildCost.charts.perInitiativeSubtitle")}
        option={initiativeOption}
        onLegendSelectChanged={onInitiativeSel}
      />
      {totals.cost > 0 ? (
        <ChartCard
          title={t("buildCost.charts.invoicedTitle")}
          subtitle={t("buildCost.charts.invoicedSubtitle")}
          option={invoicedDonut.option}
          onLegendSelectChanged={onInvoicedSel}
        >
          <ChartNote>
            {t("buildCost.charts.percentInvoiced", { percent: `${percentInvoiced}%` })}
          </ChartNote>
          {totals.overInvoiced > 0 && (
            <ChartNote>
              {t("buildCost.charts.overInvoiced", { amount: fmt.format(totals.overInvoiced) })}
            </ChartNote>
          )}
          {invoicedDonut.leftOut.length > 0 && (
            <ChartNote>
              {t("buildCost.charts.leftOut", { items: listLeftOut(invoicedDonut.leftOut) })}
            </ChartNote>
          )}
        </ChartCard>
      ) : (
        <Paper variant="outlined" sx={{ p: 2 }}>
          <Typography variant="subtitle2">{t("buildCost.charts.invoicedTitle")}</Typography>
          <Typography color="text.secondary" sx={{ mt: 1 }}>
            {t("buildCost.charts.noNetCost")}
          </Typography>
        </Paper>
      )}
      <Box sx={{ gridColumn: { md: "1 / -1" }, minWidth: 0 }}>
        <ChartCard
          title={t("buildCost.charts.timelineTitle")}
          subtitle={t("buildCost.charts.timelineSubtitle")}
          option={timelineOption}
          onLegendSelectChanged={onTimelineSel}
        />
      </Box>
    </Box>
  );
}

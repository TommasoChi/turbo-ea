/**
 * ProviderCostCharts: the three Provider charts of the Budget & Costs tab.
 * ECharts is stubbed; every assertion is about the option each chart is
 * handed and how a legend click changes it.
 */
import { beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import { ThemeProvider, createTheme } from "@mui/material/styles";
import type { ReactElement } from "react";
import { CHART_HIDDEN, CHART_CATEGORICAL, CHART_OTHER, COST_UNSPECIFIED } from "@/theme/tokens";
import { niceMax } from "@/components/charts/chrome";

/* eslint-disable @typescript-eslint/no-explicit-any -- an option tree is plain JSON a test digs into */
interface ChartProps {
  option: Record<string, any>;
  labelledBy?: string;
  devicePixelRatio?: number;
  onLegendSelectChanged?: (p: { name: string; selected: Record<string, boolean> }) => void;
}

const mocks = vi.hoisted(() => ({ charts: [] as ChartProps[] }));

vi.mock("@/components/charts/EChart", () => ({
  EXPORT_DPR: 2,
  default: (props: ChartProps) => {
    mocks.charts.push(props);
    return <div role="img" aria-labelledby={props.labelledBy} />;
  },
}));
vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("@/hooks/useIsRtl", () => import("@/test/hooks").then((m) => m.useIsRtlModule()));

import { hookState } from "@/test/hooks";
import ProviderCostCharts from "./ProviderCostCharts";
import { buildProviderCostModel, type ProviderCostRow } from "./providerCostModel";

const ref = (id: string, name: string) => ({ id, name, status: "OK" }) as never;
const A = ref("a", "Acme");
const B = ref("b", "Beta");
const P1 = ref("p1", "Prov One");
const P2 = ref("p2", "Prov Two");

const ROWS: ProviderCostRow[] = [
  { parent: A, provider: P1, actual: 600, invoiced: 300 },
  { parent: A, provider: P2, actual: 200, invoiced: 100 },
  { parent: B, provider: P1, actual: 100, invoiced: 50 },
];

const T1 = "Where does the cost go, by parent Provider";
const T2 = "Which Providers receive the money";
const T3 = "Are we invoiced as we spend?";

const theme = createTheme();
const wrap = (ui: ReactElement) => <ThemeProvider theme={theme}>{ui}</ThemeProvider>;

function show(
  props: Partial<React.ComponentProps<typeof ProviderCostCharts>> = {},
  rows: readonly ProviderCostRow[] = ROWS,
) {
  const element = (p: typeof props) => (
    <ProviderCostCharts
      model={buildProviderCostModel(rows)}
      budget={1200}
      providerSourceConfigured
      {...p}
    />
  );
  const view = render(wrap(element(props)));
  return { ...view, again: () => view.rerender(wrap(element(props))) };
}

/** The latest props of the chart whose visible title is `title`. */
const chart = (title: string): ChartProps => {
  const last = [...mocks.charts]
    .reverse()
    .find((c) => c.labelledBy && document.getElementById(c.labelledBy)?.textContent === title);
  if (!last) throw new Error(`no chart titled ${title}`);
  return last;
};

/** A legend click: ECharts reports every legend name with its new visibility. */
function click(title: string, hide: string[]) {
  const c = chart(title);
  const selected = Object.fromEntries(
    Object.keys(c.option.legend.selected).map((k) => [k, !hide.includes(k)]),
  );
  act(() => c.onLegendSelectChanged?.({ name: hide[0], selected }));
}

const CAT = CHART_CATEGORICAL.light;

beforeEach(() => {
  mocks.charts.length = 0;
  hookState.reset();
});

describe("ProviderCostCharts", () => {
  it("the donut has one slice per parent and the visible total in the centre", () => {
    show();
    const o = chart(T1).option;
    expect(o.series[0].type).toBe("pie");
    expect(o.series[0].radius).toEqual(["55%", "80%"]);
    expect(o.series[0].data.map((d: any) => [d.name, d.value])).toEqual([
      ["Acme", 800],
      ["Beta", 100],
    ]);
    expect(o.series[0].data[0].itemStyle.color).toBe(CAT[0]);
    expect(o.title.text).toBe("$900");
  });

  it("a legend click removes the slice from the centre total and survives a re-render", () => {
    const { again } = show();
    click(T1, ["Acme"]);
    expect(chart(T1).option.title.text).toBe("$100");
    expect(chart(T1).option.legend.selected).toEqual({ Acme: false, Beta: true });
    again();
    expect(chart(T1).option.legend.selected).toEqual({ Acme: false, Beta: true });
    expect(chart(T1).option.title.text).toBe("$100");
  });

  it("hiding every slice shows 0", () => {
    show();
    click(T1, ["Acme", "Beta"]);
    expect(chart(T1).option.title.text).toBe("$0");
  });

  it("a click in chart 1 hides nothing in charts 2 and 3", () => {
    show();
    click(T1, ["Acme"]);
    expect(Object.values(chart(T2).option.legend.selected)).toEqual([true, true]);
    expect(Object.values(chart(T3).option.legend.selected)).toEqual([true, true]);
  });

  it("bars carry one stacked series per parent with the parent colour", () => {
    show();
    const o = chart(T2).option;
    expect(o.yAxis.data).toEqual(["Prov One", "Prov Two"]);
    const series = o.series.filter((s: any) => s.name in { Acme: 1, Beta: 1 });
    expect(series.map((s: any) => [s.name, s.data, s.itemStyle.color, s.stack])).toEqual([
      ["Acme", [600, 200], CAT[0], "cost"],
      ["Beta", [100, 0], CAT[1], "cost"],
    ]);
    expect(o.legend.data).toEqual(["Acme", "Beta"]);
  });

  it("a legend click in chart 2 hides that parent in chart 2 only", () => {
    show();
    click(T2, ["Beta"]);
    expect(chart(T2).option.legend.selected).toEqual({ Acme: true, Beta: false });
    expect(chart(T3).option.legend.selected).toEqual({ Acme: true, Beta: true });
  });

  it("chart 3 stacks cost and invoiced by provider and keeps the budget line out of the legend", () => {
    show();
    const o = chart(T3).option;
    expect(o.xAxis.data).toEqual(["Cost", "Invoiced"]);
    const stacks = o.series.filter((s: any) => s.type === "bar");
    expect(stacks.map((s: any) => [s.name, s.data.map((d: any) => d.value ?? d)])).toEqual([
      ["Acme", [600, 300]],
      ["Acme", [200, 100]],
      ["Beta", [100, 50]],
    ]);
    expect(stacks.every((s: any) => s.stack === "total")).toBe(true);
    const budget = o.series.find((s: any) => s.markLine);
    expect(budget.markLine.data[0].yAxis).toBe(1200);
    expect(o.legend.data).toEqual(["Acme", "Beta"]);
    expect(o.legend.data).not.toContain(budget.name);
    expect(o.yAxis.max).toBe(niceMax(1200));
  });

  it("chart 3 names the provider in the tooltip and escapes the labels", () => {
    show({}, [{ parent: A, provider: ref("x", "<b>Evil</b>"), actual: 10, invoiced: 5 }]);
    const s = chart(T3).option.series.find((x: any) => x.type === "bar");
    const html: string = s.tooltip.formatter({ value: 10 });
    expect(html).toContain("&lt;b&gt;Evil&lt;/b&gt;");
    expect(html).toContain("Acme");
    expect(html).not.toContain("<b>");
  });

  it("chart 3 tooltip shows the cost and the invoiced amount of the segment", () => {
    show({}, [{ parent: A, provider: ref("x", "Evil <i>"), actual: 10, invoiced: 5 }]);
    const s = chart(T3).option.series.find((x: any) => x.type === "bar");
    const html: string = s.tooltip.formatter({ value: 10 });
    expect(html).toBe("Evil &lt;i&gt; · Acme<br/>Cost: $10<br/>Invoiced: $5");
  });

  it("a parent named like the budget line is told apart and its legend entry never hides the budget line", () => {
    show({}, [{ parent: ref("b", "Budget"), provider: P1, actual: 50, invoiced: 0 }]);
    click(T3, ["Budget (2)"]);
    const o = chart(T3).option;
    expect(o.legend.data).toEqual(["Budget (2)"]);
    const budget = o.series.find((s: any) => s.markLine);
    expect(budget.name).toBeUndefined();
    expect(Object.keys(o.legend.selected)).not.toContain(budget.name);
    expect(budget.markLine.data[0].label.formatter).toBe("Budget");
  });

  it("chart 2 tooltip lists only the parents with a cost in the bar", () => {
    show();
    const fmt = chart(T2).option.tooltip.formatter;
    const html: string = fmt([
      { seriesName: "Acme", value: 100, marker: "" },
      { seriesName: "Be<ta", value: 0, marker: "" },
    ].map((p) => ({ ...p, axisValueLabel: "Prov <One>" })));
    expect(html).toContain("Prov &lt;One&gt;");
    expect(html).toContain("Acme");
    expect(html).toContain("$100");
    expect(html).not.toContain("Be");
  });

  it("chart 3 axis follows the visible stacks: no max above a budget the columns pass, a max when everything is hidden", () => {
    show({ budget: 500 });
    expect(chart(T3).option.yAxis.max).toBeUndefined();
    click(T3, ["Acme", "Beta"]);
    expect(chart(T3).option.yAxis.max).toBe(niceMax(500));
    expect(chart(T3).option.yAxis.max).toBeGreaterThanOrEqual(500);
    const budget = chart(T3).option.series.find((s: any) => s.markLine);
    expect(budget.markLine.data[0].yAxis).toBe(500);
  });

  it("no budget draws no budget line", () => {
    show({ budget: 0 });
    expect(chart(T3).option.series.some((s: any) => s.markLine)).toBe(false);
  });

  it("two Providers with the same name get distinct legend labels", () => {
    show({}, [
      { parent: ref("a1", "Same"), provider: P1, actual: 50, invoiced: 0 },
      { parent: ref("a2", "Same"), provider: P2, actual: 40, invoiced: 0 },
    ]);
    const names = chart(T1).option.series[0].data.map((d: any) => d.name);
    expect(names).toEqual(["Same", "Same (2)"]);
    click(T1, ["Same (2)"]);
    expect(chart(T1).option.title.text).toBe("$50");
  });

  it("a Provider named Other is told apart from the Other bucket", () => {
    const parents = Array.from({ length: 7 }, (_, i) => ref(`q${i}`, i === 0 ? "Other" : `Q${i}`));
    show(
      {},
      parents.map((parent, i) => ({ parent, provider: P1, actual: 100 - i, invoiced: 0 })),
    );
    const names = chart(T1).option.series[0].data.map((d: any) => d.name);
    expect(new Set(names).size).toBe(names.length);
    expect(names).toContain("Other");
    expect(names).toContain("Other (2)");
  });

  it("special entries take their token colour", () => {
    show({}, [
      { parent: null, provider: P1, actual: 10, invoiced: 0 },
      { parent: { id: null, name: "", status: "UNAVAILABLE" } as never, provider: P1, actual: 5, invoiced: 0 },
    ]);
    const data = chart(T1).option.series[0].data;
    expect(data.map((d: any) => [d.name, d.itemStyle.color])).toEqual([
      ["Unspecified", COST_UNSPECIFIED.light],
      ["Provider not visible", CHART_HIDDEN.light],
    ]);
    expect(CHART_OTHER.light).not.toBe(CHART_HIDDEN.light);
  });

  it("segments of an excluded parent are drawn outside the legend in the hidden colour", () => {
    const rows: ProviderCostRow[] = [
      ...ROWS,
      { parent: ref("c", "Credit"), provider: P1, actual: -50, invoiced: 0 },
    ];
    show({}, rows);
    const o2 = chart(T2).option;
    const out = o2.series.find((s: any) => !o2.legend.data.includes(s.name) && s.type === "bar");
    expect(out.itemStyle.color).toBe(CHART_HIDDEN.light);
    expect(out.data).toEqual([-50, 0]);
    const o3 = chart(T3).option;
    const out3 = o3.series.find(
      (s: any) => s.type === "bar" && !o3.legend.data.includes(s.name),
    );
    expect(out3.itemStyle.color).toBe(CHART_HIDDEN.light);
  });

  it("no Provider source replaces charts 1 and 2 with a line and still draws chart 3", () => {
    show({ providerSourceConfigured: false });
    expect(screen.getByText(/No Provider source is configured/)).toBeInTheDocument();
    expect(screen.queryByText(T1)).not.toBeInTheDocument();
    expect(screen.queryByText(T2)).not.toBeInTheDocument();
    expect(screen.getByText(T3)).toBeInTheDocument();
  });

  it("no cost shows the empty line", () => {
    show({}, []);
    expect(screen.getByText("No cost recorded yet.")).toBeInTheDocument();
    expect(mocks.charts).toHaveLength(0);
  });

  it("a total of zero or less shows the empty line", () => {
    show({}, [{ parent: A, provider: P1, actual: 0, invoiced: 0 }]);
    expect(screen.getByText("No cost recorded yet.")).toBeInTheDocument();
  });

  it("excluded groups are listed under their chart", () => {
    show({}, [
      ...ROWS,
      { parent: ref("c", "Credit"), provider: ref("d", "Refunder"), actual: -50, invoiced: 0 },
    ]);
    expect(screen.getAllByText(/Not drawn \(net cost 0 or less\): Credit/)).toHaveLength(1);
    expect(screen.getAllByText(/Not drawn \(net cost 0 or less\): Refunder/)).toHaveLength(1);
  });

  it("readOnly disables legend selection, draws at the export scale and marks the export units", () => {
    const { container } = show({ readOnly: true });
    for (const t of [T1, T2, T3]) {
      expect(chart(t).option.legend.selectedMode).toBe(false);
      expect(chart(t).devicePixelRatio).toBe(2);
    }
    expect(container.querySelectorAll("[data-export-keep]").length).toBeGreaterThanOrEqual(2);
    expect(container.querySelectorAll("[data-export-heading]")).toHaveLength(3);
  });

  it("on screen the legends select and the DPR is the screen's", () => {
    show();
    expect(chart(T1).option.legend.selectedMode).not.toBe(false);
    expect(chart(T1).devicePixelRatio).toBeUndefined();
  });
});

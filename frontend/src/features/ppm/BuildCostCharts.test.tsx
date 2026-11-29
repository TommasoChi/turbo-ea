/* eslint-disable @typescript-eslint/no-explicit-any -- an option tree is plain JSON a test digs into */

import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { BuildCostInitiative, BuildCostRow } from "@/types";

interface ChartProps {
  style?: Record<string, unknown>;
  option: any;
  labelledBy?: string;
  onLegendSelectChanged?: (p: { name: string; selected: Record<string, boolean> }) => void;
}

const mocks = vi.hoisted(() => ({ charts: [] as any[] }));

vi.mock("@/hooks/useCurrency", () => import("@/test/hooks").then((m) => m.useCurrencyModule()));
vi.mock("@/hooks/useIsRtl", () => import("@/test/hooks").then((m) => m.useIsRtlModule()));
vi.mock("@/components/charts/EChart", () => ({
  default: (props: ChartProps) => {
    mocks.charts.push(props);
    return <div role="img" aria-labelledby={props.labelledBy} />;
  },
}));

import { hookState } from "@/test/hooks";
import { buildCostTotals, OTHER, UNSPECIFIED } from "./buildCostModel";
import BuildCostCharts from "./BuildCostCharts";

const TITLES = {
  parent: "Where does the cost go, by parent Provider",
  providers: "Which Providers receive the money",
  perInitiative: "Budget vs Cost vs Invoiced per initiative",
  perGroup: "Budget vs Cost vs Invoiced per group",
  invoiced: "Cost vs invoiced",
  timeline: "Cost and invoicing over the fiscal year",
};

const chartTitled = (title: string): ChartProps => {
  const found = [...mocks.charts]
    .reverse()
    .find((c) => c.labelledBy && document.getElementById(c.labelledBy)?.textContent === title);
  if (!found) throw new Error(`no chart titled ${title}`);
  return found;
};

let seq = 0;
function row(over: Partial<BuildCostRow> & { kind: BuildCostRow["kind"] }): BuildCostRow {
  seq += 1;
  return {
    id: `r${seq}`,
    initiative_id: "i1",
    category: "capex",
    amount: 0,
    fiscal_year: 2026,
    date: "2026-01-15",
    parent_provider_id: null,
    parent_provider_name: null,
    provider_id: null,
    provider_name: null,
    ...over,
  };
}
const cost = (
  amount: number,
  provider: [string, string] | null,
  parent: [string, string] | null = provider,
) =>
  row({
    kind: "cost",
    amount,
    provider_id: provider?.[0] ?? null,
    provider_name: provider?.[1] ?? null,
    parent_provider_id: parent?.[0] ?? null,
    parent_provider_name: parent?.[1] ?? null,
  });

const ini = (id: string, over: Partial<BuildCostInitiative> = {}): BuildCostInitiative => ({
  id,
  name: `Init ${id}`,
  group_id: null,
  group_name: null,
  lifetime_budget: 0,
  lifetime_cost: 0,
  undated_cost: 0,
  completion: null,
  ...over,
});

const ALPHA: [string, string] = ["a", "Alpha"];
const BETA: [string, string] = ["b", "Beta"];
const GAMMA: [string, string] = ["g", "Gamma"];

const ROWS = [cost(100, ALPHA), cost(50, BETA)];
const INITIATIVES = [ini("i1")];

function renderCharts(
  rows: BuildCostRow[] = ROWS,
  initiatives: BuildCostInitiative[] = INITIATIVES,
  grouped = false,
) {
  const ui = (r: BuildCostRow[]) => (
    <BuildCostCharts
      rows={r}
      initiatives={initiatives}
      totals={buildCostTotals(r, initiatives)}
      grouped={grouped}
      startMonth={1}
    />
  );
  const view = render(ui(rows));
  return { ...view, redraw: (r: BuildCostRow[]) => view.rerender(ui(r)) };
}

const select = (title: string, selected: Record<string, boolean>) =>
  act(() => chartTitled(title).onLegendSelectChanged?.({ name: "", selected }));

beforeEach(() => {
  hookState.reset();
  mocks.charts.length = 0;
  seq = 0;
});

describe("BuildCostCharts", () => {
  it("each chart has its KPI subtitle", () => {
    renderCharts();
    for (const title of [
      TITLES.parent,
      TITLES.providers,
      TITLES.perInitiative,
      TITLES.invoiced,
      TITLES.timeline,
    ]) {
      expect(chartTitled(title)).toBeDefined();
    }
    for (const kpi of [
      /Total cost allocated.*parent Provider/i,
      /Total cost allocated.*each Provider/i,
      /Budget allocated.*Total cost allocated.*Total invoiced/i,
      /Total invoiced.*Total cost allocated/i,
      /cumulative/i,
    ]) {
      expect(screen.getByText(kpi)).toBeInTheDocument();
    }
  });

  it("the parent donut centre is the total cost and drops a hidden slice", () => {
    renderCharts();
    expect(chartTitled(TITLES.parent).option.title.text).toBe("$150");
    select(TITLES.parent, { a: true, b: false });
    expect(chartTitled(TITLES.parent).option.title.text).toBe("$100");
  });

  it("hiding every slice shows 0 and the selection survives new rows", () => {
    const { redraw } = renderCharts();
    select(TITLES.parent, { a: false, b: false });
    expect(chartTitled(TITLES.parent).option.title.text).toBe("$0");
    redraw([cost(120, ALPHA), cost(60, BETA)]);
    const option = chartTitled(TITLES.parent).option;
    expect(option.title.text).toBe("$0");
    expect(option.legend.selected).toEqual({ a: false, b: false });
  });

  it("a Provider with a net of zero or below is left out of the donut and listed in the note", () => {
    renderCharts([...ROWS, cost(-30, GAMMA)]);
    const names = chartTitled(TITLES.parent).option.series[0].data.map((d: any) => d.name);
    expect(names).toEqual(["a", "b"]);
    expect(screen.getByText(/Gamma/)).toHaveTextContent("$-30");
  });

  it("two Providers with the same name, and one named Other, keep separate legend entries", () => {
    const acme1: [string, string] = ["x", "Acme"];
    const acme2: [string, string] = ["y", "Acme"];
    const other: [string, string] = ["z", "Other"];
    renderCharts([cost(100, acme1), cost(60, acme2), cost(40, other), cost(5, null)]);
    for (const title of [TITLES.parent, TITLES.providers]) {
      const { legend } = chartTitled(title).option;
      expect(legend.data).toEqual(["x", "y", "z", UNSPECIFIED]);
      expect(["x", "y", "z", UNSPECIFIED].map(legend.formatter)).toEqual([
        "Acme",
        "Acme",
        "Other",
        "Unspecified",
      ]);
    }
    select(TITLES.parent, { x: false, y: true, z: true, [UNSPECIFIED]: true });
    expect(chartTitled(TITLES.parent).option.title.text).toBe("$105");
    select(TITLES.providers, { x: true, y: false, z: true, [UNSPECIFIED]: true });
    expect(screen.getByText("Total shown: $145")).toBeInTheDocument();
  });

  it("the legend tooltip shows the Provider label, escaped, not its id", () => {
    renderCharts([cost(100, ["x", "<b>Acme</b>"])]);
    for (const title of [TITLES.parent, TITLES.providers]) {
      const { tooltip } = chartTitled(title).option.legend;
      expect(tooltip.show).toBe(true);
      expect(tooltip.formatter({ name: "x" })).toBe("&lt;b&gt;Acme&lt;/b&gt;");
    }
  });

  it("the Provider tooltip shows the label and escapes it", () => {
    renderCharts([cost(100, ["x", "<b>Acme</b>"])]);
    const { formatter } = chartTitled(TITLES.providers).option.tooltip;
    expect(formatter({ seriesName: "x", value: 100, marker: "" })).toBe(
      " &lt;b&gt;Acme&lt;/b&gt;: $100",
    );
  });

  it("the Provider bars have one legend entry per Provider and Other and Unspecified", () => {
    const eight = Array.from({ length: 8 }, (_, i): [string, string] => [`p${i}`, `Prov ${i}`]);
    renderCharts([...eight.map((p, i) => cost(100 - i, p)), cost(5, null)]);
    const option = chartTitled(TITLES.providers).option;
    const names = option.series.map((s: any) => s.name);
    expect(names).toEqual(["p0", "p1", "p2", "p3", "p4", "p5", OTHER, UNSPECIFIED]);
    expect(option.legend.data).toEqual(names);
    expect(names.map(option.legend.formatter)).toEqual([
      "Prov 0",
      "Prov 1",
      "Prov 2",
      "Prov 3",
      "Prov 4",
      "Prov 5",
      "Other",
      "Unspecified",
    ]);
    expect(new Set(option.series.map((s: any) => s.stack)).size).toBe(1);
  });

  it("the Provider bars caption follows the visible series", () => {
    renderCharts();
    expect(screen.getByText("Total shown: $150")).toBeInTheDocument();
    select(TITLES.providers, { a: false, b: true });
    expect(screen.getByText("Total shown: $50")).toBeInTheDocument();
  });

  it("the per-initiative chart shows groups and Other when grouped", () => {
    const groups = Array.from({ length: 11 }, (_, i) =>
      ini(`i${i}`, { group_id: `g${i}`, group_name: `Group ${i}` }),
    );
    const rows = groups.map((g, i) => row({ kind: "cost", initiative_id: g.id, amount: 100 - i }));
    renderCharts(rows, groups, true);
    const option = chartTitled(TITLES.perGroup).option;
    expect(option.xAxis.data).toHaveLength(11);
    expect(option.xAxis.data[0]).toBe("Group 0");
    expect(option.xAxis.data[10]).toBe("Other");
    const budget = option.series.find((s: any) => s.name === "Budget");
    expect(budget.type).toBe("scatter");
    expect(budget.symbol).toBe("rect");
  });

  it("the over-invoiced note shows the excess and leaves out a still-to-invoice of 0", () => {
    renderCharts([cost(100, ALPHA), row({ kind: "invoice", amount: 130 })]);
    expect(screen.getByText(/over-invoiced/i)).toHaveTextContent("$30");
    expect(screen.getByText("130% invoiced")).toBeInTheDocument();
    const data = chartTitled(TITLES.invoiced).option.series[0].data;
    expect(data.map((d: any) => d.name)).toEqual(["Invoiced"]);
    expect(screen.queryByText(/Left out/)).not.toBeInTheDocument();
  });

  it("a fully invoiced cost lists a still-to-invoice of 0 and has no over-invoiced note", () => {
    renderCharts([cost(100, ALPHA), row({ kind: "invoice", amount: 100 })]);
    const data = chartTitled(TITLES.invoiced).option.series[0].data;
    expect(data.map((d: any) => d.name)).toEqual(["Invoiced"]);
    expect(screen.getByText(/Left out/)).toHaveTextContent("Still to invoice: $0");
    expect(screen.queryByText(/over-invoiced/i)).not.toBeInTheDocument();
    expect(screen.getByText("100% invoiced")).toBeInTheDocument();
  });

  it("an Invoiced of 0 is left out of the donut and listed in the note", () => {
    renderCharts([cost(100, ALPHA)]);
    const data = chartTitled(TITLES.invoiced).option.series[0].data;
    expect(data.map((d: any) => d.name)).toEqual(["Still to invoice"]);
    expect(screen.getByText(/Left out/)).toHaveTextContent("Invoiced: $0");
    expect(screen.getByText("0% invoiced")).toBeInTheDocument();
  });

  it("a net invoiced below zero is left out of the donut and listed in the note", () => {
    renderCharts([cost(100, ALPHA), row({ kind: "invoice", amount: -20 })]);
    const data = chartTitled(TITLES.invoiced).option.series[0].data;
    expect(data.map((d: any) => d.name)).toEqual(["Still to invoice"]);
    expect(screen.getByText(/Left out/)).toHaveTextContent("Invoiced: $-20");
  });

  it.each([
    [100, 300, "33% invoiced"],
    [200, 300, "67% invoiced"],
  ])("invoiced %s of a cost of %s reads %s", (invoiced, costAmount, caption) => {
    renderCharts([cost(costAmount, ALPHA), row({ kind: "invoice", amount: invoiced })]);
    expect(screen.getByText(caption)).toBeInTheDocument();
  });

  it("the invoiced caption follows the totals prop, not a recount of the rows", () => {
    const rows = [cost(10, ALPHA)];
    render(
      <BuildCostCharts
        rows={rows}
        initiatives={INITIATIVES}
        totals={{ ...buildCostTotals(rows, INITIATIVES), cost: 300, invoiced: 100 }}
        grouped={false}
        startMonth={1}
      />,
    );
    expect(screen.getByText("33% invoiced")).toBeInTheDocument();
  });

  it.each([-20, 0])("cost vs invoiced shows the message when the net cost is %s", (amount) => {
    renderCharts([cost(amount, ALPHA), row({ kind: "invoice", amount: 10 })]);
    expect(screen.getByText(/no net cost/i)).toBeInTheDocument();
    expect(screen.getByText(/Total invoiced against Total cost allocated/)).toBeInTheDocument();
    expect(() => chartTitled(TITLES.invoiced)).toThrow();
  });

  it("a Provider has the same colour in the donut and the bars", () => {
    renderCharts();
    const donut = chartTitled(TITLES.parent).option.series[0].data.find(
      (d: any) => d.name === "b",
    );
    const bars = chartTitled(TITLES.providers).option.series.find((s: any) => s.name === "b");
    expect(donut.itemStyle.color).toBe(bars.itemStyle.color);
    expect(donut.itemStyle.color).toBeTruthy();
  });

  it("the timeline draws two cumulative circle lines labelled with short month names", () => {
    renderCharts([cost(10, ALPHA), row({ kind: "invoice", amount: 4 })]);
    const option = chartTitled(TITLES.timeline).option;
    expect(option.series.map((s: any) => [s.name, s.symbol, s.data[11]])).toEqual([
      ["Cost", "circle", 10],
      ["Invoiced", "circle", 4],
    ]);
    expect(option.xAxis.data).toHaveLength(12);
    expect(option.xAxis.data[0]).toBe("Jan");
  });

  it("the timeline starts at the fiscal-year start month", () => {
    const rows = [
      row({ kind: "cost", amount: 10, date: "2026-07-10" }),
      row({ kind: "cost", amount: 5, date: "2027-06-05" }),
    ];
    render(
      <BuildCostCharts
        rows={rows}
        initiatives={INITIATIVES}
        totals={buildCostTotals(rows, INITIATIVES)}
        grouped={false}
        startMonth={7}
      />,
    );
    const option = chartTitled(TITLES.timeline).option;
    expect(option.xAxis.data[0]).toBe("Jul");
    expect(option.xAxis.data[11]).toBe("Jun");
    const costLine = option.series[0].data;
    expect([costLine[0], costLine[10], costLine[11]]).toEqual([10, 10, 15]);
  });

  it("mirrors the three category axes right-to-left", () => {
    hookState.isRtl = true;
    renderCharts();
    for (const title of [TITLES.providers, TITLES.perInitiative, TITLES.timeline]) {
      const { xAxis, yAxis } = chartTitled(title).option;
      expect(xAxis.inverse).toBe(true);
      expect(yAxis.position).toBe("right");
    }
  });

  it("keeps the category axes left-to-right otherwise", () => {
    renderCharts();
    const { xAxis, yAxis } = chartTitled(TITLES.providers).option;
    expect(xAxis.inverse).toBe(false);
    expect(yAxis.position).toBe("left");
  });

  describe("option contents", () => {
    const allCss = () =>
      Array.from(document.styleSheets)
        .flatMap((sheet) => Array.from(sheet.cssRules))
        .map((r) => r.cssText)
        .join("\n");
    const paperOf = (title: string) =>
      screen.getByText(title).closest(".MuiPaper-root") as HTMLElement;

    it("the donut draws a centred total and a pie ring with no slice labels", () => {
      renderCharts();
      const { title, series } = chartTitled(TITLES.parent).option;
      expect(title).toMatchObject({ left: "center", top: "38%" });
      expect(title.textStyle.fontSize).toBe(22);
      expect(title.textStyle.color).toBeTruthy();
      expect(title.textStyle.fontFamily).toBeTruthy();
      expect(series[0]).toMatchObject({
        type: "pie",
        radius: ["50%", "72%"],
        center: ["50%", "45%"],
        label: { show: false },
      });
    });

    it("the donut tooltips are per item and print marker, label and amount", () => {
      renderCharts();
      const parent = chartTitled(TITLES.parent).option.tooltip;
      const providers = chartTitled(TITLES.providers).option.tooltip;
      expect(parent.trigger).toBe("item");
      expect(providers.trigger).toBe("item");
      expect(parent.formatter({ name: "a", value: 100, marker: "M" })).toBe("M Alpha: $100");
      expect(parent.formatter({ name: "unknown", value: 5 })).toBe(" unknown: $5");
      expect(parent.formatter({ value: 5, marker: "M" })).toBe("M : $5");
      expect(providers.formatter({ seriesName: "b", value: 50, marker: "M" })).toBe("M Beta: $50");
      expect(providers.formatter({ value: 5 })).toBe(" : $5");
    });

    it("the Provider bars sit on a category x axis and a value y axis with money labels", () => {
      renderCharts();
      const { xAxis, yAxis } = chartTitled(TITLES.providers).option;
      expect(xAxis.type).toBe("category");
      expect(xAxis.data).toEqual(["Alpha", "Beta"]);
      expect(yAxis.type).toBe("value");
      expect(yAxis.axisLabel.formatter(5)).toBe("$5");
    });

    it("each Provider bar carries its value on its own row and nothing elsewhere", () => {
      renderCharts();
      const series = chartTitled(TITLES.providers).option.series;
      expect(series.map((s: any) => [s.type, s.stack, s.barMaxWidth])).toEqual([
        ["bar", "providers", 40],
        ["bar", "providers", 40],
      ]);
      expect(series[0].data).toEqual([100, null]);
      expect(series[1].data).toEqual([null, 50]);
    });

    it("the per-initiative chart is an axis tooltip with a shadow pointer and a legend", () => {
      renderCharts();
      const option = chartTitled(TITLES.perInitiative).option;
      expect(option.tooltip.trigger).toBe("axis");
      expect(option.tooltip.axisPointer).toEqual({ type: "shadow" });
      expect(option.legend.data).toEqual(["Budget", "Cost", "Invoiced"]);
      expect(option.xAxis.type).toBe("category");
      expect(option.yAxis.type).toBe("value");
      expect(option.yAxis.axisLabel.formatter(7)).toBe("$7");
    });

    it("the per-initiative series carry the budget, cost and invoiced figures", () => {
      const rows = [
        row({ kind: "budget", amount: 200, date: null }),
        cost(100, ALPHA),
        row({ kind: "invoice", amount: 40 }),
      ];
      renderCharts(rows);
      const series = chartTitled(TITLES.perInitiative).option.series;
      expect(series.map((s: any) => [s.name, s.type, s.data])).toEqual([
        ["Budget", "scatter", [200]],
        ["Cost", "bar", [100]],
        ["Invoiced", "bar", [40]],
      ]);
      expect(series[0].symbolSize).toEqual([28, 3]);
      const colors = series.map((s: any) => s.itemStyle.color);
      expect(colors.every(Boolean)).toBe(true);
      expect(new Set(colors).size).toBe(3);
    });

    it("the legend selection is kept in the options of the charts that toggle it", () => {
      renderCharts();
      select(TITLES.perInitiative, { Cost: false });
      expect(chartTitled(TITLES.perInitiative).option.legend.selected).toEqual({ Cost: false });
      select(TITLES.timeline, { Invoiced: false });
      expect(chartTitled(TITLES.timeline).option.legend.selected).toEqual({ Invoiced: false });
      select(TITLES.providers, { a: false });
      expect(chartTitled(TITLES.providers).option.legend.selected).toEqual({ a: false });
      select(TITLES.invoiced, { "Still to invoice": false });
      expect(chartTitled(TITLES.invoiced).option.legend.selected).toEqual({
        "Still to invoice": false,
      });
    });

    it("the timeline lines are circle lines with a coloured line and legend", () => {
      renderCharts([cost(10, ALPHA)]);
      const option = chartTitled(TITLES.timeline).option;
      expect(option.tooltip.trigger).toBe("axis");
      expect(option.legend.data).toEqual(["Cost", "Invoiced"]);
      expect(option.xAxis.type).toBe("category");
      expect(option.yAxis.axisLabel.formatter(3)).toBe("$3");
      for (const s of option.series) {
        expect(s.type).toBe("line");
        expect(s.itemStyle.color).toBeTruthy();
        expect(s.lineStyle.color).toBe(s.itemStyle.color);
      }
      expect(option.series[0].itemStyle.color).not.toBe(option.series[1].itemStyle.color);
    });

    it("the chart cards hold the chart at a fixed height", () => {
      renderCharts();
      expect(chartTitled(TITLES.parent).style).toEqual({ height: 280 });
    });

    it("new rows redraw every chart", () => {
      const { redraw } = renderCharts();
      redraw([cost(7, GAMMA)]);
      const slice = chartTitled(TITLES.parent).option.series[0].data[0];
      expect(slice).toMatchObject({ name: "g", value: 7 });
      expect(slice.itemStyle.color).toBeTruthy();
      expect(chartTitled(TITLES.providers).option.series.map((s: any) => s.name)).toEqual(["g"]);
      expect(chartTitled(TITLES.perInitiative).option.series[1].data).toEqual([7]);
      expect(chartTitled(TITLES.timeline).option.series[0].data[11]).toBe(7);
    });

    it("a new currency redraws the axes and the donut total", () => {
      const { redraw } = renderCharts();
      hookState.currency = { ...hookState.currency, symbol: "€" };
      redraw(ROWS);
      expect(chartTitled(TITLES.parent).option.title.text).toBe("€150");
      for (const title of [TITLES.providers, TITLES.perInitiative, TITLES.timeline]) {
        expect(chartTitled(title).option.yAxis.axisLabel.formatter(5)).toBe("€5");
      }
    });

    it("a Provider with an id and no name is shown as Unspecified", () => {
      renderCharts([
        row({
          kind: "cost",
          amount: 10,
          provider_id: "c",
          provider_name: "Child",
          parent_provider_id: "x",
          parent_provider_name: null,
        }),
      ]);
      const { legend } = chartTitled(TITLES.parent).option;
      expect(legend.data).toEqual(["x"]);
      expect(legend.formatter("x")).toBe("Unspecified");
      const bars = chartTitled(TITLES.providers).option;
      expect(bars.legend.data).toEqual(["c"]);
      expect(bars.legend.formatter("c")).toBe("Child");
    });

    it("the parent donut groups by the parent Provider and the bars by the effective one", () => {
      renderCharts([
        row({
          kind: "cost",
          amount: 10,
          provider_id: "c",
          provider_name: "Child",
          parent_provider_id: "p",
          parent_provider_name: "Parent",
        }),
      ]);
      expect(chartTitled(TITLES.parent).option.series[0].data.map((d: any) => d.name)).toEqual([
        "p",
      ]);
      expect(chartTitled(TITLES.providers).option.series.map((s: any) => s.name)).toEqual(["c"]);
    });

    it("the left-out note lists every Provider separated by a comma", () => {
      renderCharts([...ROWS, cost(-30, GAMMA), cost(-5, ["d", "Delta"])]);
      expect(screen.getByText(/Delta/)).toHaveTextContent("Delta: $-5, Gamma: $-30");
    });

    it("the cards, notes and the timeline row are laid out in a grid", () => {
      const { container } = renderCharts();
      expect(getComputedStyle(container.firstElementChild as Element).display).toBe("grid");
      const css = allCss();
      expect(css).toMatch(/grid-template-columns:\s*minmax\(0,\s*1fr\)/);
      expect(css).toMatch(/grid-template-columns:\s*repeat\(2,\s*minmax\(0,\s*1fr\)\)/);
      expect(css).toMatch(/grid-column:\s*1\s*\/\s*-1/);
    });

    it("a card pads its content and spaces its subtitle and notes", () => {
      renderCharts();
      expect(getComputedStyle(paperOf(TITLES.parent)).padding).toBe("16px");
      expect(getComputedStyle(paperOf(TITLES.parent)).minWidth).toBe("0");
      const subtitle = screen.getByText(/Total cost allocated.*parent Provider/i);
      expect(getComputedStyle(subtitle).marginBottom).toBe("8px");
      expect(getComputedStyle(screen.getByText("Total shown: $150")).marginTop).toBe("8px");
    });
  });
});

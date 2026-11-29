/* eslint-disable @typescript-eslint/no-explicit-any -- an option tree is plain JSON a test digs into */

import { act, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { BuildCostInitiative, BuildCostRow } from "@/types";

interface ChartProps {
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
    <BuildCostCharts rows={r} initiatives={initiatives} grouped={grouped} startMonth={1} />
  );
  const view = render(ui(rows));
  return { ...view, redraw: (r: BuildCostRow[]) => view.rerender(ui(r)) };
}

const select = (title: string, selected: Record<string, boolean>) =>
  act(() => chartTitled(title).onLegendSelectChanged?.({ name: "", selected }));

beforeEach(() => {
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
    select(TITLES.parent, { Alpha: true, Beta: false });
    expect(chartTitled(TITLES.parent).option.title.text).toBe("$100");
  });

  it("hiding every slice shows 0 and the selection survives new rows", () => {
    const { redraw } = renderCharts();
    select(TITLES.parent, { Alpha: false, Beta: false });
    expect(chartTitled(TITLES.parent).option.title.text).toBe("$0");
    redraw([cost(120, ALPHA), cost(60, BETA)]);
    const option = chartTitled(TITLES.parent).option;
    expect(option.title.text).toBe("$0");
    expect(option.legend.selected).toEqual({ Alpha: false, Beta: false });
  });

  it("a Provider with a net of zero or below is left out of the donut and listed in the note", () => {
    renderCharts([...ROWS, cost(-30, GAMMA)]);
    const names = chartTitled(TITLES.parent).option.series[0].data.map((d: any) => d.name);
    expect(names).toEqual(["Alpha", "Beta"]);
    expect(screen.getByText(/Gamma/)).toHaveTextContent("$-30");
  });

  it("the Provider bars have one legend entry per Provider and Other and Unspecified", () => {
    const eight = Array.from({ length: 8 }, (_, i): [string, string] => [`p${i}`, `Prov ${i}`]);
    renderCharts([...eight.map((p, i) => cost(100 - i, p)), cost(5, null)]);
    const option = chartTitled(TITLES.providers).option;
    const names = option.series.map((s: any) => s.name);
    expect(names).toEqual([
      "Prov 0",
      "Prov 1",
      "Prov 2",
      "Prov 3",
      "Prov 4",
      "Prov 5",
      "Other",
      "Unspecified",
    ]);
    expect(option.legend.data).toEqual(names);
    expect(new Set(option.series.map((s: any) => s.stack)).size).toBe(1);
  });

  it("the Provider bars caption follows the visible series", () => {
    renderCharts();
    expect(screen.getByText("Total shown: $150")).toBeInTheDocument();
    select(TITLES.providers, { Alpha: false, Beta: true });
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

  it("the over-invoiced note shows the excess", () => {
    renderCharts([cost(100, ALPHA), row({ kind: "invoice", amount: 130 })]);
    expect(screen.getByText(/over-invoiced/i)).toHaveTextContent("$30");
    expect(screen.getByText("130% invoiced")).toBeInTheDocument();
    const data = chartTitled(TITLES.invoiced).option.series[0].data;
    expect(data.find((d: any) => d.name === "Still to invoice").value).toBe(0);
  });

  it("cost vs invoiced shows the message when the net cost is zero or below", () => {
    renderCharts([cost(-20, ALPHA), row({ kind: "invoice", amount: 10 })]);
    expect(screen.getByText(/no net cost/i)).toBeInTheDocument();
    expect(() => chartTitled(TITLES.invoiced)).toThrow();
  });

  it("a Provider has the same colour in the donut and the bars", () => {
    renderCharts();
    const donut = chartTitled(TITLES.parent).option.series[0].data.find(
      (d: any) => d.name === "Beta",
    );
    const bars = chartTitled(TITLES.providers).option.series.find((s: any) => s.name === "Beta");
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
});

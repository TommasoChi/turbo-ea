import { describe, expect, it } from "vitest";
import { init, use as echartsUse } from "echarts/core";
import { SankeyChart } from "echarts/charts";
import { SVGRenderer } from "echarts/renderers";
import { buildEChartsChrome } from "@/components/charts/echartsTheme";
import { buildCostSankeyOption, type CostSankeyLinkIn, type CostSankeyNodeIn } from "./costSankeyOption";

echartsUse([SankeyChart, SVGRenderer]);

const chrome = buildEChartsChrome({
  mode: "light",
  text: { primary: "#111111", secondary: "#555555" },
  divider: "#dddddd",
  background: { paper: "#ffffff" },
  action: { hover: "#eeeeee" },
});

// One item feeding one group that feeds six cards: the cards column is full, the others are short.
const nodes: CostSankeyNodeIn[] = [
  { id: "item:lic", name: "Licences", type: "CostItem" },
  { id: "group:G", name: "G", type: "Group" },
  ...Array.from({ length: 6 }, (_, k) => ({ id: `c${k}`, name: `C${k}`, type: "Application" })),
];
const links: CostSankeyLinkIn[] = [
  { source: 0, target: 1, value: 60 },
  ...Array.from({ length: 6 }, (_, k) => ({ source: 1, target: 2 + k, value: 10 })),
];

describe("Sankey column centring", () => {
  const draw = (centerColumns: boolean) => {
    const chart = init(null, null, { renderer: "svg", ssr: true, width: 800, height: 450 });
    const option = buildCostSankeyOption(nodes, links, { chrome, isRtl: false, format: String }) as { series: { centerColumns?: boolean }[] };
    option.series[0].centerColumns = centerColumns;
    chart.setOption(option as never);
    return chart;
  };

  it("keeps the columns top-aligned when the series does not opt in", () => {
    const chart = draw(false);
    const data = (chart.getModel() as unknown as { getSeriesByIndex(i: number): { getData(): { getItemLayout(i: number): { y: number } } } }).getSeriesByIndex(0).getData();
    expect(data.getItemLayout(0).y).toBe(0);
    chart.dispose();
  });

  it("keeps the data order and centres a column shorter than the cards column", () => {
    const chart = draw(true);
    const data = (chart.getModel() as unknown as { getSeriesByIndex(i: number): { getData(): { getItemLayout(i: number): { y: number; dy: number } } } }).getSeriesByIndex(0).getData();
    const box = (i: number) => {
      const l = data.getItemLayout(i);
      return { top: l.y, bottom: l.y + l.dy };
    };
    const cards = [2, 3, 4, 5, 6, 7].map(box);
    const cardsMid = (cards[0].top + cards[5].bottom) / 2;
    for (const i of [0, 1]) expect((box(i).top + box(i).bottom) / 2).toBeCloseTo(cardsMid, 0);
    expect(cards.map((c) => c.top)).toEqual([...cards.map((c) => c.top)].sort((a, b) => a - b));
    chart.dispose();
  });
});

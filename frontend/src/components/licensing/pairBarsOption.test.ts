import { describe, expect, it } from "vitest";
import type { EChartsChrome } from "@/components/charts/echartsTheme";
import { type PairBar, type PairGroup, pairBarsOption, pairConsumption } from "./pairBarsOption";

const chrome = {
  mode: "light",
  fontFamily: "x",
  textPrimary: "black",
  textSecondary: "gray",
  divider: "silver",
  hover: "white",
  tooltipBackground: "white",
} as unknown as EChartsChrome;

const bar = (over: Partial<PairBar> & Pick<PairBar, "key" | "label">): PairBar => ({
  licensed: 0,
  actual: null,
  color: "hue",
  status: "No data",
  statusColor: "grey-status",
  pct: "",
  ...over,
});
const users: PairGroup = {
  metric: "users",
  label: "Users",
  status: "Over-licensed",
  statusColor: "red-status",
  pairs: [
    bar({
      key: "users:prod",
      label: "Prod",
      licensed: 100,
      actual: 80,
      color: "hue-a",
      status: "Compliant",
      statusColor: "green-status",
      pct: "80 %",
    }),
    bar({ key: "users:dev", label: "Dev <b>", licensed: 10, color: "hue-b" }),
    bar({
      key: "users:qa",
      label: "QA",
      licensed: 5,
      actual: 9,
      color: "hue-c",
      status: "Over",
      statusColor: "red-status",
      pct: "180 %",
    }),
    bar({ key: "users:none", label: "None", color: "hue-d" }),
    bar({
      key: "users:free",
      label: "Free",
      actual: 3,
      status: "Over",
      statusColor: "red-status",
      pct: "no license",
    }),
  ],
};
const installs: PairGroup = {
  metric: "installations",
  label: "Installations",
  status: "Compliant",
  statusColor: "green-status",
  pairs: [
    bar({
      key: "installations:prod",
      label: "Prod",
      licensed: 20,
      actual: 10,
      status: "Compliant",
    }),
  ],
};

/* eslint-disable @typescript-eslint/no-explicit-any -- an option tree is plain JSON a test digs into */
const opts = (over: Record<string, unknown> = {}) => ({
  selectedKey: null,
  chrome,
  isRtl: false,
  forecast: false,
  confirmed: true,
  licensedLabel: "Licensed",
  actualLabel: "Actual",
  availableLabel: "Available",
  noDataLabel: "No data",
  ...over,
});
const build = (groups: PairGroup[], over: Record<string, unknown> = {}): any =>
  pairBarsOption(groups, opts(over));

describe("pairBarsOption", () => {
  it("uses formatted decimal text on the bars and in the tooltip", () => {
    const group = {
      ...users,
      pairs: [
        {
          ...users.pairs[0],
          display: "€30.11 / €100.13",
          licensedDisplay: "€100.13",
          actualDisplay: "€30.11",
        },
      ],
    };
    const o = build([group]);
    expect(o.series[1].data[0].label.formatter()).toBe("€30.11 / €100.13");
    expect(o.tooltip.formatter({ seriesIndex: 0, dataIndex: 0 })).toContain("€100.13");
    expect(o.tooltip.formatter({ seriesIndex: 0, dataIndex: 0 })).toContain("€30.11");
  });

  it.each([
    [100, 80, 20],
    [100, 100, 0],
    [100, 120, 0],
    [0, 3, 0],
    [100, 0, 100],
  ])(
    "stacks licensed %i and actual %i as used plus available %i",
    (licensed, actual, available) => {
      const o = build([
        { ...users, pairs: [bar({ key: "users:prod", label: "Prod", licensed, actual })] },
      ]);
      const [used, free, allocation] = o.series;
      expect([used.name, free.name, allocation.name]).toEqual(["Actual", "Available", "Licensed"]);
      expect(used.stack).toBe(free.stack);
      expect(used.stack).toBeTruthy();
      expect(used.barWidth).toBe(free.barWidth);
      expect(used.barGap).not.toBe("-100%");
      expect([used.data[0].value, free.data[0].value]).toEqual([actual, available]);
      expect(used.data[0].value + free.data[0].value).toBe(Math.max(licensed, actual));
      expect(allocation.data[0].value).toBeNull();
    },
  );

  it("keeps missing actual unknown and Forecast planned, with no available segment", () => {
    const o = build([users]);
    expect(o.series[0].data.map((d: any) => d.value)).toEqual([80, null, 9, null, 3]);
    expect(o.series[1].data.map((d: any) => d.value)).toEqual([20, null, 0, null, 0]);
    expect(o.series[2].data.map((d: any) => d.value)).toEqual([null, 10, null, 0, null]);
    expect(o.series[2].data[1].itemStyle.color).toBe("gray");
    const forecast = build([users], { forecast: true });
    expect(forecast.series[0].data.every((d: any) => d.value === null)).toBe(true);
    expect(forecast.series[1].data.every((d: any) => d.value === null)).toBe(true);
    expect(forecast.series[2].data.map((d: any) => d.value)).toEqual([100, 10, 5, 0, 0]);
    const html = forecast.tooltip.formatter({ seriesIndex: 2, dataIndex: 0 });
    expect(html).toContain("Licensed: 100");
    expect(html).not.toContain("Actual:");
    expect(html).not.toContain("Available:");
  });

  it("gives each metric independent axes and maps every segment tooltip to its pair", () => {
    const o = build([users, installs]);
    expect(o.series).toHaveLength(6);
    expect(o.grid).toHaveLength(2);
    expect(o.series.map((s: any) => s.xAxisIndex)).toEqual([0, 0, 0, 1, 1, 1]);
    expect(o.series.map((s: any) => s.yAxisIndex)).toEqual([0, 0, 0, 1, 1, 1]);
    expect(o.series[0].stack).not.toBe(o.series[3].stack);
    expect(o.grid[1].top).toBeGreaterThan(o.grid[0].top + o.grid[0].height);
    for (const seriesIndex of [3, 4, 5]) {
      expect(o.tooltip.formatter({ seriesIndex, dataIndex: 0 })).toContain("Installations: Prod");
      expect(o.tooltip.formatter({ seriesIndex, dataIndex: 0 })).toContain("Available: 10");
    }
  });

  it("uses the shared axis label style on the category axis", () => {
    const label = build([users]).yAxis[0].axisLabel;
    expect(label).toMatchObject({ color: "gray", fontSize: 12, interval: 0 });
  });

  it("dims the pairs that are not selected, and nothing when none is", () => {
    const opacity = (o: any, s: number) => o.series[s].data.map((d: any) => d.itemStyle.opacity);
    const none = build([users]);
    expect(opacity(none, 1).slice(0, 4)).toEqual([0.35, 0.35, 0.35, 0.35]);
    expect(opacity(none, 0)[0]).toBe(1);
    expect(none.series[2].data[1].itemStyle).toEqual({ color: "gray", opacity: 0.35 });
    const sel = build([users], { selectedKey: "users:prod" });
    expect(opacity(sel, 0)[0]).toBe(1);
    expect(opacity(sel, 0)[2]).toBe(0.35);
    expect(opacity(sel, 1)[0]).toBe(0.35);
    expect(opacity(sel, 1)[1]).toBeLessThan(0.35);
    expect(sel.series[2].data[1].itemStyle).toEqual({ color: "gray", opacity: 0.12 });
  });

  it("fades an unconfirmed year, and the dimming of a pair still wins", () => {
    const opacity = (o: any, s: number) => o.series[s].data.map((d: any) => d.itemStyle.opacity);
    const unconfirmed = build([users], { confirmed: false });
    expect(opacity(unconfirmed, 1)[0]).toBeLessThan(0.35);
    expect(opacity(unconfirmed, 0)[0]).toBeLessThan(1);
    expect(unconfirmed.series[0].data[0].itemStyle).toEqual({ color: "hue-a", opacity: 0.55 });
    expect(unconfirmed.series[1].data[0].itemStyle).toEqual({ color: "hue-a", opacity: 0.2 });
    expect(unconfirmed.series[2].data[1].itemStyle).toEqual({ color: "gray", opacity: 0.2 });
    const both = build([users], { confirmed: false, selectedKey: "users:prod" });
    expect(opacity(both, 0)[1]).toBeLessThanOrEqual(opacity(both, 0)[0]);
    expect(opacity(both, 1)[1]).toBeLessThanOrEqual(opacity(unconfirmed, 1)[1]);
    expect(both.series[0].data[2].itemStyle).toEqual({ color: "hue-c", opacity: 0.35 });
    expect(both.series[1].data[2].itemStyle).toEqual({ color: "hue-c", opacity: 0.12 });
    expect(both.series[2].data[1].itemStyle).toEqual({ color: "gray", opacity: 0.12 });
  });

  it("prints the consumption, its percentage and the status colour at the end of the longer bar", () => {
    const o = build([users]);
    const label = (s: number, i: number) => {
      const l = o.series[s].data[i].label;
      return l?.show ? { text: l.formatter(), color: l.color } : null;
    };
    expect(label(0, 0)).toBeNull();
    expect(label(1, 0)).toEqual({ text: "80 / 100 (80 %)", color: "green-status" });
    expect(label(0, 2)).toEqual({ text: "9 / 5 (180 %)", color: "red-status" }); // actual past licensed
    expect(label(2, 1)).toEqual({ text: "— / 10", color: "grey-status" }); // licensed, no actual yet
    expect(label(2, 3)?.text).toBe("No data");
    expect(label(0, 4)?.text).toBe("3 / 0 (no license)");
  });

  it("the Forecast year prints the licensed count alone, in the neutral colour", () => {
    const o = build([users], { forecast: true });
    const l = o.series[2].data[1].label;
    expect(l.formatter()).toBe("10");
    expect(l.color).toBe("gray");
    expect(pairConsumption(users.pairs[0], opts({ forecast: true }))).toBe("100");
  });

  it("mirrors in RTL and appends the tooltip to the body", () => {
    const o = build([users], { isRtl: true });
    expect(o.xAxis[0].inverse).toBe(true);
    expect(o.series[1].data[0].label.position).toBe("left");
    expect(o.tooltip.appendTo).toBe("body");
  });

  it("escapes every label in the tooltip", () => {
    const o = build([users]);
    const html: string = o.tooltip.formatter({ seriesIndex: 0, dataIndex: 1 });
    expect(html).toContain("Dev &lt;b&gt;");
    expect(html).not.toContain("Dev <b>");
    expect(html).toContain("Users");
    expect(html).toContain("No data");
    expect(html).toContain("Licensed");
  });
});

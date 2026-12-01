import { describe, expect, it } from "vitest";
import type { EChartsChrome } from "@/components/charts/echartsTheme";
import { pairHistoryOption } from "./pairHistoryOption";

const chrome = {
  mode: "light",
  fontFamily: "x",
  textPrimary: "black",
  textSecondary: "gray",
  divider: "silver",
  hover: "white",
  tooltipBackground: "white",
} as unknown as EChartsChrome;

const rows = [
  { year: "FY25", licensed: 90, actual: 70, forecast: false },
  { year: "FY26", licensed: 100, actual: null, forecast: false },
  { year: "FY27", licensed: 100, actual: 55, forecast: true },
  { year: "FY28", licensed: null, actual: null, forecast: false },
];
/* eslint-disable @typescript-eslint/no-explicit-any -- an option tree is plain JSON a test digs into */
const build = (rtl = false): any =>
  pairHistoryOption(rows, {
    chrome,
    isRtl: rtl,
    color: "hue-a",
    licensedLabel: "Licensed",
    actualLabel: "Actual",
    availableLabel: "Available",
    forecastLabel: "Forecast",
  });

describe("pairHistoryOption", () => {
  it("stacks used and available columns, leaving unknown and Forecast allocation neutral", () => {
    const o = build();
    expect(o.xAxis.data).toEqual(["FY25", "FY26", "FY27 (Forecast)", "FY28"]);
    const [used, available, allocation] = o.series;
    expect([used.name, available.name, allocation.name]).toEqual([
      "Actual",
      "Available",
      "Licensed",
    ]);
    expect(used.data).toEqual([70, null, null, null]);
    expect(available.data).toEqual([20, null, null, null]);
    expect(allocation.data).toEqual([null, 100, 100, null]);
    expect(used.stack).toBe(available.stack);
    expect(allocation.stack).toBe(used.stack);
    expect(used.barWidth).toBe(available.barWidth);
    expect(used.barGap).not.toBe("-100%");
    expect(used.itemStyle.color).toBe("hue-a");
    expect(available.itemStyle.color).toBe("hue-a");
    expect(allocation.itemStyle.color).toBe("gray");
    expect(o.tooltip.appendTo).toBe("body");
    expect(o.tooltip.confine).toBe(false);
  });

  it.each([
    [100, 80, 20],
    [100, 100, 0],
    [100, 120, 0],
    [0, 3, 0],
    [100, 0, 100],
  ])("keeps licensed %i and actual %i additive with available %i", (licensed, actual, free) => {
    const o: any = pairHistoryOption([{ year: "FY25", licensed, actual, forecast: false }], {
      chrome,
      isRtl: false,
      color: "hue-a",
      licensedLabel: "Licensed",
      actualLabel: "Actual",
      availableLabel: "Available",
      forecastLabel: "Forecast",
    });
    expect(o.series[0].data).toEqual([actual]);
    expect(o.series[1].data).toEqual([free]);
    expect(o.series[2].data).toEqual([null]);
  });

  it("names Used, Available and the neutral allocation in a fixed legend", () => {
    const o = build();
    expect(o.legend.data).toEqual(["Actual", "Available", "Licensed"]);
    expect(o.legend.selectedMode).toBe(false);
  });

  it("tooltips show total licensed and used/available only when known, escaping labels", () => {
    const o: any = pairHistoryOption(
      [{ year: "<FY>", licensed: 100, actual: 80, forecast: false }, ...rows.slice(1)],
      {
        chrome,
        isRtl: false,
        color: "hue-a",
        licensedLabel: "<Licensed>",
        actualLabel: "Actual",
        availableLabel: "Available",
        forecastLabel: "Forecast",
      },
    );
    const html = o.tooltip.formatter([{ dataIndex: 0 }]);
    expect(html).toContain("&lt;FY&gt;");
    expect(html).toContain("&lt;Licensed&gt;: 100");
    expect(html).toContain("Actual: 80");
    expect(html).toContain("Available: 20");
    expect(o.tooltip.formatter([{ dataIndex: 1 }])).toContain("Available: —");
    expect(o.tooltip.formatter([{ dataIndex: 2 }])).not.toContain("Actual:");
    expect(o.tooltip.formatter([{ dataIndex: 3 }])).toBe("");
  });

  it("mirrors the year axis in RTL", () => {
    expect(build(true).xAxis.inverse).toBe(true);
  });
});

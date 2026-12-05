import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import { CATEGORICAL_COLORS } from "@/theme/tokens";
import { getReportTypeLabels, REPORT_TYPE_STYLE } from "./savedReportStyles";

describe("saved report styles", () => {
  it("styles a saved Building cost report and links it to its route", () => {
    expect(REPORT_TYPE_STYLE["build-cost"]).toEqual({
      icon: "request_quote",
      color: CATEGORICAL_COLORS[2],
      path: "/reports/build-cost",
    });
  });

  it("labels the saved types Building cost and Running costs", () => {
    const labels = getReportTypeLabels(i18n.getFixedT("en"));
    expect(labels["build-cost"]).toBe("Building cost");
    expect(labels.cost).toBe("Running costs");
  });
});

import { describe, it, expect } from "vitest";
import { CATEGORICAL_COLORS, STATUS_COLORS } from "@/theme/tokens";
import {
  COST_ITEM_TYPES,
  RENEWAL_NEAR_DAYS,
  costItemColorOf,
  isCostItemType,
  isRenewalNear,
  shortFiscalYear,
  withDerivedCostFields,
} from "./costItems";

describe("isRenewalNear", () => {
  const today = "2026-01-01";
  it("is near at 89 and 90 days, not at 91", () => {
    expect(RENEWAL_NEAR_DAYS).toBe(90);
    expect(isRenewalNear("2026-03-31", today)).toBe(true); // 89
    expect(isRenewalNear("2026-04-01", today)).toBe(true); // 90
    expect(isRenewalNear("2026-04-02", today)).toBe(false); // 91
  });
  it("flags a renewal already past, ignores a missing or malformed date", () => {
    expect(isRenewalNear("2025-12-01", today)).toBe(true);
    expect(isRenewalNear(null, today)).toBe(false);
    expect(isRenewalNear("nope", today)).toBe(false);
  });
});

describe("cost item types", () => {
  it("mirrors the backend list", () => {
    expect(COST_ITEM_TYPES).toEqual(["Application", "ITComponent"]);
    expect(isCostItemType("ITComponent")).toBe(true);
    expect(isCostItemType("Initiative")).toBe(false);
  });
  it("names a fiscal year FYnn", () => {
    expect(shortFiscalYear(2026)).toBe("FY26");
    expect(shortFiscalYear(2005)).toBe("FY05");
  });
  it("adds the derived total to the cost-item types only, once", () => {
    const m = withDerivedCostFields({ Application: ["riskScore"], Initiative: ["x"] });
    expect(m.Application).toEqual(["riskScore", "costTotalAnnual"]);
    expect(m.ITComponent).toEqual(["costTotalAnnual"]);
    expect(m.Initiative).toEqual(["x"]);
    expect(withDerivedCostFields(m).Application).toEqual(["riskScore", "costTotalAnnual"]);
  });
});

describe("costItemColorOf", () => {
  const catalogue = [
    { key: "lic", archived: false },
    { key: "old", archived: true },
    { key: "host", archived: false },
  ];
  it("colours an active item by its index among the active ones, in catalogue order", () => {
    const colorOf = costItemColorOf(catalogue);
    expect(colorOf("lic")).toBe(CATEGORICAL_COLORS[0]);
    expect(colorOf("host")).toBe(CATEGORICAL_COLORS[1]);
  });
  it("greys an archived or unknown item, and everything while the catalogue is missing", () => {
    const colorOf = costItemColorOf(catalogue);
    expect(colorOf("old")).toBe(STATUS_COLORS.neutral);
    expect(colorOf("nope")).toBe(STATUS_COLORS.neutral);
    expect(costItemColorOf(undefined)("lic")).toBe(STATUS_COLORS.neutral);
  });
  it("wraps around the palette", () => {
    const many = Array.from({ length: CATEGORICAL_COLORS.length + 1 }, (_, i) => ({ key: `k${i}`, archived: false }));
    expect(costItemColorOf(many)(`k${CATEGORICAL_COLORS.length}`)).toBe(CATEGORICAL_COLORS[0]);
  });
});

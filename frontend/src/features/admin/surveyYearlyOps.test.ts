import { describe, expect, it } from "vitest";
import i18n from "@/i18n";
import type { SurveyCostOp, SurveyLicenseOp } from "@/types";
import { describeCostOp, describeLicenseOp } from "./surveyYearlyOps";

const t = i18n.getFixedT("en", "admin");
const costCtx = {
  t,
  labelOf: (key: string) => `L:${key}`,
  fmt: (n: number) => `$${n}`,
  fmtDate: (iso: string) => `D[${iso}]`,
};
const licCtx = {
  t,
  labelOf: (metric: string, key: string) => `L:${metric}/${key}`,
  fmtNumber: (n: number) => `n${n}`,
};

describe("describeCostOp", () => {
  it("writes a changed amount as old → new", () => {
    const op: SurveyCostOp = {
      op: "set",
      year: 2026,
      key: "hosting",
      amount: 120,
      renewal_date: null,
      old: { amount: 100, renewal_date: null },
    };
    expect(describeCostOp(op, costCtx)).toBe("FY26 · L:hosting: $100 → $120");
  });

  it("writes a set with no old value as added", () => {
    const op: SurveyCostOp = {
      op: "set",
      year: 2026,
      key: "hosting",
      amount: 120,
      renewal_date: null,
      old: null,
    };
    expect(describeCostOp(op, costCtx)).toBe("FY26 · L:hosting: added $120");
  });

  it("shows the renewal date on an added cost that carries one", () => {
    const op: SurveyCostOp = {
      op: "set",
      year: 2026,
      key: "hosting",
      amount: 120,
      renewal_date: "2026-12-31",
      old: null,
    };
    expect(describeCostOp(op, costCtx)).toBe("FY26 · L:hosting: added $120, renewal D[2026-12-31]");
  });

  it("writes a remove with the amount it drops", () => {
    const op: SurveyCostOp = {
      op: "remove",
      year: 2027,
      key: "support",
      old: { amount: 40, renewal_date: null },
    };
    expect(describeCostOp(op, costCtx)).toBe("FY27 · L:support: removed (was $40)");
  });

  it("appends the renewal date when the set changes it", () => {
    const op: SurveyCostOp = {
      op: "set",
      year: 2026,
      key: "hosting",
      amount: 100,
      renewal_date: "2026-12-31",
      old: { amount: 100, renewal_date: "2026-06-30" },
    };
    expect(describeCostOp(op, costCtx)).toBe("FY26 · L:hosting: $100 → $100, renewal D[2026-12-31]");
  });

  it("writes a cleared renewal date as a dash, and leaves an unchanged one out", () => {
    const base = { op: "set", year: 2026, key: "hosting", amount: 100 } as const;
    expect(
      describeCostOp(
        { ...base, renewal_date: null, old: { amount: 100, renewal_date: "2026-06-30" } },
        costCtx,
      ),
    ).toBe("FY26 · L:hosting: $100 → $100, renewal —");
    expect(
      describeCostOp(
        { ...base, renewal_date: "2026-06-30", old: { amount: 90, renewal_date: "2026-06-30" } },
        costCtx,
      ),
    ).toBe("FY26 · L:hosting: $90 → $100");
  });

  it("writes a remove with no old value with a dash", () => {
    const op: SurveyCostOp = { op: "remove", year: 2027, key: "support", old: null };
    expect(describeCostOp(op, costCtx)).toBe("FY27 · L:support: removed (was —)");
  });

  it("writes a confirm as the year", () => {
    expect(describeCostOp({ op: "confirm", year: 2026 }, costCtx)).toBe("FY26: year confirmed");
  });

  it("writes a copy to Forecast", () => {
    const op: SurveyCostOp = { op: "copy_to_forecast", year: 2026, key: "hosting" };
    expect(describeCostOp(op, costCtx)).toBe("FY26 · L:hosting: copied to Forecast");
  });
});

describe("describeLicenseOp", () => {
  it("writes licensed / actual, old → new", () => {
    const op: SurveyLicenseOp = {
      op: "set",
      year: 2026,
      metric: "users",
      key: "admin",
      licensed: 120,
      actual: 95,
      old: { licensed: 100, actual: 80 },
    };
    expect(describeLicenseOp(op, licCtx)).toBe("FY26 · L:users/admin: n100 / n80 → n120 / n95");
  });

  it("writes a missing actual as a dash", () => {
    const op: SurveyLicenseOp = {
      op: "set",
      year: 2026,
      metric: "users",
      key: "admin",
      licensed: 120,
      actual: null,
      old: null,
    };
    expect(describeLicenseOp(op, licCtx)).toBe("FY26 · L:users/admin: added n120 / —");
  });

  it("writes a remove with the pair it drops", () => {
    const op: SurveyLicenseOp = {
      op: "remove",
      year: 2026,
      metric: "users",
      key: "admin",
      old: { licensed: 10, actual: null },
    };
    expect(describeLicenseOp(op, licCtx)).toBe("FY26 · L:users/admin: removed (was n10 / —)");
  });

  it("formats numbers with the formatter it is given, not the browser locale", () => {
    const op: SurveyLicenseOp = {
      op: "set",
      year: 2026,
      metric: "users",
      key: "admin",
      licensed: 12345,
      actual: 1234,
      old: null,
    };
    const ctx = { ...licCtx, fmtNumber: (n: number) => new Intl.NumberFormat("de").format(n) };
    expect(describeLicenseOp(op, ctx)).toBe("FY26 · L:users/admin: added 12.345 / 1.234");
  });

  it("writes confirm and copy like the cost lines", () => {
    expect(describeLicenseOp({ op: "confirm", year: 2026 }, licCtx)).toBe("FY26: year confirmed");
    expect(
      describeLicenseOp({ op: "copy_to_forecast", year: 2026, metric: "users", key: "admin" }, licCtx),
    ).toBe("FY26 · L:users/admin: copied to Forecast");
  });
});

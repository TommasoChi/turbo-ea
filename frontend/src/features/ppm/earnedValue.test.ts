import { describe, expect, it } from "vitest";
import { combineEarnedValue, earnedValue } from "./earnedValue";

const NA = { ev: null, cpi: null, eac: null, vac: null };

describe("earnedValue", () => {
  it("the mockup example", () => {
    const r = earnedValue({ completion: 62, budget: 1_200_000, cost: 980_000 });
    expect(r.ev).toBeCloseTo(744_000, 6);
    expect(r.cpi).toBeCloseTo(0.759184, 6);
    expect(r.eac).toBeCloseTo(1_580_645.16, 2);
    expect(r.vac).toBeCloseTo(380_645.16, 2);
  });

  it("no work packages is n/a", () => {
    expect(earnedValue({ completion: null, budget: 100, cost: 50 })).toEqual(NA);
  });

  it("budget 0 or negative is n/a", () => {
    expect(earnedValue({ completion: 50, budget: 0, cost: 50 })).toEqual(NA);
    expect(earnedValue({ completion: 50, budget: -10, cost: 50 })).toEqual(NA);
  });

  it("cost 0 or negative is n/a", () => {
    expect(earnedValue({ completion: 50, budget: 100, cost: 0 })).toEqual(NA);
    expect(earnedValue({ completion: 50, budget: 100, cost: -5 })).toEqual(NA);
  });

  it("completion 0 gives cpi 0 and no eac", () => {
    expect(earnedValue({ completion: 0, budget: 100, cost: 50 })).toEqual({
      ev: 0,
      cpi: 0,
      eac: null,
      vac: null,
    });
  });
});

describe("combineEarnedValue", () => {
  it("sums EV over cost and budget of the included only", () => {
    const r = combineEarnedValue([
      { completion: 50, budget: 100, cost: 40 },
      { completion: 100, budget: 200, cost: 160 },
      { completion: null, budget: 999, cost: 999 },
    ]);
    // EV = 50 + 200 = 250; cost = 200; budget = 300
    expect(r.included).toBe(2);
    expect(r.excluded).toBe(1);
    expect(r.cpi).toBeCloseTo(1.25, 9);
    expect(r.eac).toBeCloseTo(240, 9);
    expect(r.vac).toBeCloseTo(-60, 9);
  });

  it("with nothing included is all n/a", () => {
    expect(combineEarnedValue([{ completion: null, budget: 1, cost: 1 }])).toEqual({
      cpi: null,
      eac: null,
      vac: null,
      included: 0,
      excluded: 1,
    });
    expect(combineEarnedValue([]).included).toBe(0);
  });

  it("with every completion 0 gives cpi 0 and no eac", () => {
    expect(
      combineEarnedValue([
        { completion: 0, budget: 100, cost: 10 },
        { completion: 0, budget: 50, cost: 20 },
      ]),
    ).toEqual({ cpi: 0, eac: null, vac: null, included: 2, excluded: 0 });
  });
});

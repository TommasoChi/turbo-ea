import { describe, expect, it } from "vitest";
import type { RadarCatalogue, RadarField } from "@/types";
import { DEFAULT_RADAR_STATE, effectiveRadarState, restoreRadarState } from "./radarState";

const field = (key: string, source: RadarField["source"]): RadarField => ({
  key,
  label: key,
  source,
  options: [],
});

const catalogue = (spokes: RadarField[]): RadarCatalogue => ({
  spoke_fields: spokes,
  series_fields: [
    field("category", "category"),
    field("budget:tier", "budget"),
    field("cost_item:kind", "cost_item"),
  ],
});

describe("effectiveRadarState", () => {
  it("defaults the spoke field to the first Initiative field, else Organization, else the first offered", () => {
    const withInitiative = catalogue([
      field("organization", "organization"),
      field("initiative:a", "initiative"),
    ]);
    expect(effectiveRadarState(DEFAULT_RADAR_STATE, withInitiative).spokeField).toBe(
      "initiative:a",
    );
    const organizationOnly = catalogue([
      field("provider", "provider"),
      field("organization", "organization"),
    ]);
    expect(effectiveRadarState(DEFAULT_RADAR_STATE, organizationOnly).spokeField).toBe(
      "organization",
    );
    expect(
      effectiveRadarState(DEFAULT_RADAR_STATE, catalogue([field("provider", "provider")]))
        .spokeField,
    ).toBe("provider");
  });

  it("an empty catalogue leaves the spoke field empty", () => {
    expect(effectiveRadarState(DEFAULT_RADAR_STATE, catalogue([])).spokeField).toBe("");
  });

  it("keeps a spoke field the catalogue offers and drops one it no longer does", () => {
    const c = catalogue([field("initiative:a", "initiative"), field("initiative:b", "initiative")]);
    expect(
      effectiveRadarState({ ...DEFAULT_RADAR_STATE, spokeField: "initiative:b" }, c).spokeField,
    ).toBe("initiative:b");
    expect(
      effectiveRadarState({ ...DEFAULT_RADAR_STATE, spokeField: "initiative:gone" }, c).spokeField,
    ).toBe("initiative:a");
  });

  it("sends a series field the measure does not offer to Category", () => {
    const c = catalogue([field("initiative:a", "initiative")]);
    const state = { ...DEFAULT_RADAR_STATE, seriesField: "cost_item:kind" };
    expect(effectiveRadarState({ ...state, measure: "cost" }, c).seriesField).toBe(
      "cost_item:kind",
    );
    expect(effectiveRadarState({ ...state, measure: "budget" }, c).seriesField).toBe("category");
    expect(
      effectiveRadarState({ ...state, seriesField: "budget:tier", measure: "budget" }, c)
        .seriesField,
    ).toBe("budget:tier");
    expect(effectiveRadarState({ ...state, seriesField: "unknown" }, c).seriesField).toBe(
      "category",
    );
  });
});

describe("Radar 2 series", () => {
  const c = catalogue([
    field("initiative:a", "initiative"),
    field("initiative:b", "initiative"),
    field("organization", "organization"),
  ]);

  it("offers the spoke fields: a pick the catalogue lists is kept, any other gives way", () => {
    const kept = { ...DEFAULT_RADAR_STATE, radar2Series: "organization" };
    expect(effectiveRadarState(kept, c).radar2Series).toBe("organization");
    // a series field of Radar 1 is not a spoke field
    const wrong = { ...DEFAULT_RADAR_STATE, radar2Series: "category" };
    expect(effectiveRadarState(wrong, c).radar2Series).not.toBe("category");
  });

  it("defaults to the first spoke field that is not the radial axes", () => {
    expect(effectiveRadarState(DEFAULT_RADAR_STATE, c).radar2Series).toBe("initiative:b");
    expect(
      effectiveRadarState({ ...DEFAULT_RADAR_STATE, spokeField: "initiative:b" }, c).radar2Series,
    ).toBe("initiative:a");
  });

  it("with one spoke field only, that field", () => {
    const one = catalogue([field("organization", "organization")]);
    expect(effectiveRadarState(DEFAULT_RADAR_STATE, one).radar2Series).toBe("organization");
    expect(effectiveRadarState(DEFAULT_RADAR_STATE, catalogue([])).radar2Series).toBe("");
  });
});

describe("restoreRadarState", () => {
  it("reads the selectors as saved, raw", () => {
    const saved = {
      spokeField: "initiative:gone",
      measure: "erp",
      seriesField: "cost_item:kind",
      scale1: "subtotal",
      radar2Series: "provider",
      radar2Scale: "subtotal",
    };
    expect(restoreRadarState(saved)).toEqual(saved);
  });

  it("maps a saved invoiced measure to ERP, and reads the measure Radar 1 saved before it was shared", () => {
    expect(restoreRadarState({ measure: "invoiced" })).toMatchObject({ measure: "erp" });
    expect(restoreRadarState({ measure1: "budget" })).toMatchObject({ measure: "budget" });
  });

  it("ignores the old Radar 2 state: its measure and scale give the defaults", () => {
    const old = restoreRadarState({ measure2: "erp", scale2: "subtotal" });
    expect(old).toEqual(DEFAULT_RADAR_STATE);
    expect(old.radar2Scale).toBe("total");
  });

  it("takes the default for anything missing or not one of the choices", () => {
    expect(restoreRadarState(undefined)).toEqual(DEFAULT_RADAR_STATE);
    expect(
      restoreRadarState({
        measure: "bogus",
        scale1: 3,
        radar2Scale: null,
        radar2Series: 4,
        spokeField: 7,
      }),
    ).toEqual(DEFAULT_RADAR_STATE);
  });
});

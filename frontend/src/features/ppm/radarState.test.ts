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
    expect(effectiveRadarState({ ...state, measure1: "cost" }, c).seriesField).toBe(
      "cost_item:kind",
    );
    expect(effectiveRadarState({ ...state, measure1: "budget" }, c).seriesField).toBe("category");
    expect(
      effectiveRadarState({ ...state, seriesField: "budget:tier", measure1: "budget" }, c)
        .seriesField,
    ).toBe("budget:tier");
    expect(effectiveRadarState({ ...state, seriesField: "unknown" }, c).seriesField).toBe(
      "category",
    );
  });
});

describe("restoreRadarState", () => {
  it("reads the six selectors as saved, raw", () => {
    const saved = {
      spokeField: "initiative:gone",
      measure1: "erp",
      seriesField: "cost_item:kind",
      scale1: "subtotal",
      measure2: "erp",
      scale2: "subtotal",
    };
    expect(restoreRadarState(saved)).toEqual(saved);
  });

  it("maps a saved invoiced measure to ERP on both radars", () => {
    expect(restoreRadarState({ measure1: "invoiced", measure2: "invoiced" })).toMatchObject({
      measure1: "erp",
      measure2: "erp",
    });
  });

  it("takes the default for anything missing or not one of the choices", () => {
    expect(restoreRadarState(undefined)).toEqual(DEFAULT_RADAR_STATE);
    expect(
      restoreRadarState({
        measure1: "bogus",
        scale1: 3,
        measure2: "budget",
        scale2: null,
        spokeField: 7,
      }),
    ).toEqual(DEFAULT_RADAR_STATE);
  });
});

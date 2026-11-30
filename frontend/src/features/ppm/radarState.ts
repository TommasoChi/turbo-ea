import type { RadarCatalogue } from "@/types";
import {
  type Radar2Measure,
  type RadarMeasure,
  type RadarScale,
  seriesFieldsFor,
} from "./radarModel";

export interface RadarState {
  spokeField: string;
  measure1: RadarMeasure;
  seriesField: string;
  scale1: RadarScale;
  measure2: Radar2Measure;
  scale2: RadarScale;
}

export const MEASURES_1: RadarMeasure[] = ["initiatives", "budget", "cost", "erp"];
export const MEASURES_2: Radar2Measure[] = ["cost", "erp"];
export const SCALES: RadarScale[] = ["total", "subtotal"];

/** An empty spoke field means "the default", which depends on the catalogue (`effectiveRadarState`). */
export const DEFAULT_RADAR_STATE: RadarState = {
  spokeField: "",
  measure1: "initiatives",
  seriesField: "category",
  scale1: "total",
  measure2: "cost",
  scale2: "total",
};

const oneOf = <T extends string>(allowed: readonly T[], value: unknown, fallback: T): T =>
  allowed.find((a) => a === value) ?? fallback;

/** A report saved before ERP replaced invoices names its measure "invoiced". */
const renamed = (value: unknown) => (value === "invoiced" ? "erp" : value);

/** A saved config's selectors, kept raw: the catalogue judges them at render. */
export function restoreRadarState(saved: unknown): RadarState {
  const s = (saved && typeof saved === "object" ? saved : {}) as Record<string, unknown>;
  const d = DEFAULT_RADAR_STATE;
  return {
    spokeField: typeof s.spokeField === "string" ? s.spokeField : d.spokeField,
    measure1: oneOf(MEASURES_1, renamed(s.measure1), d.measure1),
    seriesField: typeof s.seriesField === "string" ? s.seriesField : d.seriesField,
    scale1: oneOf(SCALES, s.scale1, d.scale1),
    measure2: oneOf(MEASURES_2, renamed(s.measure2), d.measure2),
    scale2: oneOf(SCALES, s.scale2, d.scale2),
  };
}

/** What the selectors show: a field the catalogue no longer offers (for this measure) gives way. */
export function effectiveRadarState(state: RadarState, catalogue: RadarCatalogue): RadarState {
  const spokes = catalogue.spoke_fields;
  const spokeField = spokes.some((f) => f.key === state.spokeField)
    ? state.spokeField
    : ((
        spokes.find((f) => f.source === "initiative") ??
        spokes.find((f) => f.key === "organization") ??
        spokes[0]
      )?.key ?? "");
  const seriesField = seriesFieldsFor(state.measure1, catalogue).some(
    (f) => f.key === state.seriesField,
  )
    ? state.seriesField
    : DEFAULT_RADAR_STATE.seriesField;
  return { ...state, spokeField, seriesField };
}

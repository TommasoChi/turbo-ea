import type { RadarCatalogue } from "@/types";
import { type RadarMeasure, type RadarScale, seriesFieldsFor } from "./radarModel";

export interface RadarState {
  /** Radial axes and Measure belong to both radars. */
  spokeField: string;
  measure: RadarMeasure;
  seriesField: string;
  scale1: RadarScale;
  /** Radar 2's own: a spoke field of the catalogue, "" meaning the default. */
  radar2Series: string;
  radar2Scale: RadarScale;
}

export const MEASURES: RadarMeasure[] = ["initiatives", "budget", "cost", "erp"];
export const SCALES: RadarScale[] = ["total", "subtotal"];

/** An empty spoke field means "the default", which depends on the catalogue (`effectiveRadarState`). */
export const DEFAULT_RADAR_STATE: RadarState = {
  spokeField: "",
  measure: "initiatives",
  seriesField: "category",
  scale1: "total",
  radar2Series: "",
  radar2Scale: "total",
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
    // `measure1` is what Radar 1 saved before the measure was shared.
    measure: oneOf(MEASURES, renamed(s.measure ?? s.measure1), d.measure),
    seriesField: typeof s.seriesField === "string" ? s.seriesField : d.seriesField,
    scale1: oneOf(SCALES, s.scale1, d.scale1),
    radar2Series: typeof s.radar2Series === "string" ? s.radar2Series : d.radar2Series,
    radar2Scale: oneOf(SCALES, s.radar2Scale, d.radar2Scale),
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
  const seriesField = seriesFieldsFor(state.measure, catalogue).some(
    (f) => f.key === state.seriesField,
  )
    ? state.seriesField
    : DEFAULT_RADAR_STATE.seriesField;
  const radar2Series = spokes.some((f) => f.key === state.radar2Series)
    ? state.radar2Series
    : ((spokes.find((f) => f.key !== spokeField) ?? spokes[0])?.key ?? "");
  return { ...state, spokeField, seriesField, radar2Series };
}

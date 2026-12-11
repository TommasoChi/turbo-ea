import { tint } from "@/lib/color";
import { ARCHIMATE_LAYER_COLORS } from "@/theme/tokens";
import { type ElementType, layerOf } from "../taxonomy/elements";

export const HEADER_HEIGHT = 22;
export const GROUPING_DASH = "6 4";
export const SHAPE_IS_THE_SYMBOL = new Set(["circle", "cloud", "wave"]);

/** Registry accents override the native layer only when customized. */
export function nativeElementColors(type: ElementType, color?: string) {
  const defaults = ARCHIMATE_LAYER_COLORS[layerOf(type)];
  return color && color !== defaults.stroke ? { fill: tint(color), stroke: color } : defaults;
}

/** Keep the glyph inside ellipses and cut corners. */
export function glyphOrigin(body: string, width: number) {
  if (body === "ellipse") return { x: width - 20 - Math.round(width * 0.22), y: 4 };
  if (body === "chamfer") return { x: width - 22, y: 5 };
  return { x: width - 20, y: 4 };
}

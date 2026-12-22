import { tint } from "@/lib/color";
import { ARCHIMATE_LAYER_COLORS, ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";
import { type ElementType, isElementType, layerOf } from "../taxonomy/elements";
import type { AppearanceRgb, NativeAppearancePatch } from "@/types";
import type { Element } from "diagram-js/lib/model/Types";
import { isCustomEnterpriseObject, isNoteObject } from "../exchange/exchangeModel";
import type { EnterpriseObject } from "@/types";
import { isRelationshipType } from "../taxonomy/relationships";

export const HEADER_HEIGHT = 22;
export const GROUPING_DASH = "6 4";
export const SHAPE_IS_THE_SYMBOL = new Set(["circle", "cloud", "wave"]);

const channelsOf = (hex: string) => ({ r: Number.parseInt(hex.slice(1, 3), 16), g: Number.parseInt(hex.slice(3, 5), 16), b: Number.parseInt(hex.slice(5, 7), 16) });
const tupleColor = (value: AppearanceRgb | undefined) => value && ({ r: value[0], g: value[1], b: value[2] });

export function nativeFormatDefaults(type: string, registryColor?: string) {
  const standard = isElementType(type);
  const colors = standard ? nativeElementColors(type, registryColor) : ARCHIMATE_LAYER_COLORS.other;
  const stroke = isRelationshipType(type) ? ARCHIMATE_TEXT_COLOR : registryColor && !standard ? registryColor : colors.stroke;
  const fill = registryColor && !standard ? tint(registryColor) : colors.fill;
  const text = channelsOf(ARCHIMATE_TEXT_COLOR);
  return {
    appearance: { font: "Arial" as const, size: 12, color: [text.r, text.g, text.b] as AppearanceRgb,
      horizontal: standard ? "center" as const : "left" as const, vertical: "top" as const,
      orientation: "horizontal" as const, dx: 0, dy: 0 },
    lineColor: channelsOf(stroke), fillColor: channelsOf(fill),
  };
}

export function changedAppearancePatch(element: Element, patch: NativeAppearancePatch, registry: EnterpriseObject[]): NativeAppearancePatch {
  const bo = element.businessObject;
  const key = isCustomEnterpriseObject(bo) ? bo.enterpriseObjectKey : bo.type;
  const type = isCustomEnterpriseObject(bo) || isNoteObject(bo) ? "Note" : bo.type;
  const defaults = nativeFormatDefaults(type, registry.find(item => item.key === key)?.color);
  const current = { ...defaults.appearance, ...element.appearance,
    // Choosing Fill pins an override even when a linked card currently supplies a different tint.
    fillColor: element.style?.fillColor ?? tupleColor(element.appearance?.fill),
    lineColor: element.style?.lineColor ?? tupleColor(element.appearance?.border) ?? defaults.lineColor,
  };
  return Object.fromEntries(Object.entries(patch).filter(([key, value]) => value === null || JSON.stringify(value) !== JSON.stringify(current[key as keyof typeof current]))) as NativeAppearancePatch;
}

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

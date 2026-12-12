import type CommandHandler from "diagram-js/lib/command/CommandHandler";
import type { Element } from "diagram-js/lib/model/Types";
import type { NativeAppearancePatch } from "@/types";
import type { NodeStyle, Rgb } from "../exchange/exchangeModel";
import { isCustomEnterpriseObject, isNoteObject } from "../exchange/exchangeModel";
import { validateConnectionAppearance, validateNodeAppearance, validateRgbChannels } from "../exchange/viewAppearance";

export interface UpdateStyleContext {
  elements: Element[];
  fillColor?: Rgb | null;
  patch?: NativeAppearancePatch;
  patches?: NativeAppearancePatch[];
  reset?: boolean;
  oldStyles?: (NodeStyle | undefined)[];
  oldAppearances?: Element["appearance"][];
}

function assign(target: Record<string, unknown>, key: string, value: unknown): void {
  if (value === null) delete target[key];
  else if (value !== undefined) target[key] = value;
}

function patchColour(element: Element, style: NodeStyle, appearance: Record<string, unknown>, key: "fillColor" | "lineColor", value: Rgb | null | undefined): void {
  if (key === "fillColor" && element.waypoints) return;
  if (isNoteObject(element.businessObject) || isCustomEnterpriseObject(element.businessObject)) {
    assign(appearance, key === "fillColor" ? "fill" : "border", value == null ? value : [value.r, value.g, value.b]);
  } else assign(style as Record<string, unknown>, key, value);
}

function baseAppearance(element: Element, reset: boolean) {
  if (!reset) return { ...element.appearance };
  return element.appearance?.localName === undefined ? {} : { localName: element.appearance.localName };
}

function migrateLabelStyle(element: Element, style: NodeStyle, appearance: Record<string, unknown>): void {
  if (!isNoteObject(element.businessObject) && !isCustomEnterpriseObject(element.businessObject)) return;
  for (const key of ["fillColor", "lineColor"] as const) {
    patchColour(element, style, appearance, key, style[key]);
    delete style[key];
  }
}

export function patchedStyle(element: Element, patch: NativeAppearancePatch, reset = false) {
  const style: NodeStyle = reset ? {} : { ...element.style };
  const appearance = baseAppearance(element, reset);
  migrateLabelStyle(element, style, appearance);
  patchColour(element, style, appearance, "fillColor", patch.fillColor);
  patchColour(element, style, appearance, "lineColor", patch.lineColor);
  const keys = element.waypoints ? ["dx", "dy", "orientation"] : ["font", "size", "color", "horizontal", "vertical"];
  for (const key of keys) assign(appearance, key, patch[key as keyof NativeAppearancePatch]);
  if (element.waypoints) validateConnectionAppearance(appearance);
  else validateNodeAppearance(appearance, isNoteObject(element.businessObject) || isCustomEnterpriseObject(element.businessObject));
  for (const value of Object.values(style)) validateRgbChannels([value.r, value.g, value.b]);
  return { style: Object.keys(style).length ? style : undefined, appearance: Object.keys(appearance).length ? appearance : undefined };
}

export default class UpdateStyleHandler implements CommandHandler {
  execute(context: UpdateStyleContext): Element[] {
    context.oldStyles = context.elements.map(e => e.style);
    context.oldAppearances = context.elements.map(e => e.appearance);
    const patch = context.patch ?? { fillColor: context.fillColor };
    context.elements.forEach((element, index) => Object.assign(element, patchedStyle(element, context.patches?.[index] ?? patch, context.reset)));
    return context.elements;
  }

  revert(context: UpdateStyleContext): Element[] {
    context.elements.forEach((element, i) => {
      element.style = context.oldStyles?.[i];
      element.appearance = context.oldAppearances?.[i];
    });
    return context.elements;
  }
}

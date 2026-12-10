import type { CSSProperties } from "react";
import { bodyPath, NOTATION } from "@/features/archimate/engine/notation";
import type { ElementType } from "@/features/archimate/taxonomy/elements";
import { LDV_NODE_H, LDV_NODE_W, type LdvHandleSpec } from "./ldvHandles";

const contours = new Map<ElementType, [number, number][]>();
function contour(element: ElementType): [number, number][] {
  const cached = contours.get(element);
  if (cached) return cached;
  let x = 0;
  let y = 0;
  const points: [number, number][] = [];
  for (const command of bodyPath(NOTATION[element].body, LDV_NODE_W, LDV_NODE_H).match(
    /[MLHV][^MLHVZ]+/g,
  ) ?? []) {
    const values = command.slice(1).trim().split(/[ ,]+/).map(Number);
    if (command[0] === "H") x = values[0];
    else if (command[0] === "V") y = values[0];
    else [x, y] = values;
    points.push([x, y]);
  }
  contours.set(element, points);
  return points;
}

/** Crops the existing cardinal handle onto the editor's native body polygon. */
export function nativeHandleOffset(
  element: ElementType,
  side: LdvHandleSpec["side"],
  fraction: number,
): CSSProperties {
  const points = contour(element);
  const vertical = side === "top" || side === "bottom";
  const axis = vertical ? 0 : 1;
  const cross = vertical ? 1 : 0;
  const value = fraction * (vertical ? LDV_NODE_W : LDV_NODE_H);
  const intersections: number[] = [];
  points.forEach((start, i) => {
    const end = points[(i + 1) % points.length];
    const span = end[axis] - start[axis];
    if (!span) return;
    const t = (value - start[axis]) / span;
    if (t >= 0 && t <= 1) intersections.push(start[cross] + t * (end[cross] - start[cross]));
  });
  if (!intersections.length) return {};
  const near = Math.min(...intersections);
  const far = Math.max(...intersections);
  const offsets = { top: near, bottom: LDV_NODE_H - far, left: near, right: LDV_NODE_W - far };
  return { [side]: offsets[side] };
}

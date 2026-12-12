import type { Shape } from "diagram-js/lib/model/Types";
import { append, attr, create } from "tiny-svg";
import { ARCHIMATE_TEXT_COLOR } from "@/theme/tokens";
import type { NativeNodeAppearance } from "@/types";
import { isElementType } from "../taxonomy/elements";
import { NOTATION, type Notation } from "./notation";
import { glyphOrigin, SHAPE_IS_THE_SYMBOL } from "./nativeAppearance";
import { isCustomEnterpriseObject } from "../exchange/exchangeModel";

type NameDefaults = { top: number; first: number; horizontal: "left" | "center"; caption?: boolean };

function splitWord(
  word: string,
  width: number,
  measure: (text: string) => number,
  prefix: string,
): string[] {
  const parts: string[] = [];
  let line = prefix;
  for (const char of word) {
    if (line && measure(line + char) > width) {
      parts.push(line);
      line = "";
    }
    line += char;
  }
  return [...parts, line];
}

function fittedLines(name: string, width: number, measure: (text: string) => number): string[] {
  const lines: string[] = [];
  let line = "";
  for (const word of name.split(/\s+/).filter(Boolean)) {
    if (line && measure(`${line} ${word}`) > width) {
      lines.push(line);
      line = "";
    }
    const parts = splitWord(word, width, measure, line ? `${line} ` : "");
    lines.push(...parts.slice(0, -1));
    line = parts[parts.length - 1];
  }
  if (line) lines.push(line);
  return lines;
}

export function measuredName(
  visuals: SVGElement,
  shape: Shape,
  name: string,
  defaults: NameDefaults,
) {
  const appearance: NativeNodeAppearance = shape.appearance ?? {};
  const size = appearance.size ?? 12;
  const lineHeight = size === 12 ? 14 : size * 1.2;
  const horizontal = appearance.horizontal ?? defaults.horizontal;
  const text = create("text");
  const color = appearance.color;
  attr(text, {
    class: "archimate-name",
    "font-family": `${appearance.font ?? "Arial"}, sans-serif`,
    "font-size": size,
    fill: color ? `#${color.map(channel => channel.toString(16).padStart(2, "0")).join("")}` : ARCHIMATE_TEXT_COLOR,
    opacity: 1,
    "text-anchor": ({ left: "start", center: "middle", right: "end" } as const)[horizontal],
  });
  append(visuals, text);
  const area = textArea(shape, defaults);
  const width = Math.max(0, area.right - area.left);
  const measure = (value: string) => {
    text.textContent = value;
    return text.getComputedTextLength();
  };
  const initial = Math.max(defaults.first + size - 12, area.top + size);
  const descent = lineHeight - size;
  const maxLines = Math.max(0, Math.floor((area.bottom - initial - descent) / lineHeight) + 1);
  const all = width > 0 ? fittedLines(name, width, measure) : [];
  const lines = all.slice(0, maxLines);
  truncateLines(lines, all.length > maxLines, width, measure);
  text.textContent = "";
  const x = ({ left: area.left, center: (area.left + area.right) / 2, right: area.right } as const)[horizontal];
  const first = alignedBaseline(appearance.vertical, initial, area.top, area.bottom - descent, size, lines.length, lineHeight);
  attr(text, { x, y: first });
  lines.forEach((line, i) => {
    const span = create("tspan");
    attr(span, { x, y: first + i * lineHeight });
    span.textContent = line;
    append(text, span);
  });
  return text;
}

function textArea(shape: Shape, defaults: NameDefaults) {
  const type = shape.businessObject.type;
  const notation = isElementType(type) ? NOTATION[type] : undefined;
  const area = { left: 8, right: nameRight(shape, notation), top: defaults.top,
    bottom: Math.min(usableBottom(shape), defaults.caption ? shape.height - 22 : shape.height) };
  if (notation?.body === "cloud") {
    area.left = shape.width * 0.2; area.right = shape.width * 0.8;
    area.top = Math.max(area.top, shape.height * 0.2); area.bottom = Math.min(area.bottom, shape.height * 0.8);
  }
  if (notation?.body === "wave") area.bottom = Math.min(area.bottom, shape.height - 16);
  return area;
}

function nameRight(shape: Shape, notation: Notation | undefined): number {
  if (notation?.glyph && !SHAPE_IS_THE_SYMBOL.has(notation.body)) return glyphOrigin(notation.body, shape.width).x - 12;
  if (isCustomEnterpriseObject(shape.businessObject)) return shape.width - 32;
  return shape.width - 8;
}

function usableBottom(shape: Shape): number {
  const children = (shape.children ?? []).filter((child) => !child.waypoints && !child.labelTarget);
  const childTop = children.length
    ? Math.min(...children.map((child) => (child as Shape).y - shape.y - 4))
    : shape.height - 8;
  return Math.min(shape.height - 8, childTop);
}

function alignedBaseline(
  vertical: string | undefined,
  first: number,
  top: number,
  bottom: number,
  size: number,
  count: number,
  lineHeight: number,
): number {
  if (vertical === "middle")
    return Math.max(first, top + (bottom - top - count * lineHeight) / 2 + size);
  if (vertical === "bottom") return Math.max(first, bottom - (count - 1) * lineHeight);
  return first;
}

function truncateLines(
  lines: string[],
  overflow: boolean,
  width: number,
  measure: (text: string) => number,
): void {
  if (!overflow || !lines.length) return;
  let last = lines[lines.length - 1] ?? "";
  while (last && measure(`${last}…`) > width) last = last.slice(0, -1);
  lines[lines.length - 1] = `${last}…`;
}

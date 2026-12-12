import type { NativeViewAppearance, ViewAppearance } from "@/types";
import type { ArchimateModel, ModelElement, ModelView } from "./exchangeModel";

export const VIEW_APPEARANCE_DEFINITION = "propid-turboea-viewAppearance";
export const VIEW_APPEARANCE_PROPERTY_NAME = "turboea:viewAppearance";

function invalid(): never {
  throw new Error("Invalid native view appearance");
}
function object(value: unknown): Record<string, unknown> {
  if (!value || typeof value !== "object" || Array.isArray(value)) invalid();
  return value as Record<string, unknown>;
}
function keys(value: Record<string, unknown>, allowed: string[]): void {
  if (Object.keys(value).some((key) => !allowed.includes(key))) invalid();
}
export function validateRgbChannels(value: unknown): void {
  if (
    !Array.isArray(value) ||
    value.length !== 3 ||
    value.some((n) => !Number.isInteger(n) || n < 0 || n > 255)
  )
    invalid();
}

function member(value: unknown, allowed: string[]): void {
  if (value !== undefined && (typeof value !== "string" || !allowed.includes(value))) invalid();
}

function uniqueKey(raw: string, seen: Set<string> | undefined): void {
  const key: string = JSON.parse(raw);
  if (!seen || seen.has(key)) invalid();
  seen.add(key);
}

/** JSON.parse alone silently accepts duplicate keys, including escaped spellings of the same key. */
function parseUnique(raw: string): unknown {
  const parsed: unknown = JSON.parse(raw);
  const stack: Set<string>[] = [];
  for (const token of raw.matchAll(/"(?:\\.|[^"\\])*"|[{}]/g)) {
    if (token[0] === "{") stack.push(new Set());
    else if (token[0] === "}") stack.pop();
    else if (/^\s*:/.test(raw.slice(token.index + token[0].length))) {
      uniqueKey(token[0], stack[stack.length - 1]);
    }
  }
  return parsed;
}

function text(value: Record<string, unknown>): void {
  member(value.font, ["Arial", "Georgia", "Verdana", "Courier New"]);
  if (
    value.size !== undefined &&
    (!Number.isInteger(value.size) || Number(value.size) < 8 || Number(value.size) > 48)
  )
    invalid();
  if (value.color !== undefined) validateRgbChannels(value.color);
}

function plainText(value: unknown): void {
  if (typeof value !== "string") invalid();
  for (const char of value) {
    const cp = char.codePointAt(0)!;
    if (
      ![9, 10, 13].includes(cp) &&
      !(cp >= 32 && cp <= 0xd7ff) &&
      !(cp >= 0xe000 && cp <= 0xfffd) &&
      !(cp >= 0x10000 && cp <= 0x10ffff)
    )
      invalid();
  }
}

export function validateNodeAppearance(value: Record<string, unknown>, label: boolean): void {
  keys(value, [
    "font",
    "size",
    "color",
    "horizontal",
    "vertical",
    ...(label ? ["border", "fill"] : ["localName"]),
  ]);
  text(value);
  member(value.horizontal, ["left", "center", "right"]);
  member(value.vertical, ["top", "middle", "bottom"]);
  if (value.localName !== undefined) plainText(value.localName);
  if (value.border !== undefined) validateRgbChannels(value.border);
  if (value.fill !== undefined) validateRgbChannels(value.fill);
}

export function validateConnectionAppearance(value: Record<string, unknown>): void {
  keys(value, ["dx", "dy", "orientation"]);
  for (const key of ["dx", "dy"]) {
    if (
      value[key] !== undefined &&
      (typeof value[key] !== "number" ||
        !Number.isFinite(value[key]) ||
        Math.abs(value[key]) > 100000)
    )
      invalid();
  }
  member(value.orientation, ["horizontal", "vertical"]);
}

function validateView(view: ModelView, raw: unknown): void {
  const entries = object(raw);
  keys(entries, ["nodes", "connections"]);
  const labels = new Set(view.notes.map((note) => note.id));
  const nodes = new Set(view.nodes.map((node) => node.id));
  const connections = new Set(view.connections.map((connection) => connection.id));
  for (const [id, appearance] of groupEntries(entries.nodes)) {
    const label = labels.has(id);
    if (!label && !nodes.has(id)) invalid();
    validateNodeAppearance(object(appearance), label);
  }
  for (const [id, appearance] of groupEntries(entries.connections)) {
    if (!connections.has(id)) invalid();
    validateConnectionAppearance(object(appearance));
  }
}

function groupEntries(value: unknown): [string, unknown][] {
  return Object.entries(object(value === undefined ? {} : value));
}

function validate(model: ArchimateModel, input: unknown): ViewAppearance {
  const root = object(input);
  keys(root, ["v", "views"]);
  if (root.v !== 1) invalid();
  const views = object(root.views);
  const byId = new Map(model.views.map((view) => [view.id, view]));
  for (const [viewId, raw] of Object.entries(views)) {
    const view = byId.get(viewId);
    if (!view) invalid();
    validateView(view, raw);
  }
  return input as ViewAppearance;
}

export function readViewAppearance(model: ArchimateModel): ViewAppearance {
  const properties = model.properties.filter((p) => p.ref === VIEW_APPEARANCE_DEFINITION);
  if (properties.length > 1) invalid();
  return properties.length
    ? validate(model, parseUnique(properties[0].value))
    : { v: 1, views: {} };
}

function compactEntries<T extends object>(
  entries: Record<string, T> | undefined,
): Record<string, T> | undefined {
  if (!entries) return undefined;
  const kept = Object.entries(entries).filter(([, appearance]) => Object.keys(appearance).length);
  return kept.length ? Object.fromEntries(kept) : undefined;
}

function clearRedundantNames(
  nodes: ReadonlyMap<string, string>,
  elements: ReadonlyMap<string, ModelElement>,
  view: NativeViewAppearance,
): void {
  for (const [id, appearance] of Object.entries(view.nodes ?? {})) {
    if (appearance.localName === undefined) continue;
    const ref = nodes.get(id);
    if (ref && appearance.localName === elements.get(ref)?.name)
      delete appearance.localName;
  }
}

function compact(model: ArchimateModel, input: ViewAppearance): ViewAppearance {
  validate(model, input);
  const result = structuredClone(input);
  const nodesByView = new Map(model.views.map((view) => [view.id, new Map(view.nodes.map((node) => [node.id, node.elementRef]))]));
  const elements = new Map(model.elements.map((element) => [element.id, element]));
  for (const [viewId, view] of Object.entries(result.views)) {
    clearRedundantNames(nodesByView.get(viewId)!, elements, view);
    const nodes = compactEntries(view.nodes);
    const connections = compactEntries(view.connections);
    delete view.nodes;
    delete view.connections;
    if (nodes) view.nodes = nodes;
    if (connections) view.connections = connections;
    if (!Object.keys(view).length) delete result.views[viewId];
  }
  return result;
}

export function withViewAppearance(
  model: ArchimateModel,
  appearance: ViewAppearance,
): ArchimateModel {
  const value = compact(model, appearance);
  validate(model, value);
  const properties = model.properties.filter((p) => p.ref !== VIEW_APPEARANCE_DEFINITION);
  const propertyDefinitions = model.propertyDefinitions.filter(
    (d) => d.id !== VIEW_APPEARANCE_DEFINITION,
  );
  if (Object.keys(value.views).length) {
    properties.push({ ref: VIEW_APPEARANCE_DEFINITION, value: JSON.stringify(value) });
    propertyDefinitions.push({
      id: VIEW_APPEARANCE_DEFINITION,
      name: VIEW_APPEARANCE_PROPERTY_NAME,
      type: "string",
    });
  }
  return { ...model, properties, propertyDefinitions };
}

/** Only the edited view is replaced; deletion drops orphan metadata and undo restores the shape's copy. */
export function withEditedViewAppearance(
  model: ArchimateModel,
  base: ArchimateModel,
  view: ModelView,
): ArchimateModel {
  const appearance = readViewAppearance(base);
  const current: NativeViewAppearance = {};
  const nodes = [...view.nodes, ...view.notes]
    .filter((n) => n.appearance)
    .map((n) => [n.id, n.appearance!]);
  const connections = view.connections
    .filter((c) => c.appearance)
    .map((c) => [c.id, c.appearance!]);
  if (nodes.length) current.nodes = Object.fromEntries(nodes);
  if (connections.length) current.connections = Object.fromEntries(connections);
  appearance.views[view.id] = current;
  return withViewAppearance(model, appearance);
}

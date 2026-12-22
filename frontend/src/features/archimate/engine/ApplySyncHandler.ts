import type CommandHandler from "diagram-js/lib/command/CommandHandler";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type { Connection, Element } from "diagram-js/lib/model/Types";
import { compareStrings } from "@/lib/compareStrings";
import type { NativeViewAppearance } from "@/types";
import type {
  ArchimateModel,
  ModelElement,
  ModelRelationship,
  ModelView,
  ViewConnection,
  ViewNode,
} from "../exchange/exchangeModel";
import { readViewAppearance } from "../exchange/viewAppearance";

export interface ApplySyncContext {
  before: ArchimateModel;
  after: ArchimateModel;
  setBase: (model: ArchimateModel) => void;
  previous?: {
    element: Element;
    fields: Record<string, unknown>;
    businessObject: Record<string, unknown>;
  }[];
}
function replace(target: Record<string, unknown>, source: Record<string, unknown>): void {
  for (const key of Object.keys(target)) delete target[key];
  Object.assign(target, structuredClone(source));
}
function drawingFields(element: Element): Record<string, unknown> {
  const fields: Record<string, unknown> = { appearance: element.appearance };
  if (element.waypoints) {
    const connection = element as Connection;
    Object.assign(fields, {
      source: connection.source,
      target: connection.target,
      waypoints: connection.waypoints,
    });
  }
  return fields;
}
function updateOccurrence(
  element: Element,
  occurrence: ViewNode | ViewConnection,
  appearance: NativeViewAppearance | undefined,
): void {
  if ("elementRef" in occurrence) {
    element.appearance = appearance?.nodes?.[occurrence.id];
    return;
  }
  element.appearance = appearance?.connections?.[occurrence.id];
  const connection = element as Connection;
  if (connection.source?.id === occurrence.source && connection.target?.id === occurrence.target)
    return;
  // Reversing the point order preserves the physical route, including the cropped docking points.
  [connection.source, connection.target] = [connection.target, connection.source];
  connection.waypoints = [...connection.waypoints].reverse();
}
/** Keeps existing objects alive so earlier commands retain their business-object references. */
export default class ApplySyncHandler implements CommandHandler {
  static $inject = ["elementRegistry"];
  constructor(private readonly registry: ElementRegistry) {}
  execute(context: ApplySyncContext): Element[] {
    const { after } = context;
    const objects = new Map(
      [...after.elements, ...after.relationships].map((object) => [object.id, object]),
    );
    const view = after.views[0];
    const appearance = readViewAppearance(after).views[view.id];
    context.previous = [];
    for (const occurrence of [...view.nodes, ...view.connections]) {
      const element = this.registry.get(occurrence.id) as Element | undefined;
      const object = objects.get(
        "elementRef" in occurrence ? occurrence.elementRef : occurrence.relationshipRef,
      );
      if (!element || !object) throw new Error("Sync must preserve native identities");
      context.previous.push({
        element,
        fields: drawingFields(element),
        businessObject: structuredClone(element.businessObject),
      });
      replace(element.businessObject, object as unknown as Record<string, unknown>);
      updateOccurrence(element, occurrence, appearance);
    }
    context.setBase(after);
    return context.previous.map((item) => item.element);
  }
  revert(context: ApplySyncContext): Element[] {
    for (const { element, fields, businessObject } of [...(context.previous ?? [])].reverse()) {
      replace(element.businessObject, businessObject);
      Object.assign(element, fields);
    }
    context.setBase(context.before);
    return (context.previous ?? []).map((item) => item.element);
  }
}
function semantics(object: ModelElement | ModelRelationship): string {
  if (!("source" in object)) return object.type;
  return JSON.stringify([
    object.type,
    object.source,
    object.target,
    object.accessType,
    object.isDirected,
    object.influenceModifier,
  ]);
}
function identities(model: ArchimateModel): unknown {
  return [
    model.id,
    model.views[0].id,
    model.elements.map((object) => object.id).sort(compareStrings),
    model.relationships.map((object) => object.id).sort(compareStrings),
    model.views[0].nodes.map((node) => [node.id, node.elementRef]).sort(([a], [b]) => a.localeCompare(b)),
    model.views[0].connections.map((connection) => [connection.id, connection.relationshipRef]).sort(([a], [b]) => a.localeCompare(b)),
  ];
}
function normalizedViews(views: ModelView[]): unknown {
  const ordered = <T extends { id: string }>(items: T[]) => [...items].sort((a, b) => a.id.localeCompare(b.id));
  return ordered(views).map(view => ({ ...view, nodes: ordered(view.nodes), connections: ordered(view.connections), notes: ordered(view.notes) }));
}
export function assertSyncStructure(before: ArchimateModel, after: ArchimateModel): void {
  if (JSON.stringify(identities(before)) !== JSON.stringify(identities(after)))
    throw new Error("Sync must preserve native identities");
  const otherViews = before.views.slice(1);
  if (JSON.stringify(normalizedViews(otherViews)) !== JSON.stringify(normalizedViews(after.views.slice(1))))
    throw new Error("Sync must preserve other views");
  const shared = new Set(
    otherViews.flatMap((view) => [
      ...view.nodes.map((node) => node.elementRef),
      ...view.connections.map((connection) => connection.relationshipRef),
    ]),
  );
  const oldObjects = new Map(
    [...before.elements, ...before.relationships].map((object) => [object.id, object]),
  );
  for (const object of [...after.elements, ...after.relationships]) {
    const old = oldObjects.get(object.id)!;
    if (shared.has(object.id) && semantics(old) !== semantics(object))
      throw new Error("Sync cannot structurally remap an object shared with another view");
  }
}

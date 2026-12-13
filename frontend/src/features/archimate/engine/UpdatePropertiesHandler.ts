/** Changes the business object and, when present, the occurrence's name override. */
import type CommandHandler from "diagram-js/lib/command/CommandHandler";
import type ElementRegistry from "diagram-js/lib/core/ElementRegistry";
import type { Element } from "diagram-js/lib/model/Types";
import { withCardId, type ModelElement, type ModelRelationship } from "../exchange/exchangeModel";

export type ElementUpdate = Partial<Pick<ModelElement, "name" | "documentation" | "properties">> | { cardId: string | null };
export type RelationshipUpdate = Partial<Pick<ModelRelationship, "name" | "documentation" | "properties" | "accessType" | "isDirected">>;
export type PropertyUpdate = ElementUpdate | RelationshipUpdate;
export interface UpdatePropertiesContext {
  element: Element;
  properties: PropertyUpdate;
  oldProperties?: Record<string, unknown>;
  oldAppearance?: unknown;
  linkedAppearances?: { element: Element; appearance: unknown }[];
  otherNames?: { viewId: string; nodeId: string; name: string }[];
}

function assignFields(target: Record<string, unknown>, fields: Record<string, unknown>): void {
  for (const [key, value] of Object.entries(fields)) {
    if (value === undefined) delete target[key];
    else target[key] = value;
  }
}

function localName(element: Element, fields: Record<string, unknown>): void {
  if (element.waypoints || !("name" in fields) || element.appearance?.localName === undefined) return;
  const appearance = { ...element.appearance };
  delete appearance.localName;
  if (fields.name !== element.businessObject.name) appearance.localName = fields.name;
  element.appearance = Object.keys(appearance).length ? appearance : undefined;
  delete fields.name;
}

function cardLink(element: Element, fields: Record<string, unknown>): void {
  if (!("cardId" in fields)) return;
  if (element.waypoints) throw new Error("A card can only be linked to an element, not a relationship");
  fields.properties = withCardId(element.businessObject, fields.cardId as string | null).properties;
  delete fields.cardId;
  if (!element.appearance) return;
  const appearance = { ...element.appearance };
  delete appearance.localName;
  element.appearance = Object.keys(appearance).length ? appearance : undefined;
}

export default class UpdatePropertiesHandler implements CommandHandler {
  static $inject = ["elementRegistry"];
  constructor(private readonly registry: ElementRegistry) {}

  execute(context: UpdatePropertiesContext): Element[] {
    const { element, properties } = context;
    const bo = element.businessObject as Record<string, unknown>;
    const fields: Record<string, unknown> = { ...properties };
    context.oldAppearance = element.appearance;
    context.linkedAppearances = "cardId" in properties ? this.registry.filter(candidate => candidate !== element && candidate.businessObject === bo).map(candidate => ({ element: candidate as Element, appearance: candidate.appearance })) : [];
    for (const target of context.linkedAppearances) cardLink(target.element, { ...properties });
    localName(element, fields);
    cardLink(element, fields);
    context.oldProperties = Object.fromEntries(Object.keys(fields).map(key => [key, bo[key]]));
    assignFields(bo, fields);
    return [element, ...context.linkedAppearances.map(target => target.element)];
  }

  revert(context: UpdatePropertiesContext): Element[] {
    context.element.appearance = context.oldAppearance;
    for (const target of context.linkedAppearances ?? []) target.element.appearance = target.appearance;
    assignFields(context.element.businessObject, context.oldProperties ?? {});
    return [context.element, ...(context.linkedAppearances ?? []).map(target => target.element)];
  }
}

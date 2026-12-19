/** In-memory ArchiMate model: the shape the Exchange writer/reader and the editor share. */
import { randomUuid } from "@/lib/randomUuid";
import type { SyncLink, NativeNodeAppearance, NativeConnectionAppearance } from "@/types";
import type { ElementType } from "../taxonomy/elements";
import type { AccessType, RelationshipType } from "../taxonomy/relationships";

// Sonar S5332: this is the name of the ArchiMate XML namespace, not a connection.
export const EXCHANGE_NS = "http://www.opengroup.org/xsd/archimate/3.0/"; // NOSONAR
/** `diagrams.data.format` of an ArchiMate diagram (backend ARCHIMATE_FORMAT). */
export const ARCHIMATE_FORMAT = "archimate-exchange-3.1";
export const CARD_ID_DEFINITION = "propid-turboea-cardId";
export const CARD_ID_PROPERTY_NAME = "turboea:cardId";
export const RELATION_ID_DEFINITION = "propid-turboea-relationId";
export const RELATION_TYPE_DEFINITION = "propid-turboea-relationType";
export const SYNC_INTENT_DEFINITION = "propid-turboea-syncIntent";
export const SYNC_PROPERTY_DEFINITIONS = [
  { id: RELATION_ID_DEFINITION, name: "turboea:relationId", type: "string" as const },
  { id: RELATION_TYPE_DEFINITION, name: "turboea:relationType", type: "string" as const },
  { id: SYNC_INTENT_DEFINITION, name: "turboea:syncIntent", type: "string" as const },
];
export const isSyncProperty = (ref: string): boolean => SYNC_PROPERTY_DEFINITIONS.some((d) => d.id === ref);

export function readSyncLink(rel: ModelRelationship): SyncLink | null {
  const values = rel.properties.filter((p) => isSyncProperty(p.ref));
  if (!values.length) return null;
  const byRef = new Map(values.map((p) => [p.ref, p.value]));
  if (byRef.size !== values.length) throw new Error("Duplicate native sync property");
  const intent = byRef.get(SYNC_INTENT_DEFINITION);
  if (intent === "diagram-only" && values.length === 1) return { intent };
  const relationId = byRef.get(RELATION_ID_DEFINITION);
  const relationType = byRef.get(RELATION_TYPE_DEFINITION);
  if (intent !== "inventory" || values.length !== 3 || !relationId ||
    !/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(relationId) || !relationType?.trim()) {
    throw new Error("Invalid native sync link");
  }
  return { intent, relationId, relationType };
}

export function withSyncLink(rel: ModelRelationship, link: SyncLink | null): ModelRelationship {
  const properties = rel.properties.filter((p) => !isSyncProperty(p.ref));
  if (link) {
    properties.push({ ref: SYNC_INTENT_DEFINITION, value: link.intent });
    if (link.intent === "inventory") properties.push(
      { ref: RELATION_ID_DEFINITION, value: link.relationId },
      { ref: RELATION_TYPE_DEFINITION, value: link.relationType },
    );
  }
  const next = { ...rel, properties };
  readSyncLink(next);
  return next;
}

export interface ExchangeProperty { ref: string; value: string }
export interface PropertyDefinition { id: string; name: string; type: "string" }
export interface ModelElement {
  id: string; type: ElementType; name: string; documentation?: string; properties: ExchangeProperty[];
}
export interface ModelRelationship {
  id: string; type: RelationshipType; source: string; target: string; name?: string;
  documentation?: string; accessType?: AccessType; isDirected?: boolean; influenceModifier?: string;
  properties: ExchangeProperty[];
}
export interface Rgb { r: number; g: number; b: number }
export interface NodeStyle { fillColor?: Rgb; lineColor?: Rgb }
/** x, y are ABSOLUTE (the writer converts to parent-relative). */
export interface ViewNode {
  id: string; elementRef: string; x: number; y: number; width: number; height: number;
  parent: string | null; style?: NodeStyle; appearance?: NativeNodeAppearance;
}
/**
 * A free-text annotation: not part of the ArchiMate model (no card, no relationships, no element
 * type), written as a `Label` view node (Open Group Exchange Format, no `elementRef`). `parent` is
 * another node's id (an element it visually sits inside), never another note's.
 */
export interface ViewNote {
  id: string; text: string; x: number; y: number; width: number; height: number; parent: string | null; appearance?: NativeNodeAppearance;
}
export interface Point { x: number; y: number }
/** source/target are ViewNode ids. */
export interface ViewConnection {
  id: string; relationshipRef: string; source: string; target: string; bendpoints: Point[];
  style?: Pick<NodeStyle, "lineColor">; appearance?: NativeConnectionAppearance;
}
export interface ModelView {
  id: string; name: string; documentation?: string; nodes: ViewNode[]; connections: ViewConnection[];
  notes: ViewNote[];
}
export interface ArchimateModel {
  id: string; name: string; documentation?: string; propertyDefinitions: PropertyDefinition[];
  /** The model's own properties (the diagram's "parameters" in the properties panel). */
  properties: ExchangeProperty[];
  elements: ModelElement[]; relationships: ModelRelationship[]; views: ModelView[];
}

/** The business object of a Note shape: never a `ModelElement` (no ArchiMate type, no card, no properties). */
export interface NoteObject { id: string; isNote: true; name: string }

export function isNoteObject(bo: unknown): bo is NoteObject {
  return !!bo && typeof bo === "object" && (bo as { isNote?: unknown }).isNote === true;
}

/**
 * The business object of a custom (non-standard) Enterprise Object's shape: never a `ModelElement`
 * (no ArchiMate type, no card, no properties) -- `enterpriseObjectKey` resolves the matching
 * `EnterpriseObject` row (icon, color, name) for the palette and the renderer. Exchange Format
 * import/export of this shape is out of scope for now (deferred follow-up).
 */
export interface CustomEnterpriseObject { id: string; isCustomObject: true; enterpriseObjectKey: string; name: string }

export function isCustomEnterpriseObject(bo: unknown): bo is CustomEnterpriseObject {
  return !!bo && typeof bo === "object" && (bo as { isCustomObject?: unknown }).isCustomObject === true;
}

/** "id-" + uuid: always a valid XML ID (an xs:ID cannot start with a digit). */
export function newIdentifier(random: () => string = randomUuid): string {
  return `id-${random()}`;
}

export function emptyModel(name: string, random?: () => string): ArchimateModel {
  return {
    id: newIdentifier(random),
    name,
    propertyDefinitions: [],
    properties: [],
    elements: [],
    relationships: [],
    views: [{ id: newIdentifier(random), name, nodes: [], connections: [], notes: [] }],
  };
}

export function getCardId(el: { properties: ExchangeProperty[] }): string | null {
  return el.properties.find((p) => p.ref === CARD_ID_DEFINITION)?.value ?? null;
}

export function withCardId<T extends { properties: ExchangeProperty[] }>(el: T, cardId: string | null): T {
  const others = el.properties.filter((p) => p.ref !== CARD_ID_DEFINITION);
  return { ...el, properties: cardId === null ? others : [...others, { ref: CARD_ID_DEFINITION, value: cardId }] };
}

export function linkedCardIds(model: ArchimateModel): string[] {
  const ids = new Set<string>();
  for (const el of model.elements) {
    const id = getCardId(el);
    if (id !== null) ids.add(id);
  }
  return [...ids];
}

/**
 * Add one element of `type`, named after the card, linked to `cardId`, as a
 * visual node in the model's first view -- placed to the right of whatever
 * nodes are already there. Used to materialize a card the user picked while
 * creating a new ArchiMate diagram (blank or from an example starter) as a
 * real node on the canvas, not just a metadata link.
 */
export function addCardNode(
  model: ArchimateModel,
  type: ElementType,
  name: string,
  cardId: string,
  random?: () => string,
): ArchimateModel {
  const element = withCardId(
    { id: newIdentifier(random), type, name, properties: [] },
    cardId,
  );
  const [view, ...rest] = model.views;
  const maxX = view.nodes.reduce((m, n) => Math.max(m, n.x + n.width), 0);
  const node: ViewNode = {
    id: newIdentifier(random), elementRef: element.id,
    x: maxX + 40, y: 40, width: 120, height: 55, parent: null,
  };
  return withCardDefinition({
    ...model,
    elements: [...model.elements, element],
    views: [{ ...view, nodes: [...view.nodes, node] }, ...rest],
  });
}

export function withCardDefinition(model: ArchimateModel): ArchimateModel {
  if (model.propertyDefinitions.some((d) => d.id === CARD_ID_DEFINITION)) return model;
  if (!model.elements.some((e) => getCardId(e) !== null)) return model;
  return {
    ...model,
    propertyDefinitions: [
      ...model.propertyDefinitions,
      { id: CARD_ID_DEFINITION, name: CARD_ID_PROPERTY_NAME, type: "string" },
    ],
  };
}

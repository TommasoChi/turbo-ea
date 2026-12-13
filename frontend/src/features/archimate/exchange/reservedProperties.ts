import {
  type ArchimateModel,
  CARD_ID_DEFINITION,
  isSyncProperty,
  readSyncLink,
  SYNC_PROPERTY_DEFINITIONS,
  type ExchangeProperty,
} from "./exchangeModel";
import {
  readViewAppearance,
  VIEW_APPEARANCE_DEFINITION,
  VIEW_APPEARANCE_PROPERTY_NAME,
} from "./viewAppearance";

const DEFINITIONS = [
  ...SYNC_PROPERTY_DEFINITIONS,
  { id: VIEW_APPEARANCE_DEFINITION, name: VIEW_APPEARANCE_PROPERTY_NAME, type: "string" as const },
];
export const isReservedProperty = (ref: string): boolean =>
  ref === CARD_ID_DEFINITION ||
  ref === "propid-turboea-orthogonalConnections" ||
  DEFINITIONS.some((d) => d.id === ref);
export const isReservedPropertyName = (name: string): boolean =>
  name === "turboea:cardId" ||
  name === "turboea:orthogonalConnections" ||
  DEFINITIONS.some((d) => d.name === name);

function validateDefinitions(model: ArchimateModel): void {
  for (const expected of DEFINITIONS) {
    const definitions = model.propertyDefinitions.filter(
      (d) => d.id === expected.id || d.name === expected.name,
    );
    if (
      definitions.length > 1 ||
      definitions.some(
        (d) => d.id !== expected.id || d.name !== expected.name || d.type !== "string",
      )
    )
      throw new Error("Conflicting reserved property definition");
  }
}

export function validateReservedProperties(model: ArchimateModel): void {
  validateDefinitions(model);
  validateUniqueReservedValues(model.properties);
  if (model.properties.some((p) => isSyncProperty(p.ref)))
    throw new Error("Misplaced sync property");
  for (const element of model.elements) {
    validateUniqueReservedValues(element.properties);
    if (
      element.properties.some((p) => isSyncProperty(p.ref) || p.ref === VIEW_APPEARANCE_DEFINITION)
    )
      throw new Error("Misplaced native property");
  }
  for (const relation of model.relationships) {
    validateUniqueReservedValues(relation.properties);
    if (relation.properties.some((p) => p.ref === VIEW_APPEARANCE_DEFINITION))
      throw new Error("Misplaced view appearance");
    readSyncLink(relation);
  }
  readViewAppearance(model);
}

function validateUniqueReservedValues(properties: ExchangeProperty[]): void {
  const seen = new Set<string>();
  for (const { ref } of properties) {
    if (!isReservedProperty(ref)) continue;
    if (seen.has(ref)) throw new Error("Duplicate reserved property value");
    seen.add(ref);
  }
}

export function withReservedDefinitions(model: ArchimateModel): ArchimateModel {
  validateReservedProperties(model);
  const refs = new Set(
    [...model.properties, ...model.relationships.flatMap((r) => r.properties)].map((p) => p.ref),
  );
  return {
    ...model,
    propertyDefinitions: [
      ...model.propertyDefinitions,
      ...DEFINITIONS.filter(
        (d) =>
          refs.has(d.id) && !model.propertyDefinitions.some((existing) => existing.id === d.id),
      ),
    ],
  };
}

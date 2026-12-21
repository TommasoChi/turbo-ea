import { compareStrings } from "@/lib/compareStrings";
import type {
  ArchimateSyncPreviewResponse,
  InventoryState,
  SyncStatus,
  ViewAppearance,
} from "@/types";
import {
  type ArchimateModel,
  getCardId,
  type ModelElement,
  type ModelRelationship,
  readSyncLink,
} from "../exchange/exchangeModel";
import { readViewAppearance } from "../exchange/viewAppearance";
import { isConnector } from "../taxonomy/elements";

function nodeStatus(
  element: ModelElement,
  name: string,
  difference: boolean,
  inventory: InventoryState | null,
): SyncStatus {
  if (isConnector(element.type) || element.type === "Grouping") return "diagram-only";
  const cardId = getCardId(element);
  if (!cardId) return "unlinked";
  if (!inventory) return "unknown";
  const card = inventory.cardById.get(cardId);
  if (!card || card.archived_at || inventory.withheldCardIds?.has(cardId)) return "unavailable";
  return card.name !== name || difference ? "pending" : "current";
}

function linkedEnds(
  relationship: ModelRelationship,
  elements: ReadonlyMap<string, ModelElement>,
): string[] {
  return [relationship.source, relationship.target]
    .map((id) => {
      const element = elements.get(id);
      return element ? (getCardId(element) ?? "") : "";
    })
    .sort(compareStrings);
}

function relationshipStatus(
  relationship: ModelRelationship,
  elements: ReadonlyMap<string, ModelElement>,
  inventory: InventoryState | null,
  difference: boolean,
  unavailable: boolean,
): SyncStatus {
  const link = readSyncLink(relationship);
  if (link?.intent === "diagram-only") return "diagram-only";
  if (!link) return eligibleEnds(relationship, elements) ? "pending" : "diagram-only";
  if (!inventory) return "unknown";
  if (unavailable) return "unavailable";
  const row = inventory.relationById.get(link.relationId);
  if (!row || row.type !== link.relationType) return "unavailable";
  const ends = linkedEnds(relationship, elements);
  const rowEnds = [row.source_id, row.target_id].sort(compareStrings);
  if (!ends.every((end, index) => end === rowEnds[index])) return "unavailable";
  return difference ? "pending" : "current";
}

function eligibleEnds(
  relationship: ModelRelationship,
  elements: ReadonlyMap<string, ModelElement>,
): boolean {
  return [relationship.source, relationship.target].every((id) => {
    const element = elements.get(id);
    return !!element && !isConnector(element.type) && !!getCardId(element);
  });
}

function occurrenceName(
  appearance: ViewAppearance,
  viewId: string,
  nodeId: string,
  shared: string,
): string {
  return appearance.views[viewId]?.nodes?.[nodeId]?.localName ?? shared;
}

export function syncStatus(
  model: ArchimateModel,
  inventory: InventoryState | null,
  review?: ArchimateSyncPreviewResponse,
): ReadonlyMap<string, SyncStatus> {
  const statuses = new Map<string, SyncStatus>();
  const appearance = readViewAppearance(model);
  const elements = new Map(model.elements.map((element) => [element.id, element]));
  const differences = new Set(
    review?.operations
      .filter((operation) => operation.action !== "detach_reference")
      .map((operation) => operation.subject_id),
  );
  const unavailable = new Set(
    review?.operations
      .filter((operation) => operation.before?.status === "unavailable")
      .map((operation) => operation.subject_id),
  );
  for (const view of model.views) {
    for (const note of view.notes) statuses.set(note.id, "diagram-only");
    for (const node of view.nodes) {
      const element = elements.get(node.elementRef);
      if (!element) continue;
      const name = occurrenceName(appearance, view.id, node.id, element.name);
      statuses.set(
        node.id,
        nodeStatus(
          element,
          name,
          differences.has(node.id) || differences.has(element.id),
          inventory,
        ),
      );
    }
  }
  for (const relationship of model.relationships)
    statuses.set(
      relationship.id,
      relationshipStatus(
        relationship,
        elements,
        inventory,
        differences.has(relationship.id),
        unavailable.has(relationship.id),
      ),
    );
  return statuses;
}

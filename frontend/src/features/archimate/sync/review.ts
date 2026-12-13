import { relationCreatePayload } from "@/features/diagrams/relationSync";
import type {
  ArchimateSyncChoice,
  ArchimateSyncOperation,
  ArchimateSyncRelationCandidate,
} from "@/types";

export const selectedOperations = (operations: ArchimateSyncOperation[]) =>
  operations.filter((operation) => operation.selected && !operation.blocked_reason);

function permittedAttributes(
  candidate: ArchimateSyncRelationCandidate,
  attributes: Record<string, unknown>,
) {
  const keys = new Set(candidate.attributes_schema.map((field) => field.key));
  return Object.fromEntries(Object.entries(attributes).filter(([key, value]) => keys.has(key) && value !== undefined));
}

/** Display only: Apply always sends the reviewed choice, never endpoint IDs. */
export function candidatePayload(
  candidate: ArchimateSyncRelationCandidate,
  attributes: Record<string, unknown> = {},
) {
  return relationCreatePayload(
    {
      relationType: candidate.relation_type_key,
      sourceCardId: candidate.source_id,
      targetCardId: candidate.target_id,
      reversed: false,
    },
    permittedAttributes(candidate, attributes),
  );
}

export function operationChoice(
  operation: ArchimateSyncOperation,
  options: {
    elementType?: string;
    candidate?: ArchimateSyncRelationCandidate;
    attributes?: Record<string, unknown>;
  } = {},
): ArchimateSyncChoice {
  const choice: ArchimateSyncChoice = {
    subject_id: operation.subject_id,
    action: operation.action,
  };
  if (operation.action === "remap_element" && options.elementType)
    choice.element_type = options.elementType;
  const candidate = options.candidate ?? operation.relation_candidates.find(entry => entry.relation_type_key === operation.proposed.relation_type_key);
  if (candidate && (operation.action === "create_relation" || operation.action === "link_existing")) {
    choice.relation_type_key = candidate.relation_type_key;
    if (operation.action === "create_relation")
      choice.attributes = permittedAttributes(
        candidate,
        options.attributes ?? candidate.attributes,
      );
  }
  return choice;
}

const relationshipAction = (action: ArchimateSyncChoice["action"]) => action !== "refresh_name" && action !== "remap_element";
export function replaceChoice(choices: ArchimateSyncChoice[], operation: ArchimateSyncOperation, choice: ArchimateSyncChoice | null) {
  const remaining = choices.filter(entry => {
    if (entry.subject_id !== operation.subject_id) return true;
    return !relationshipAction(operation.action) && entry.action !== operation.action;
  });
  return choice ? [...remaining, choice] : remaining;
}

export const numericAttribute = (kind: string) => ["number", "cost", "percentage"].includes(kind);
export function attributeInputValue(kind: string, value: unknown): unknown {
  if (kind === "multiple_select") return Array.isArray(value) ? value : String(value).split(",").filter(Boolean);
  if (!numericAttribute(kind)) return value;
  if (value === "") return undefined;
  const number = Number(value);
  return Number.isFinite(number) ? number : undefined;
}

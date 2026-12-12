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
  return Object.fromEntries(Object.entries(attributes).filter(([key]) => keys.has(key)));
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
  if (
    options.candidate &&
    (operation.action === "create_relation" || operation.action === "link_existing")
  ) {
    choice.relation_type_key = options.candidate.relation_type_key;
    if (operation.action === "create_relation")
      choice.attributes = permittedAttributes(
        options.candidate,
        options.attributes ?? options.candidate.attributes,
      );
  }
  return choice;
}

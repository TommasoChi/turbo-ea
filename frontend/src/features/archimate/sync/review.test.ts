import { describe, expect, it } from "vitest";
import type { ArchimateSyncOperation, ArchimateSyncRelationCandidate } from "@/types";
import { candidatePayload, operationChoice, selectedOperations } from "./review";

const candidate: ArchimateSyncRelationCandidate = {
  relation_type_key: "uses",
  label: "uses",
  source_id: "sales",
  target_id: "billing",
  source_name: "Sales",
  target_name: "Billing",
  attributes_schema: [{ key: "access_type", type: "text" }],
  relation_id: null,
  attributes: {},
  meaning: {
    relationship_type: "Access",
    source: "b",
    target: "s",
    access_type: "Read",
    is_directed: false,
  },
};
const operation: ArchimateSyncOperation = {
  operation_id: "op",
  subject_id: "r1",
  action: "create_relation",
  before: {},
  proposed: {},
  selected: false,
  blocked_reason: null,
  requires_choice: true,
  eligible_element_types: [],
  relation_candidates: [candidate],
};

describe("native reviewed choices", () => {
  it("uses server endpoint order even for reverse and self-type pairs and strips unauthorized attributes", () => {
    expect(candidatePayload(candidate, { access_type: "ReadWrite", secret: 17 })).toEqual({
      type: "uses",
      source_id: "sales",
      target_id: "billing",
      attributes: { access_type: "ReadWrite" },
    });
    expect(
      operationChoice(operation, {
        candidate,
        attributes: { access_type: "ReadWrite", secret: 17 },
      }),
    ).toEqual({
      subject_id: "r1",
      action: "create_relation",
      relation_type_key: "uses",
      attributes: { access_type: "ReadWrite" },
    });
    expect(
      operationChoice(
        { ...operation, action: "link_existing" },
        { candidate, attributes: { access_type: "Write" } },
      ),
    ).toEqual({ subject_id: "r1", action: "link_existing", relation_type_key: "uses" });
  });
  it("starts unchecked, excludes blocked choices and keeps occurrence IDs for rename", () => {
    expect(selectedOperations([operation])).toEqual([]);
    expect(
      selectedOperations([{ ...operation, selected: true, blocked_reason: "capacity" }]),
    ).toEqual([]);
    expect(operationChoice({ ...operation, subject_id: "node-2", action: "refresh_name" })).toEqual(
      { subject_id: "node-2", action: "refresh_name" },
    );
  });
});

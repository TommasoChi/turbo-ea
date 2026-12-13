import { describe, expect, it } from "vitest";
import type { ArchimateSyncOperation, ArchimateSyncRelationCandidate } from "@/types";
import { candidatePayload, operationChoice, selectedOperations, replaceChoice, attributeInputValue } from "./review";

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
  it("uses backend attribute types, including required numeric values and numeric clearing", () => {
    expect(attributeInputValue("multiple_select", ["a", "b"])).toEqual(["a", "b"]);
    for (const kind of ["number", "cost", "percentage"]) {
      expect(attributeInputValue(kind, "12.5")).toBe(12.5);
      expect(attributeInputValue(kind, "0")).toBe(0);
      expect(attributeInputValue(kind, "")).toBeUndefined();
    }
    expect(operationChoice(operation, { candidate: { ...candidate, attributes_schema: [{ key: "cost", type: "cost", required: true }] }, attributes: { cost: attributeInputValue("cost", "") } }).attributes).toEqual({});
  });
  it("includes the server-proposed unambiguous relation type in the wire choice", () => {
    expect(operationChoice({ ...operation, requires_choice: false, proposed: { relation_type_key: "uses" } })).toEqual({ subject_id: "r1", action: "create_relation", relation_type_key: "uses", attributes: {} });
  });
  it("makes every relationship action exclusive while allowing element rename and remap together", () => {
    const old = [{ subject_id: "r1", action: "detach_reference" as const }, { subject_id: "node", action: "refresh_name" as const }];
    expect(replaceChoice(old, { ...operation, action: "remap_relationship" }, { subject_id: "r1", action: "remap_relationship" })).toEqual([{ subject_id: "node", action: "refresh_name" }, { subject_id: "r1", action: "remap_relationship" }]);
    expect(replaceChoice(old, { ...operation, subject_id: "node", action: "remap_element" }, { subject_id: "node", action: "remap_element", element_type: "Device" })).toHaveLength(3);
  });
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

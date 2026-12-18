import { expect } from "vitest";
import {
  buildLdvFlow,
  type GEdge,
  type GNode,
  type LdvEdgeData,
} from "@/features/reports/layeredDependencyLayout";
import { decorateArchimateEdges } from "@/features/reports/ldvArchimateEdges";
import type { RelationType } from "@/types";
import { CARD_TYPES } from "./fixtures/metamodel";

export function crudGraph(source: string, target: string) {
  const edge = { source, target, type: "app_to_app", label: "uses" };
  const records = Array.from({ length: 16 }, (_, bits) => ({
    ...edge,
    id: "row-" + bits,
    crudCreate: !!(bits & 1),
    crudRead: !!(bits & 2),
    crudUpdate: !!(bits & 4),
    crudDelete: !!(bits & 8),
  }));
  return {
    nodes: [source, target].map((id) => ({ id, name: id, type: "Application" })),
    edges: [{ ...edge, records }],
  };
}

export function checkCrudRows(
  notation: "archimate-3.2" | "archimate-4.0",
  nodes: GNode[],
  rows: GEdge[],
  source: string,
  target: string,
) {
  const type = {
    key: "app_to_app",
    archimate_type: "Access",
    archimate_access: "crud",
    archimate_reversed: true,
    archimate_relationship: "access",
    archimate_access_mode: "crud",
    archimate_inverse: true,
  } as RelationType;
  const edges = decorateArchimateEdges(buildLdvFlow(nodes, rows, CARD_TYPES).edges, [type], {
    notation,
    elements: new Map([
      [source, "ApplicationComponent"],
      [target, "DataObject"],
    ]),
  });
  expect(edges).toHaveLength(16);
  const modes = [
    "Access",
    "Write",
    "Read",
    "ReadWrite",
    "Write",
    "Write",
    "ReadWrite",
    "ReadWrite",
    "Write",
    "Write",
    "ReadWrite",
    "ReadWrite",
    "Write",
    "Write",
    "ReadWrite",
    "ReadWrite",
  ];
  modes.forEach((mode, bits) => {
    const line = edges.find((edge) => edge.id === "row-" + bits)!;
    expect([line.source, line.target]).toEqual([source, target]);
    const mapped = (line.data as LdvEdgeData).archimate!;
    expect(mapped.accessType).toBe(mode);
    const markers = [!!mapped.sourceMarker, !!mapped.targetMarker];
    expect(markers).toEqual(
      notation === "archimate-3.2"
        ? [mode.includes("Read"), mode.includes("Write")]
        : [mode !== "Read", mode.includes("Read")],
    );
  });
}

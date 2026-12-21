import type { Edge } from "@xyflow/react";
import { describe, expect, it } from "vitest";
import type { RelationType } from "@/types";
import { HIERARCHY_EDGE_TYPE, type LdvEdgeData } from "./layeredDependencyLayout";
import { decorateArchimateEdges, ldvEdgeTitle } from "./ldvArchimateEdges";

const edge = {
  id: "record-1",
  source: "a",
  target: "b",
  markerEnd: "ordinary",
  data: { relType: "uses", relLabel: "uses" },
} as Edge;
const rt = (patch: Partial<RelationType> = {}) =>
  ({ key: "uses", archimate_type: "Serving", archimate_reversed: true, ...patch }) as RelationType;
describe("native LDV relationships", () => {
  it("retains a fixed Access mode despite contrary CRUD flags and ignores Access reversal", () => {
    const [result] = decorateArchimateEdges(
      [{ ...edge, data: { ...edge.data, crudUpdate: true, crudRead: false } }],
      [rt({ archimate_type: "Access", archimate_access: "Read", archimate_reversed: true })],
      {
        notation: "archimate-3.2",
        elements: new Map([
          ["a", "ApplicationComponent"],
          ["b", "DataObject"],
        ]),
      },
    );
    expect(result.data?.archimate).toMatchObject({
      accessType: "Read",
      sourceMarker: "arrow-open",
      targetMarker: null,
    });
  });
  it("keeps disallowed native relationships as ordinary lines with a reason", () => {
    const [result] = decorateArchimateEdges(
      [edge],
      [rt({ archimate_type: "Access", archimate_reversed: false })],
      {
        notation: "archimate-3.2",
        elements: new Map([
          ["a", "ApplicationComponent"],
          ["b", "ApplicationComponent"],
        ]),
      },
    );
    expect(result.data).toMatchObject({
      relLabel: "uses",
      archimateReason: "invalid_relationship",
    });
    expect(result.markerEnd).toBe("ordinary");
  });
  it("reverses native markers exactly once without moving the routed endpoints", () => {
    const [result] = decorateArchimateEdges([edge], [rt()], {
      notation: "archimate-3.2",
      elements: new Map([
        ["a", "ApplicationComponent"],
        ["b", "ApplicationComponent"],
      ]),
    });
    expect(result.id).toBe("record-1");
    expect(result.source).toBe("a");
    expect(result.data?.archimate).toMatchObject({
      sourceMarker: "arrow-open",
      targetMarker: null,
      dashArray: null,
    });
    expect(result.markerEnd).toBeUndefined();
  });
  it.each([
    [true, false, "Read"],
    [false, true, "Write"],
    [true, true, "ReadWrite"],
    [false, false, "Access"],
  ])("maps CRUD read %s write %s to %s", (read, write, access) => {
    const e = { ...edge, data: { ...edge.data, crudRead: read, crudUpdate: write } };
    const [result] = decorateArchimateEdges(
      [e],
      [rt({ archimate_type: "Access", archimate_reversed: false, archimate_access: "crud" })],
      {
        notation: "archimate-3.2",
        elements: new Map([
          ["a", "ApplicationComponent"],
          ["b", "DataObject"],
        ]),
      },
    );
    expect(result.data?.archimate).toMatchObject({ accessType: access, dashArray: "2 3" });
  });
  it("keeps invalid or unresolved endpoints as a labelled ordinary line", () => {
    const [result] = decorateArchimateEdges([edge], [rt()], {
      notation: "archimate-3.2",
      elements: new Map(),
    });
    expect(result.data?.archimate).toBeUndefined();
    expect(result.data?.relLabel).toBe("uses");
    expect(result.data?.archimateReason).toBe("unresolved_endpoint");
    expect(result.markerEnd).toBe("ordinary");
  });
  it("keeps standard edges and grouped decorations untouched", () => {
    expect(
      decorateArchimateEdges([edge], [rt()], { notation: "standard", elements: new Map() })[0],
    ).toBe(edge);
    const grouped = { ...edge, data: { ...edge.data, count: 2 } };
    expect(
      decorateArchimateEdges([grouped], [rt()], { notation: "archimate-3.2", elements: new Map() })[0],
    ).toBe(grouped);
  });
});

describe("native edge fallback and tooltips", () => {
  it.each([{ types: [] }, { types: [rt({ archimate_type: null })] }])(
    "keeps the original line and description when its relation has no mapping: %j",
    ({ types }) => {
      const original = {
        ...edge,
        data: { ...edge.data, description: "Consumes customer records" },
      };
      const [result] = decorateArchimateEdges([original], types, {
        notation: "archimate-3.2",
        elements: new Map(),
      });
      expect(result).toEqual({
        ...original,
        data: { ...original.data, archimateReason: "unmapped_relationship" },
      });
      expect(ldvEdgeTitle(result.data as LdvEdgeData)).toBe(
        "unmapped_relationship\nConsumes customer records",
      );
    },
  );

  it.each(["a", "b"])("keeps an ordinary edge when only endpoint %s resolves", (resolved) => {
    const [result] = decorateArchimateEdges([edge], [rt()], {
      notation: "archimate-3.2",
      elements: new Map([[resolved, "ApplicationComponent"]]),
    });
    expect(result.data).toEqual({ ...edge.data, archimateReason: "unresolved_endpoint" });
    expect(result.markerEnd).toBe("ordinary");
  });

  it("leaves hierarchy edges and foreign edges without relation data alone", () => {
    const hierarchy = { ...edge, data: { relType: HIERARCHY_EDGE_TYPE, relLabel: "contains" } };
    const foreign = { id: "foreign", source: "a", target: "b" };
    const results = decorateArchimateEdges([hierarchy, foreign], [rt()], {
      notation: "archimate-3.2",
      elements: new Map(),
    });
    expect(results[0]).toBe(hierarchy);
    expect(results[1]).toBe(foreign);
  });

  it("moves only the mapped verb into the tooltip while retaining row-specific descriptions", () => {
    const source = { ...edge, data: { ...edge.data, description: "Forward row" } };
    const reverse = {
      ...edge,
      id: "record-2",
      source: "b",
      target: "a",
      data: { ...edge.data, description: "Opposite row" },
    };
    const results = decorateArchimateEdges([source, reverse], [rt()], {
      notation: "archimate-3.2",
      elements: new Map([
        ["a", "ApplicationComponent"],
        ["b", "ApplicationComponent"],
      ]),
    });
    expect(
      results.map((result) => [result.id, result.source, result.target, result.data?.relLabel]),
    ).toEqual([
      ["record-1", "a", "b", ""],
      ["record-2", "b", "a", ""],
    ]);
    expect(results.map((result) => ldvEdgeTitle(result.data as LdvEdgeData))).toEqual([
      "uses\nForward row",
      "uses\nOpposite row",
    ]);
  });

  it("omits missing tooltip parts and leaves unannotated edges without a tooltip", () => {
    expect(ldvEdgeTitle(undefined)).toBeUndefined();
    expect(ldvEdgeTitle({ relLabel: "uses" })).toBeUndefined();
    expect(ldvEdgeTitle({ relLabel: "uses", description: "The row description" })).toBe(
      "The row description",
    );
    expect(ldvEdgeTitle({ relLabel: "uses", archimateReason: "unmapped_relationship" })).toBe(
      "unmapped_relationship",
    );
  });
});

const nativeEnds = new Map([["a", "ApplicationComponent"], ["b", "DataObject"]]);
function accessEdge(notation: "archimate-3.2" | "archimate-4.0", mode: string, mask = 0, inverse = true) {
  const item = { ...edge, data: { ...edge.data, crudCreate: !!(mask & 1), crudRead: !!(mask & 2),
    crudUpdate: !!(mask & 4), crudDelete: !!(mask & 8) } };
  const [line] = decorateArchimateEdges([item], [rt({
    archimate_type: "Access", archimate_access: mode, archimate_reversed: true,
    archimate_relationship: "access", archimate_access_mode: mode, archimate_inverse: inverse,
  })], { notation, elements: nativeEnds });
  expect([line.source, line.target, line.id]).toEqual(["a", "b", "record-1"]);
  return (line.data as LdvEdgeData).archimate!;
}
function markerSide(line: NonNullable<LdvEdgeData["archimate"]>) {
  return line.sourceMarker ? (line.targetMarker ? "both" : "source") : line.targetMarker ? "target" : "none";
}

it("test_access_incoming", () => {
  const sides = ["Read", "Write", "ReadWrite", "Access"].map(mode =>
    markerSide(accessEdge("archimate-3.2", mode, 15)));
  const reversedRead40 = markerSide(accessEdge("archimate-4.0", "Read", 1));
  expect([...sides, reversedRead40]).toEqual(["source", "target", "both", "none", "target"]);
});

const expectedModes = [
  "Access", "Write", "Read", "ReadWrite", "Write", "Write", "ReadWrite", "ReadWrite",
  "Write", "Write", "ReadWrite", "ReadWrite", "Write", "Write", "ReadWrite", "ReadWrite",
] as const;

it.each([
  ["archimate-3.2", true, "source", "target", "none", "2 3"],
  ["archimate-3.2", false, "source", "target", "none", "2 3"],
  ["archimate-4.0", true, "target", "source", "source", "1 4"],
  ["archimate-4.0", false, "source", "target", "target", "1 4"],
] as const)("checks all CRUD combinations and fixed precedence for %s / inverse %s",
  (notation, inverse, Read, Write, Access, dash) => {
    const byMode = { Read, Write, ReadWrite: "both", Access };
    expectedModes.forEach((expected, mask) => {
      for (const [mode, side] of [...Object.entries(byMode), ["crud", byMode[expected]]]) {
        const line = accessEdge(notation, mode, mask, inverse);
        expect(line.accessType).toBe(mode === "crud" ? expected : mode);
        expect(markerSide(line)).toBe(side);
        expect(line.dashArray).toBe(dash);
      }
    });
  },
);

it.each([
  ["flow", "forward", true, "target"],
  ["flow", "reverse", false, "source"],
  ["flow", "bidirectional", true, "both"],
  ["flow", undefined, true, "source"],
  ["association", "forward", true, "none"],
  ["association-directed", undefined, true, "source"],
] as const)("resolves 4.0 %s / %s / inverse %s without applying the 3.2 matrix", (relationship, flowDirection, inverse, side) => {
  const [line] = decorateArchimateEdges([{ ...edge, data: { ...edge.data, flowDirection } }],
    [rt({ archimate_relationship: relationship, archimate_inverse: inverse })],
    { notation: "archimate-4.0", elements: new Map() });
  const result = (line.data as LdvEdgeData).archimate!;
  expect(markerSide(result)).toBe(side);
  expect(result.reversed).toBe(flowDirection === "reverse" || (!flowDirection && inverse) || relationship === "association");
  expect(line).not.toHaveProperty("markerEnd");
});

import type { Edge } from "@xyflow/react";
import { describe, expect, it } from "vitest";
import type { RelationType } from "@/types";
import { decorateArchimateEdges } from "./ldvArchimateEdges";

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
        notation: "archimate",
        elements: new Map([
          ["a", "ApplicationComponent"],
          ["b", "DataObject"],
        ]),
      },
    );
    expect(result.data?.archimate).toMatchObject({
      accessType: "Read",
      sourceMarker: null,
      targetMarker: "arrow-open",
    });
  });
  it("keeps disallowed native relationships as ordinary lines with a reason", () => {
    const [result] = decorateArchimateEdges(
      [edge],
      [rt({ archimate_type: "Access", archimate_reversed: false })],
      {
        notation: "archimate",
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
      notation: "archimate",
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
        notation: "archimate",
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
      notation: "archimate",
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
      decorateArchimateEdges([grouped], [rt()], { notation: "archimate", elements: new Map() })[0],
    ).toBe(grouped);
  });
});

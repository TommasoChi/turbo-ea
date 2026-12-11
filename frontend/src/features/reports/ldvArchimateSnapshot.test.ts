import type { Edge, Node } from "@xyflow/react";
import { beforeEach, describe, expect, it } from "vitest";
import type { ArchimateLdvScope, RelationType } from "@/types";
import {
  captureLdvArchimateSnapshot,
  expandLdvRelationRecords,
  reviewLdvArchimateSnapshot,
  summarizeLdvRelations,
} from "./ldvArchimateSnapshot";

const scopes: ArchimateLdvScope[] = [
  {
    card_type_key: "Application",
    card_subtype_key: null,
    default_mapping_id: null,
    candidates: [{ mapping_id: "m", element_type: "ApplicationComponent" }],
  },
];
const context = {
  host: "report" as const,
  effective_date: "2026-12-10",
  preview_planned: false,
  persist_retired: false,
  timeline_span: null,
};
const graph = [
  { id: "a", name: "A", type: "Application" },
  { id: "b", name: "B", type: "Application" },
];
const live: Node[] = [
  { id: "lane", type: "ldvGroup", position: { x: 100, y: 200 }, data: {} },
  ...graph.map((n, i) => ({
    id: n.id,
    type: "ldvNode",
    parentId: "lane",
    position: { x: i * 300, y: 20 },
    data: {},
  })),
];
const records = [
  { id: "r1", source: "a", target: "b", type: "uses" },
  { id: "r2", source: "b", target: "a", type: "uses" },
];
const types = [
  { key: "uses", archimate_type: "Serving", archimate_reversed: true },
] as RelationType[];
const drawn: Edge[] = [
  {
    id: "summary",
    source: "a",
    target: "b",
    data: {
      relType: "uses",
      waypoints: [
        { x: 10, y: 20 },
        { x: 30, y: 40 },
      ],
    },
  },
];
const viewpoint = { key: "all", name: "All", allowed_object_keys: ["ApplicationComponent"] };

describe("native dependency snapshot", () => {
  beforeEach(() => {
    live[1].position.x = 0;
    context.preview_planned = false;
  });
  it("captures absolute dragged positions, every real relation once and no decoration", () => {
    const snapshot = captureLdvArchimateSnapshot(
      live,
      drawn,
      graph,
      [...records, records[0], { source: "a", target: "b", type: "hierarchy" }],
      types,
      context,
    );
    expect(snapshot.cards.map((c) => c.bounds)).toEqual([
      { x: 100, y: 220, width: 200, height: 80 },
      { x: 400, y: 220, width: 200, height: 80 },
    ]);
    expect(snapshot.relations.map((r) => r.id)).toEqual(["r1", "r2"]);
    live[1].position.x = 999;
    context.preview_planned = true;
    expect(snapshot.cards[0].bounds.x).toBe(100);
    expect(snapshot.host_context.preview_planned).toBe(false);
  });

  it("reverses native bends exactly once and preserves the inventory ends", () => {
    const snapshot = captureLdvArchimateSnapshot(live, drawn, graph, records, types, context);
    const reviewed = reviewLdvArchimateSnapshot(snapshot, scopes, viewpoint, {}, new Set());
    expect(reviewed.relations[0]).toMatchObject({
      id: "r1",
      source: "a",
      target: "b",
      native_source: "b",
      native_target: "a",
      decision: "include",
      relationship_type: "Serving",
      bendpoints: [
        { x: 30, y: 40 },
        { x: 10, y: 20 },
      ],
    });
    expect(reviewed.relations[1]).toMatchObject({
      id: "r2",
      source: "b",
      target: "a",
      native_source: "a",
      native_target: "b",
    });
    expect(reviewed.ready).toBe(true);
  });

  it.each([false, true])(
    "preserves a legacy-swapped inventory row and orients native Serving once (reversed %s)",
    (reversed) => {
      const mixed = [graph[0], { ...graph[1], type: "Interface" }];
      const mappings = [...scopes, { ...scopes[0], card_type_key: "Interface" }];
      const rt = {
        ...types[0],
        source_type_key: "Application",
        target_type_key: "Interface",
        archimate_reversed: reversed,
      };
      const snapshot = captureLdvArchimateSnapshot(live, drawn, mixed, [records[1]], [rt], context);
      const review = reviewLdvArchimateSnapshot(snapshot, mappings, viewpoint, {}, new Set());
      expect(review.relations[0]).toMatchObject({
        source: "b",
        target: "a",
        native_source: reversed ? "b" : "a",
        native_target: reversed ? "a" : "b",
        decision: "include",
        bendpoints: reversed
          ? [
              { x: 30, y: 40 },
              { x: 10, y: 20 },
            ]
          : [
              { x: 10, y: 20 },
              { x: 30, y: 40 },
            ],
      });
    },
  );

  it("requires each invalid line acknowledgement, but endpoint exclusions cover their incident lines", () => {
    const snapshot = captureLdvArchimateSnapshot(live, drawn, graph, records, [], context);
    expect(reviewLdvArchimateSnapshot(snapshot, scopes, viewpoint, {}, new Set()).ready).toBe(
      false,
    );
    const ack = new Set(["r1:unmapped_relationship", "r2:unmapped_relationship"]);
    expect(reviewLdvArchimateSnapshot(snapshot, scopes, viewpoint, {}, ack).ready).toBe(true);
    const excluded = reviewLdvArchimateSnapshot(
      snapshot,
      scopes,
      viewpoint,
      { a: "exclude" },
      new Set(),
    );
    expect(excluded.ready).toBe(true);
    expect(
      excluded.relations.every((r) => r.reason === "excluded_endpoint" && !r.acknowledged),
    ).toBe(true);
    expect(
      reviewLdvArchimateSnapshot(snapshot, scopes, viewpoint, { a: "exclude", b: "exclude" }, ack)
        .ready,
    ).toBe(false);
  });

  it("offers only winning-scope viewpoint shapes and requires an explicit ambiguity decision", () => {
    const ambiguous = [
      {
        ...scopes[0],
        candidates: [...scopes[0].candidates, { mapping_id: "n", element_type: "Node" }],
      },
    ];
    const snapshot = captureLdvArchimateSnapshot(live, drawn, graph, [], types, context);
    const review = reviewLdvArchimateSnapshot(snapshot, ambiguous, viewpoint, {}, new Set());
    expect(review.cards[0].candidates.map((c) => c.element_type)).toEqual(["ApplicationComponent"]);
    expect(review.cards[0].reason).toBe("ambiguous");
    expect(review.ready).toBe(false);
    expect(
      reviewLdvArchimateSnapshot(
        snapshot,
        ambiguous,
        viewpoint,
        { a: "ApplicationComponent", b: "ApplicationComponent" },
        new Set(),
      ).ready,
    ).toBe(true);
  });

  it("expands sibling rows before host lifecycle filtering without inheriting the representative lifecycle", () => {
    expect(
      expandLdvRelationRecords([
        { ...records[0], lifecycle: { endOfLife: "2000-01-01" }, records },
      ]),
    ).toEqual(
      records.map((r) => ({
        ...r,
        label: undefined,
        reverse_label: undefined,
        description: undefined,
      })),
    );
  });

  it("keeps parallel records behind one Standard representative without mutating its source", () => {
    const summaries = summarizeLdvRelations(records);
    expect(summaries).toHaveLength(1);
    expect(summaries[0].id).toBeUndefined();
    expect(summaries[0].records?.map((row) => row.id)).toEqual(["r1", "r2"]);
    expect(expandLdvRelationRecords(summaries).map((row) => row.id)).toEqual(["r1", "r2"]);
    expect(records[0]).not.toHaveProperty("records");
    expect(
      summarizeLdvRelations([...records, { ...records[0], type: "other", id: "other" }]),
    ).toHaveLength(2);
  });

  it("keeps the original server representative when it survives host filtering", () => {
    const original = { ...records[1], id: "z", description: "Server representative", lifecycle: { active: "2020-01-01" }, attributes: { flowDirection: "reverse" } };
    const earlier = { ...records[0], id: "a", description: "Other live row", lifecycle: { active: "2020-01-01" } };
    const summary = { ...original, id: undefined };
    expect(summarizeLdvRelations([earlier, original], [summary], Date.UTC(2026, 11, 10))[0]).toMatchObject({ description: original.description, source: original.source, attributes: original.attributes });
  });

  it.each<[Record<string, string>, Record<string, string>]>([
    [{ active: "2000-01-01", endOfLife: "2020-01-01" }, { active: "2020-01-01" }],
    [{ active: "2000-01-01", endOfLife: "2020-01-01" }, { active: "2000-01-01", endOfLife: "2024-01-01" }],
    [{ active: "2000-01-01", endOfLife: "2030-01-01" }, {}],
    [{ active: "2000-01-01", endOfLife: "2030-01-01" }, { active: "2000-01-01" }],
  ])("selects a fallback by backend lifecycle breadth before UUID: %j / %j", (first, second) => {
    const rows = [{ ...records[0], id: "a", description: "old", lifecycle: first }, { ...records[1], id: "z", description: "live", lifecycle: second }];
    const removed = { ...records[0], description: "Filtered original", lifecycle: { active: "2099-01-01" } };
    expect(summarizeLdvRelations(rows, [removed], Date.UTC(2026, 11, 10))[0].description).toBe("live");
    expect(summarizeLdvRelations(rows.slice(0, 1), [removed], Date.UTC(2026, 11, 10))[0].description).toBe("old");
  });

  it("breaks equally broad fallback ties by the smallest UUID regardless of row order", () => {
    const rows = [{ ...records[0], id: "z", description: "Later ID" }, { ...records[1], id: "a", description: "First ID" }];
    expect(summarizeLdvRelations(rows)[0].description).toBe("First ID");
  });

  it("keeps off-screen cards while dropping collapsed or hidden cards and their incident records", () => {
    const visible = structuredClone(live);
    visible[1].position.x = 100000;
    visible[2].hidden = true;
    const snapshot = captureLdvArchimateSnapshot(visible, drawn, graph, records, types, context);
    expect(snapshot.cards.map((card) => card.id)).toEqual(["a"]);
    expect(snapshot.cards[0].bounds.x).toBe(100100);
    expect(snapshot.relations).toEqual([]);
    expect(
      captureLdvArchimateSnapshot(visible.slice(0, 2), drawn, graph, records, types, context)
        .relations,
    ).toEqual([]);
  });

  it.each([
    [{ crudRead: true }, "Read"],
    [{ crudUpdate: true }, "Write"],
    [{ crudCreate: true, crudRead: true }, "ReadWrite"],
    [{}, "Access"],
  ])("retains per-record CRUD access semantics %j", (flags, access) => {
    const dataGraph = [graph[0], { ...graph[1], type: "DataObject" }];
    const mappings = [
      ...scopes,
      {
        ...scopes[0],
        card_type_key: "DataObject",
        candidates: [{ mapping_id: "data", element_type: "DataObject" }],
      },
    ];
    const snapshot = captureLdvArchimateSnapshot(
      live,
      drawn,
      dataGraph,
      [{ ...records[0], ...flags }],
      [{ key: "uses", archimate_type: "Access", archimate_access: "crud" } as RelationType],
      context,
    );
    const review = reviewLdvArchimateSnapshot(
      snapshot,
      mappings,
      { ...viewpoint, allowed_object_keys: ["ApplicationComponent", "DataObject"] },
      {},
      new Set(),
    );
    expect(review.relations[0]).toMatchObject({
      relationship_type: "Access",
      access_type: access,
      decision: "include",
      native_source: "a",
      native_target: "b",
    });
    expect(review.ready).toBe(true);
  });
});

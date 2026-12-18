import type { Edge } from "@xyflow/react";
import { type ConnectionStyle, connectionStyle } from "@/features/archimate/engine/connectionStyle";
import { orientedEnds, resolveRelation } from "@/features/archimate/mapping/resolveMapping";
import {
  type AccessType,
  isRelationshipAllowed,
} from "@/features/archimate/taxonomy/relationships";
import {
  archimateLinePatternKey,
  archimateTargetEnds,
  relationshipEnds,
  type ArchimateMarker,
} from "@/features/archimate/drawio4/catalogue";
import { ARCHIMATE_LINE_DASHES } from "@/lib/archimateNodeShapes";
import { relationArchimate, type ArchimateRelationTypeInput } from "@/features/diagrams/notation";
import type { LdvNotation, RelationType } from "@/types";
import { HIERARCHY_EDGE_TYPE, type LdvEdgeData } from "./layeredDependencyLayout";

type Marker = ConnectionStyle["sourceMarker"] | ArchimateMarker;
export interface LdvArchimateEdge {
  sourceMarker: Marker;
  targetMarker: Marker;
  dashArray: string | null;
  reversed: boolean;
  verb: string;
  accessType?: AccessType;
}

function fallback(e: Edge, data: LdvEdgeData, reason: string): Edge {
  return { ...e, data: { ...data, archimateReason: reason } };
}

function crudFlags(d: LdvEdgeData) {
  return { create: d.crudCreate, read: d.crudRead, update: d.crudUpdate, delete: d.crudDelete };
}

function drawioEdge(e: Edge, d: LdvEdgeData, rt: ArchimateRelationTypeInput): Edge {
  const mapping = relationArchimate([rt], d.relType, crudFlags(d));
  if (!mapping) return fallback(e, d, "unmapped_relationship");
  const opts = { ...mapping, flow: d.flowDirection };
  const ends = relationshipEnds(mapping.relationship, opts)!;
  return mappedEdge(e, d, {
    sourceMarker: ends.atStart,
    targetMarker: ends.atEnd,
    dashArray: ARCHIMATE_LINE_DASHES[archimateLinePatternKey(ends.line)],
    reversed: archimateTargetEnds(mapping.relationship, opts) === "start",
    verb: d.relLabel,
    accessType: mapping.accessType,
  });
}

function nativeEdge(
  e: Edge,
  d: LdvEdgeData,
  rt: RelationType,
  elements: ReadonlyMap<string, string>,
): Edge {
  const resolved = resolveRelation(rt, crudFlags(d));
  if (!resolved) return fallback(e, d, "unmapped_relationship");
  const [nativeSource, nativeTarget] = orientedEnds(resolved, e.source, e.target);
  const source = elements.get(nativeSource);
  const target = elements.get(nativeTarget);
  if (!source || !target) return fallback(e, d, "unresolved_endpoint");
  if (!isRelationshipAllowed(source, target, resolved.relationship))
    return fallback(e, d, "invalid_relationship");
  const style = connectionStyle(resolved.relationship, {
    accessType: resolved.access ?? undefined,
  });
  return mappedEdge(e, d, {
    ...style,
    reversed: resolved.reversed,
    sourceMarker: resolved.reversed ? style.targetMarker : style.sourceMarker,
    targetMarker: resolved.reversed ? style.sourceMarker : style.targetMarker,
    verb: d.relLabel,
    ...(resolved.access ? { accessType: resolved.access } : {}),
  });
}

function mappedEdge(e: Edge, d: LdvEdgeData, archimate: LdvArchimateEdge): Edge {
  const plain = { ...e };
  delete plain.markerStart;
  delete plain.markerEnd;
  return { ...plain, data: { ...d, archimate, relLabel: "" } };
}

export function decorateArchimateEdges(
  edges: Edge[],
  relationTypes: readonly RelationType[],
  opts: { notation: LdvNotation; elements: ReadonlyMap<string, string> },
): Edge[] {
  if (opts.notation === "standard") return edges;
  const types = new Map(relationTypes.map((rt) => [rt.key, rt]));
  return edges.map((e) => {
    const d = e.data as LdvEdgeData | undefined;
    if (!d || d.relType === HIERARCHY_EDGE_TYPE || d.count !== undefined) return e;
    const type = types.get(d.relType ?? "");
    if (!type) return fallback(e, d, "unmapped_relationship");
    return opts.notation === "archimate-4.0"
      ? drawioEdge(e, d, type)
      : nativeEdge(e, d, type, opts.elements);
  });
}
export function ldvEdgeTitle(data: LdvEdgeData | undefined): string | undefined {
  return (
    [data?.archimate?.verb, data?.archimateReason, data?.description].filter(Boolean).join("\n") ||
    undefined
  );
}

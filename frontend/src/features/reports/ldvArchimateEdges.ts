import type { Edge } from "@xyflow/react";
import { type ConnectionStyle, connectionStyle } from "@/features/archimate/engine/connectionStyle";
import { orientedEnds, resolveRelation } from "@/features/archimate/mapping/resolveMapping";
import {
  type AccessType,
  isRelationshipAllowed,
} from "@/features/archimate/taxonomy/relationships";
import type { DiagramNotation, RelationType } from "@/types";
import { HIERARCHY_EDGE_TYPE, type LdvEdgeData } from "./layeredDependencyLayout";

export interface LdvArchimateEdge extends ConnectionStyle {
  verb: string;
  accessType?: AccessType;
}

function fallback(e: Edge, data: LdvEdgeData, reason: string): Edge {
  return { ...e, data: { ...data, archimateReason: reason } };
}

function nativeEdge(
  e: Edge,
  d: LdvEdgeData,
  rt: RelationType | undefined,
  elements: ReadonlyMap<string, string>,
): Edge {
  if (!rt) return fallback(e, d, "unmapped_relationship");
  const resolved = resolveRelation(rt, {
    create: d.crudCreate,
    read: d.crudRead,
    update: d.crudUpdate,
    delete: d.crudDelete,
  });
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
  const archimate: LdvArchimateEdge = {
    ...style,
    sourceMarker: resolved.reversed ? style.targetMarker : style.sourceMarker,
    targetMarker: resolved.reversed ? style.sourceMarker : style.targetMarker,
    verb: d.relLabel,
    ...(resolved.access ? { accessType: resolved.access } : {}),
  };
  const plain = { ...e };
  delete plain.markerStart;
  delete plain.markerEnd;
  return { ...plain, data: { ...d, archimate, relLabel: "" } };
}

export function decorateArchimateEdges(
  edges: Edge[],
  relationTypes: readonly RelationType[],
  opts: { notation: DiagramNotation; elements: ReadonlyMap<string, string> },
): Edge[] {
  if (opts.notation !== "archimate") return edges;
  const types = new Map(relationTypes.map((rt) => [rt.key, rt]));
  return edges.map((e) => {
    const d = e.data as LdvEdgeData | undefined;
    if (!d || d.relType === HIERARCHY_EDGE_TYPE || d.count !== undefined) return e;
    return nativeEdge(e, d, types.get(d.relType ?? ""), opts.elements);
  });
}
export function ldvEdgeTitle(data: LdvEdgeData | undefined): string | undefined {
  return (
    [data?.archimate?.verb, data?.archimateReason, data?.description].filter(Boolean).join("\n") ||
    undefined
  );
}

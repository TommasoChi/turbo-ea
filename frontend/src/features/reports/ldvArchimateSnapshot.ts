import type { Edge, Node } from "@xyflow/react";
import { resolveLdvShape } from "@/features/archimate/mapping/resolveLdvShape";
import { orientedEnds, resolveRelation } from "@/features/archimate/mapping/resolveMapping";
import { isRelationshipAllowed } from "@/features/archimate/taxonomy/relationships";
import { compareStrings } from "@/lib/compareStrings";
import { runsAgainstType } from "@/lib/relationSort";
import { isRelationInEffect, todayLifecycleMs } from "@/lib/relationLifecycle";
import { parseDate } from "@/lib/lifecycleAtDate";
import type {
  ArchimateLdvCreationViewpoint,
  ArchimateLdvHostContext,
  ArchimateLdvReviewedCard,
  ArchimateLdvReviewedRelation,
  ArchimateLdvScope,
  RelationType,
} from "@/types";
import {
  type GEdge,
  type GNode,
  HIERARCHY_EDGE_TYPE,
  LDV_NODE_H,
  LDV_NODE_W,
  type LdvEdgeData,
} from "./layeredDependencyLayout";
import { absolutePosition, exportRoute } from "./ldvEdgeRouting";
import { boxSize } from "./ldvLaneSizing";

export type LdvArchimateSnapshot = ReturnType<typeof captureLdvArchimateSnapshot>;
export type LdvArchimateChoices = Record<string, string>;

const relationPairKey = (edge: GEdge) => JSON.stringify([edge.type, ...[edge.source, edge.target].sort(compareStrings)]);
const representativeKey = (edge: GEdge) => JSON.stringify([edge.source, edge.target, edge.description ?? null, edge.lifecycle ?? {}, edge.attributes ?? {}]);

function lifecycleBreadth(edge: GEdge, dateMs: number): [number, number] {
  if (!edge.lifecycle || Object.keys(edge.lifecycle).length === 0) return [2, Infinity];
  return [isRelationInEffect(edge.lifecycle, dateMs) ? 1 : 0, parseDate(edge.lifecycle.endOfLife) ?? Infinity];
}

function broaderRelation(candidate: GEdge, current: GEdge, dateMs: number): GEdge {
  const [rank, end] = lifecycleBreadth(candidate, dateMs);
  const [heldRank, heldEnd] = lifecycleBreadth(current, dateMs);
  if (rank !== heldRank) return rank > heldRank ? candidate : current;
  if (end !== heldEnd) return end > heldEnd ? candidate : current;
  return (candidate.id ?? "") < (current.id ?? "") ? candidate : current;
}

export function summarizeLdvRelations(edges: GEdge[], representatives: readonly GEdge[] = [], dateMs = todayLifecycleMs()): GEdge[] {
  const originals = new Map(representatives.map((edge) => [relationPairKey(edge), representativeKey(edge)]));
  const grouped = new Map<string, GEdge[]>();
  for (const edge of edges) {
    const key = relationPairKey(edge);
    const rows = grouped.get(key);
    if (rows) rows.push(edge);
    else grouped.set(key, [edge]);
  }
  return [...grouped].map(([key, rows]) => {
    const original = rows.find((row) => representativeKey(row) === originals.get(key));
    let selected = original ?? rows[0];
    if (!original) {
      for (let i = 1; i < rows.length; i++) {
        selected = broaderRelation(rows[i], selected, dateMs);
      }
    }
    return { ...selected, id: undefined, representativeId: selected.id, records: rows.flatMap((row) => row.id ? [{ ...row, id: row.id }] : row.records ?? []) };
  });
}

export function expandLdvRelationRecords(edges: readonly GEdge[]): GEdge[] {
  return edges.flatMap((edge) =>
    edge.records?.length
      ? edge.records.map((record) => ({
          label: edge.label,
          reverse_label: edge.reverse_label,
          ...record,
          description: record.description ?? undefined,
        }))
      : [edge],
  );
}

export function storedLdvRelationRecords(raw: GEdge[], visible: GEdge[]): GEdge[] {
  const ids = new Set(expandLdvRelationRecords(visible).map((edge) => edge.id));
  return expandLdvRelationRecords(raw).filter((edge) => edge.id && ids.has(edge.id));
}

export function captureLdvArchimateSnapshot(
  live: Node[],
  drawn: Edge[],
  graph: GNode[],
  records: GEdge[],
  relationTypes: RelationType[],
  host: ArchimateLdvHostContext,
) {
  const byId = new Map(live.map((node) => [node.id, node]));
  const rawById = new Map(graph.map((node) => [node.id, node]));
  const cards = live.flatMap((node) => {
    const raw = rawById.get(node.id);
    if (
      node.type !== "ldvNode" ||
      node.hidden ||
      !raw ||
      raw.proposed ||
      raw.changeKind === "added"
    )
      return [];
    const position = absolutePosition(node, byId);
    const { w, h } = boxSize(node, LDV_NODE_W, LDV_NODE_H);
    return [{ ...raw, bounds: { ...position, width: w, height: h } }];
  });
  const ids = new Set(cards.map((card) => card.id));
  const centres = new Map(
    cards.map((card) => [
      card.id,
      { x: card.bounds.x + card.bounds.width / 2, y: card.bounds.y + card.bounds.height / 2 },
    ]),
  );
  const seen = new Set<string>();
  const drawnById = new Map(drawn.map((edge) => [edge.id, edge]));
  const drawnByPair = new Map(
    drawn.map((edge) => [
      JSON.stringify([
        (edge.data as LdvEdgeData | undefined)?.relType,
        ...[edge.source, edge.target].sort(compareStrings),
      ]),
      edge,
    ]),
  );
  const relations = expandLdvRelationRecords(records).flatMap((record) => {
    if (
      !record.id ||
      seen.has(record.id) ||
      record.type === HIERARCHY_EDGE_TYPE ||
      !ids.has(record.source) ||
      !ids.has(record.target)
    )
      return [];
    seen.add(record.id);
    const edge = drawnById.get(record.id) ?? drawnByPair.get(relationPairKey(record));
    const data = edge?.data as LdvEdgeData | undefined;
    const route = edge
      ? exportRoute({
          sourceHandle: edge.sourceHandle,
          targetHandle: edge.targetHandle,
          sourceCentre: centres.get(edge.source),
          targetCentre: centres.get(edge.target),
          waypoints: data?.waypoints,
          centerY: data?.centerY,
          anchors: data?.anchors,
        })
      : {};
    const bends = (route.waypoints ?? []).filter(
      (point) => Number.isFinite(point.x) && Number.isFinite(point.y),
    );
    return [
      { ...record, bendpoints: edge?.source === record.target ? [...bends].reverse() : bends },
    ];
  });
  return structuredClone({ cards, relations, relationTypes, host_context: host });
}

export function reviewLdvArchimateSnapshot(
  snapshot: LdvArchimateSnapshot,
  scopes: readonly ArchimateLdvScope[],
  viewpoint: ArchimateLdvCreationViewpoint | undefined,
  choices: LdvArchimateChoices,
  acknowledged: ReadonlySet<string>,
) {
  const cards = snapshot.cards.map((card) => {
    const resolved = resolveLdvShape(card.type, card.subtype, scopes);
    const candidates = resolved.candidates.filter((candidate) =>
      viewpoint?.allowed_object_keys.includes(candidate.element_type),
    );
    const choice = choices[card.id];
    const base = { id: card.id, label: card.name, bounds: card.bounds, candidates };
    if (choice === "exclude")
      return { ...base, element_type: null, decision: "exclude" as const, reason: null };
    const element = choice ?? resolved.element_type;
    const eligible = candidates.some((candidate) => candidate.element_type === element);
    const reason = eligible ? null : (resolved.reason ?? "viewpoint_mismatch");
    const row: ArchimateLdvReviewedCard = {
      ...base,
      element_type: eligible ? element : null,
      decision: choice ? "explicit" : "auto",
    };
    return { ...row, reason, candidates };
  });
  const byId = new Map(cards.map((card) => [card.id, card]));
  const typeById = new Map(snapshot.cards.map((card) => [card.id, card.type]));
  const rtByKey = new Map(snapshot.relationTypes.map((rt) => [rt.key, rt]));
  const relations: ArchimateLdvReviewedRelation[] = snapshot.relations.map((record) => {
    const source = byId.get(record.source)!;
    const target = byId.get(record.target)!;
    const rt = rtByKey.get(record.type);
    const resolved =
      rt &&
      resolveRelation(rt, {
        create: record.crudCreate,
        read: record.crudRead,
        update: record.crudUpdate,
        delete: record.crudDelete,
      });
    const [inventorySource, inventoryTarget] = runsAgainstType(
      rt,
      typeById.get(source.id),
      typeById.get(target.id),
    )
      ? [target, source]
      : [source, target];
    const [nativeSource, nativeTarget] = resolved
      ? orientedEnds(resolved, inventorySource, inventoryTarget)
      : [inventorySource, inventoryTarget];
    const reason = relationshipReason(nativeSource, nativeTarget, resolved);
    const base = {
      id: record.id!,
      source: record.source,
      target: record.target,
      bendpoints:
        nativeSource.id !== record.source ? [...record.bendpoints].reverse() : record.bendpoints,
    };
    if (reason)
      return {
        ...base,
        native_source: null,
        native_target: null,
        relationship_type: null,
        access_type: null,
        decision: "exclude",
        reason,
        acknowledged: reason !== "excluded_endpoint" && acknowledged.has(`${record.id}:${reason}`),
      };
    return {
      ...base,
      native_source: nativeSource.id,
      native_target: nativeTarget.id,
      relationship_type: resolved!.relationship,
      access_type: resolved!.access,
      decision: "include",
      reason: null,
      acknowledged: false,
    };
  });
  const includedCards = cards.filter((card) => card.decision !== "exclude");
  return {
    cards,
    relations,
    includedCardCount: includedCards.filter((card) => card.element_type !== null).length,
    includedRelationCount: relations.filter((relation) => relation.decision === "include").length,
    ready:
      !!viewpoint &&
      includedCards.length > 0 &&
      includedCards.every((card) => !!card.element_type) &&
      relations.every(
        (relation) =>
          relation.decision === "include" ||
          relation.reason === "excluded_endpoint" ||
          relation.acknowledged,
      ),
  };
}

function relationshipReason(
  source: ArchimateLdvReviewedCard,
  target: ArchimateLdvReviewedCard,
  resolved: ReturnType<typeof resolveRelation> | undefined,
): string | null {
  if (source.decision === "exclude" || target.decision === "exclude") return "excluded_endpoint";
  if (!resolved) return "unmapped_relationship";
  if (!source.element_type || !target.element_type) return "unresolved_endpoint";
  if (!isRelationshipAllowed(source.element_type, target.element_type, resolved.relationship))
    return "invalid_relationship";
  return null;
}

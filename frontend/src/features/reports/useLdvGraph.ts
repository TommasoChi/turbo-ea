import { useMemo } from "react";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { useArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import { authReadScope } from "@/lib/authReadScope";
import type { ArchimateLdvScope, DiagramNotation } from "@/types";
import type { GEdge, GNode } from "./layeredDependencyLayout";
import { useLdvNotation } from "./ldvDisplaySettings";

const EMPTY_NODES: GNode[] = [];
const EMPTY_EDGES: GEdge[] = [];
const EMPTY_SCOPES: ArchimateLdvScope[] = [];
type Graph = { nodes: GNode[]; edges: GEdge[] };

export function useLdvGraph(userId: string | undefined, showLdv: boolean) {
  const { user } = useAuthContext();
  const readScope = JSON.stringify([userId, authReadScope(user)]);
  const { archimateLoaded, archimateEnabled } = useArchimateEnabled();
  const [notation, onNotationChange] = useLdvNotation(userId);
  const nativeRequested = showLdv && archimateEnabled && notation === "archimate";
  const { scopes, loading: mappingLoading, error, retry } = useArchimateLdvScopes(nativeRequested);
  const graphPath = archimateEnabled
    ? "/reports/dependencies?include_relation_records=true"
    : "/reports/dependencies";
  const query = useApiQuery<Graph, Graph & { viewer: string | undefined }>(
    archimateLoaded ? graphPath : null,
    {
      keepPreviousData: false,
      refetchKey: readScope,
      select: (graph, _path, viewer) => ({
        ...graph,
        viewer: typeof viewer === "string" ? viewer : undefined,
      }),
    },
  );
  const graph = query.data?.viewer === readScope ? query.data : undefined;
  const detailed = nativeRequested && !mappingLoading && !error;
  const summaries = graph?.edges ?? EMPTY_EDGES;
  const edges = useMemo(
    () =>
      detailed
        ? summaries.flatMap((edge) =>
            edge.records?.length
              ? edge.records.map((record) => ({
                  label: edge.label,
                  reverse_label: edge.reverse_label,
                  ...record,
                  description: record.description ?? undefined,
                }))
              : [edge],
          )
        : summaries,
    [detailed, summaries],
  );
  const effectiveNotation: DiagramNotation = detailed ? "archimate" : "standard";
  const visibleScopes = detailed ? scopes : EMPTY_SCOPES;
  const archimate = useMemo(
    () =>
      archimateEnabled
        ? {
            notation,
            effectiveNotation,
            onNotationChange,
            scopes: visibleScopes,
            error,
            onRetry: retry,
          }
        : undefined,
    [archimateEnabled, notation, effectiveNotation, onNotationChange, visibleScopes, error, retry],
  );
  return {
    nodes: graph?.nodes ?? EMPTY_NODES,
    edges,
    loading: !archimateLoaded || query.loading,
    error: query.error,
    archimate,
  };
}

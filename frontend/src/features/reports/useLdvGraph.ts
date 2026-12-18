import { useCallback, useMemo } from "react";
import { useAuthContext } from "@/hooks/AuthContext";
import { useApiQuery } from "@/hooks/useApiQuery";
import { useArchimateEnabled } from "@/hooks/useArchimateEnabled";
import { useArchimateLdvScopes } from "@/hooks/useArchimateLdvScopes";
import { authReadScope } from "@/lib/authReadScope";
import { useMetamodel } from "@/hooks/useMetamodel";
import type { ArchimateLdvScope, LdvNotation } from "@/types";
import type { GEdge, GNode } from "./layeredDependencyLayout";
import { useLdvNotation } from "./ldvDisplaySettings";
import { expandLdvRelationRecords } from "./ldvArchimateSnapshot";

const EMPTY_NODES: GNode[] = [];
const EMPTY_EDGES: GEdge[] = [];
const EMPTY_SCOPES: ArchimateLdvScope[] = [];
type Graph = { nodes: GNode[]; edges: GEdge[] };

function useViewNotation(userId: string | undefined, showLdv: boolean, archimateEnabled: boolean) {
  const [notation, onNotationChange] = useLdvNotation(userId);
  const { loading: metaLoading, error: metaError, invalidateCache } = useMetamodel();
  const nativeRequested = showLdv && archimateEnabled && notation === "archimate-3.2";
  const mapped = nativeRequested || (showLdv && notation === "archimate-4.0");
  const { scopes, loading: mappingLoading, error: nativeError, retry } = useArchimateLdvScopes(nativeRequested);
  const error = mapped && (metaError || nativeError);
  const detailed = mapped && !error && !metaLoading && !mappingLoading;
  const onRetry = useCallback(() => {
    if (metaError) void invalidateCache().catch(() => { /* Keep Retry available. */ });
    if (nativeRequested) retry();
  }, [metaError, invalidateCache, nativeRequested, retry]);
  const effectiveNotation: LdvNotation = detailed ? notation : "standard";
  const visibleScopes = detailed && nativeRequested ? scopes : EMPTY_SCOPES;
  return useMemo(() => ({
    notation,
    effectiveNotation,
    nativeEnabled: archimateEnabled,
    onNotationChange,
    scopes: visibleScopes,
    error,
    onRetry,
  }), [notation, effectiveNotation, archimateEnabled, onNotationChange, visibleScopes, error, onRetry]);
}

export function useLdvGraph(userId: string | undefined, showLdv: boolean) {
  const { user } = useAuthContext();
  const readScope = JSON.stringify([userId, authReadScope(user)]);
  const { archimateLoaded, archimateEnabled } = useArchimateEnabled();
  const archimate = useViewNotation(userId, showLdv, archimateEnabled);
  const graphPath = "/reports/dependencies?include_relation_records=true";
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
  const summaries = graph?.edges ?? EMPTY_EDGES;
  const recordEdges = useMemo(() => expandLdvRelationRecords(summaries), [summaries]);
  const edges = archimate.effectiveNotation === "standard" ? summaries : recordEdges;
  return {
    nodes: graph?.nodes ?? EMPTY_NODES,
    edges,
    summaryEdges: summaries,
    recordEdges,
    refresh: query.refetch,
    loading: !archimateLoaded || query.loading,
    error: query.error,
    archimate,
  };
}

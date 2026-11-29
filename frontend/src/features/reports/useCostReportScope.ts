import { useCallback, useMemo, useRef, useState } from "react";
import { api } from "@/api/client";
import { expandScopeIds } from "@/hooks/useCardScope";
import type { CardSearchSource } from "@/hooks/useCardSearch";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { loadAllPages } from "@/lib/loadAllPages";

export interface ScopeSource {
  url: string;
  type: string;
}

export const COST_SCOPE_SOURCE: ScopeSource = {
  url: "/reports/cost-scope",
  type: "Application,ITComponent",
};
export const INITIATIVE_SCOPE_SOURCE: ScopeSource = {
  url: "/reports/ppm/initiative-scope",
  type: "Initiative",
};

export function scopeSearchSource(url: string): CardSearchSource {
  return (params) => api.get(`${url}?${params.toString()}`);
}

export const costScopeSource = scopeSearchSource(COST_SCOPE_SOURCE.url);
export const initiativeScopeSource = scopeSearchSource(INITIATIVE_SCOPE_SOURCE.url);

type ScopeCard = Awaited<ReturnType<CardSearchSource>>["items"][number];

export function useCostReportScope(
  activeTypes: string[],
  source: ScopeSource = COST_SCOPE_SOURCE,
) {
  const [scopeIds, setRoots] = useState<string[]>([]);
  const [nodes, setNodes] = useState<ScopeCard[] | null>(null);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const nodesRef = useRef(nodes);
  nodesRef.current = nodes;
  const activeKey = activeTypes.join(",");

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      if (!scopeIds.length) {
        setNodes(null);
        setError(false);
        return;
      }
      setNodes(null);
      setError(false);
      try {
        const loaded = await loadAllPages(
          (page) => {
            const params = new URLSearchParams({
              type: source.type,
              page: String(page),
              page_size: "1000",
            });
            return api.get<Awaited<ReturnType<CardSearchSource>>>(`${source.url}?${params}`, {
              signal,
            });
          },
          (result) => result.items,
          isCurrent,
        );
        if (loaded && isCurrent()) setNodes(loaded.items);
      } catch {
        if (isCurrent()) setError(true);
      }
    },
    [scopeIds.length > 0, attempt, source.url, source.type],
  );

  const activeNodes = useMemo(
    () => (nodes ?? []).filter((node) => activeKey.split(",").includes(node.type)),
    [nodes, activeKey],
  );
  const effectiveScopeIds = useMemo(() => {
    const ids = new Set(activeNodes.map((node) => node.id));
    return scopeIds.filter((id) => ids.has(id));
  }, [activeNodes, scopeIds]);
  const closure = useMemo(
    () => (effectiveScopeIds.length ? expandScopeIds(effectiveScopeIds, activeNodes) : null),
    [effectiveScopeIds, activeNodes],
  );
  const setScopeIds = useCallback(
    (ids: string[]) => {
      if (nodes && ids.some((id) => !nodes.some((node) => node.id === id))) {
        setNodes(null);
        setAttempt((n) => n + 1);
      }
      setRoots((previous) => {
        const activeIds = new Set(activeNodes.map((node) => node.id));
        return [...new Set([...previous.filter((id) => !activeIds.has(id)), ...ids])];
      });
    },
    [activeNodes, nodes],
  );
  const restore = useCallback((ids: string[]) => {
    const current = nodesRef.current;
    if (current && ids.some((id) => !current.some((node) => node.id === id))) {
      setNodes(null);
      setAttempt((n) => n + 1);
    }
    setRoots(ids);
  }, []);
  const clear = useCallback(() => {
    setNodes(null);
    setRoots([]);
  }, []);
  return {
    scopeIds,
    effectiveScopeIds,
    closure,
    setScopeIds,
    restore,
    clear,
    loading: scopeIds.length > 0 && nodes === null && !error,
    error,
    retry: () => {
      setError(false);
      setNodes(null);
      setAttempt((n) => n + 1);
    },
  };
}

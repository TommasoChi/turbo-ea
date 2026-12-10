import { useRef, useState } from "react";
import { api, isAbortError } from "@/api/client";
import { useAbortableEffect } from "@/hooks/useLatestRequest";

export interface CardBreakdown {
  /** The card's whole TCO (includes the `__other__` residual, which has no column of its own). */
  total: number;
  items: Record<string, number>;
}

interface SankeyBreakdownResponse {
  nodes: { id: string; type: string; cost?: number; costs?: Record<string, number> }[];
}

/**
 * Per-card cost-item breakdown, from the Sankey endpoint (the only one that carries it).
 * `breakdown` is null while loading and while disabled.
 */
export function useCostBreakdown(args: {
  enabled: boolean;
  typeParam: string;
  fiscalYear: number | null;
  /** The `card_filters` query value of the report's field and relation filters. */
  cardFilters?: string;
  refreshVersion?: number;
  /** Who is asking (the page's user): a change of principal never keeps the previous map. */
  principalKey?: string;
  groupBy?: string;
  getReport?: typeof api.get;
}): { breakdown: Map<string, CardBreakdown> | null } {
  const { enabled, typeParam, fiscalYear, cardFilters, refreshVersion, principalKey, groupBy, getReport = api.get } = args;
  const [breakdown, setBreakdown] = useState<Map<string, CardBreakdown> | null>(null);

  // A reload (refreshVersion alone) keeps the map on screen; any other change of the key, the principal included, clears it.
  const keyRef = useRef("");

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      const key = JSON.stringify([enabled, principalKey, typeParam, fiscalYear, cardFilters, groupBy]);
      if (key !== keyRef.current) {
        keyRef.current = key;
        setBreakdown(null);
      }
      if (!enabled) return;
      const p = new URLSearchParams({ type: typeParam, cost_field: "costTotalAnnual" });
      if (fiscalYear != null) p.set("fiscal_year", String(fiscalYear));
      if (cardFilters) p.set("card_filters", cardFilters);
      if (groupBy) p.set("group_by", groupBy);
      let r: SankeyBreakdownResponse;
      try {
        r = await getReport<SankeyBreakdownResponse>(`/reports/cost-sankey?${p}`, { signal });
      } catch (err) {
        // An empty map ends the loading state (a failed reload keeps the map it has); a superseded request stays silent.
        if (isCurrent() && !isAbortError(err)) setBreakdown((prev) => prev ?? new Map());
        return;
      }
      if (!isCurrent()) return;
      const map = new Map<string, CardBreakdown>();
      for (const n of r.nodes) {
        if (n.type === "CostItem" || n.type === "Group") continue;
        map.set(n.id, { total: n.cost ?? 0, items: n.costs ?? {} });
      }
      setBreakdown(map);
    },
    [enabled, typeParam, fiscalYear, cardFilters, refreshVersion, groupBy, getReport],
  );

  return { breakdown };
}

import { useState } from "react";
import { api } from "@/api/client";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { loadAllPages } from "@/lib/loadAllPages";
import type { BuildCostParams, BuildCostResponse } from "@/types";

const PAGE_SIZE = 10000;

export function useBuildCostData({ fiscalYear, groupBy, cardFilters, hold = false }: BuildCostParams) {
  const [data, setData] = useState<BuildCostResponse | null>(null);
  // The grouping `data` was served for: `groupBy` moves before the answer lands.
  const [servedGroupBy, setServedGroupBy] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      if (hold) return;
      setError(false);
      setLoading(true);
      try {
        const loaded = await loadAllPages(
          (page) => {
            const qs = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
            if (fiscalYear !== null) qs.set("fiscal_year", String(fiscalYear));
            if (groupBy) qs.set("group_by", groupBy);
            if (cardFilters) qs.set("card_filters", cardFilters);
            return api.get<BuildCostResponse>(`/reports/ppm/build-cost?${qs}`, { signal });
          },
          (result) => result.rows,
          isCurrent,
        );
        if (loaded && isCurrent()) {
          setData({ ...loaded.first, rows: loaded.items });
          setServedGroupBy(groupBy);
          setLoading(false);
        }
      } catch {
        if (isCurrent()) {
          setError(true);
          setLoading(false);
        }
      }
    },
    [fiscalYear, groupBy, cardFilters, hold, attempt],
  );

  return { data, servedGroupBy, loading, error, retry: () => setAttempt((n) => n + 1) };
}

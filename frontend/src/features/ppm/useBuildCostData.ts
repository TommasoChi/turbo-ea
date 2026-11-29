import { useState } from "react";
import { api } from "@/api/client";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import type { BuildCostResponse } from "@/types";

const PAGE_SIZE = 2000;

interface Params {
  fiscalYear: number | null;
  groupBy: string | null;
  cardFilters: string | undefined;
}

export function useBuildCostData({ fiscalYear, groupBy, cardFilters }: Params) {
  const [data, setData] = useState<BuildCostResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      setError(false);
      setLoading(true);
      try {
        let first: BuildCostResponse | null = null;
        const rows: BuildCostResponse["rows"] = [];
        const seen = new Set<string>();
        let page = 1;
        do {
          const qs = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
          if (fiscalYear !== null) qs.set("fiscal_year", String(fiscalYear));
          if (groupBy) qs.set("group_by", groupBy);
          if (cardFilters) qs.set("card_filters", cardFilters);
          const result = await api.get<BuildCostResponse>(`/reports/ppm/build-cost?${qs}`, {
            signal,
          });
          if (!isCurrent()) return;
          first ??= result;
          if (result.total !== first.total || (!result.rows.length && rows.length < first.total))
            throw new Error("Incomplete build cost pages");
          for (const r of result.rows) {
            if (seen.has(r.id)) throw new Error("Overlapping build cost pages");
            seen.add(r.id);
          }
          rows.push(...result.rows);
          if (rows.length > first.total) throw new Error("Incomplete build cost pages");
          page += 1;
        } while (rows.length < first.total);
        if (isCurrent()) {
          setData({ ...first, rows });
          setLoading(false);
        }
      } catch {
        if (isCurrent()) {
          setError(true);
          setLoading(false);
        }
      }
    },
    [fiscalYear, groupBy, cardFilters, attempt],
  );

  return { data, loading, error, retry: () => setAttempt((n) => n + 1) };
}

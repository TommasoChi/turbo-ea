import { useMemo, useState } from "react";
import { fetchCardsByIds } from "@/api/cardsByIds";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import type { BuildCostInitiative } from "@/types";

export type InitiativeAttributes = Record<string, unknown>;

/** The card attributes of the listed initiatives: the report payload carries none of them. */
export function useInitiativeAttributes(initiatives: BuildCostInitiative[]) {
  const [attributes, setAttributes] = useState<Map<string, InitiativeAttributes>>(new Map());
  const [loadFailed, setLoadFailed] = useState(false);

  const idsKey = useMemo(
    () =>
      initiatives
        .map((i) => i.id)
        .sort()
        .join(","),
    [initiatives],
  );
  useAbortableEffect(
    async ({ signal, isCurrent }) => {
      if (idsKey === "") return;
      try {
        const cards = await fetchCardsByIds(idsKey.split(","), { signal });
        if (!isCurrent()) return;
        setAttributes(new Map(cards.map((c) => [c.id, c.attributes ?? {}])));
        setLoadFailed(false);
      } catch {
        if (isCurrent()) setLoadFailed(true);
      }
    },
    [idsKey],
  );

  return { attributes, loadFailed };
}

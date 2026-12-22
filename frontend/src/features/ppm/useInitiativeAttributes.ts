import { useMemo, useState } from "react";
import { fetchCardsByIds } from "@/api/cardsByIds";
import { useAbortableEffect } from "@/hooks/useLatestRequest";
import { compareStrings } from "@/lib/compareStrings";
import type { BuildCostInitiative } from "@/types";

export type InitiativeAttributes = Record<string, unknown>;

/** The card attributes and subtypes of the listed initiatives: the report payload carries none of them. */
export function useInitiativeAttributes(initiatives: BuildCostInitiative[]) {
  const [attributes, setAttributes] = useState<Map<string, InitiativeAttributes>>(new Map());
  const [subtypes, setSubtypes] = useState<Map<string, string | null>>(new Map());
  const [loadFailed, setLoadFailed] = useState(false);

  const idsKey = useMemo(
    () =>
      initiatives
        .map((i) => i.id)
        .sort(compareStrings)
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
        setSubtypes(new Map(cards.map((c) => [c.id, c.subtype ?? null])));
        setLoadFailed(false);
      } catch {
        if (isCurrent()) setLoadFailed(true);
      }
    },
    [idsKey],
  );

  return { attributes, subtypes, loadFailed };
}

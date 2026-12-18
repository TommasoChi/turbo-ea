import { useApiQuery } from "@/hooks/useApiQuery";
import type { AutomationVocabulary } from "@/types";
import { vocabularyPath } from "./api";

/** The server's trigger, field, operator and action tables for a card type. */
export function useVocabulary(subjectType: string | null) {
  const { data, loading, error } = useApiQuery<AutomationVocabulary>(
    subjectType ? vocabularyPath(subjectType) : null,
  );
  return { vocabulary: data, loading, error };
}

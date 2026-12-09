import type { ArchimateLdvScope, ArchimateLdvShapeResolution } from "@/types";

export function resolveLdvShape(
  typeKey: string,
  subtypeKey: string | null | undefined,
  scopes: readonly ArchimateLdvScope[],
): ArchimateLdvShapeResolution {
  const exact =
    subtypeKey == null
      ? undefined
      : scopes.find(
          (scope) => scope.card_type_key === typeKey && scope.card_subtype_key === subtypeKey,
        );
  const scope =
    exact ??
    scopes.find(
      (candidate) => candidate.card_type_key === typeKey && candidate.card_subtype_key === null,
    );
  if (!scope) return { candidates: [], element_type: null, reason: "unmapped" };
  const candidates = [...scope.candidates].sort((a, b) => a.mapping_id.localeCompare(b.mapping_id));
  if (!candidates.length) return { candidates, element_type: null, reason: "no_eligible_shape" };
  const resolved =
    candidates.length === 1
      ? candidates[0]
      : candidates.find((candidate) => candidate.mapping_id === scope.default_mapping_id);
  return {
    candidates,
    element_type: resolved?.element_type ?? null,
    reason: resolved ? null : "ambiguous",
  };
}

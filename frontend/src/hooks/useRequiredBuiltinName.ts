import { useCallback } from "react";
import { useTranslation } from "react-i18next";
import { useTypeLabel } from "@/hooks/useResolveLabel";
import { requiredBuiltinLabelKey } from "@/lib/requiredBuiltins";
import type { MetamodelTranslations } from "@/types";

/**
 * Names a mandatory built-in attribute (#1527) — `description`, `lifecycle`,
 * `subtype` — in the user's language; null for a key this build does not
 * know, so the caller can fall back to the server's label.
 */
export function useRequiredBuiltinName(): (key: string) => string | null {
  const { t } = useTranslation("cards");
  return useCallback(
    (key: string) => {
      const labelKey = requiredBuiltinLabelKey(key);
      return labelKey ? t(labelKey) : null;
    },
    [t],
  );
}

/** A required stakeholder role as the server names it: its key, English
 * label and translations (a breakdown's `blocked_by_required_roles` entry or
 * an approval refusal's `stakeholder_role` entry). */
export interface RequiredRoleLike {
  key: string;
  label?: string | null;
  translations?: MetamodelTranslations | null;
}

/**
 * Names a required stakeholder role without an eligible holder (#1527) so it reads as a
 * role among field names — "Stakeholder: Sponsor" — with the role's label in
 * the user's language (its translations, then its English label).
 */
export function useRequiredRoleName(): (role: RequiredRoleLike) => string {
  const { t } = useTranslation("cards");
  const typeLabel = useTypeLabel();
  return useCallback(
    (role: RequiredRoleLike) =>
      t("requiredRole", {
        role: typeLabel({
          key: role.key,
          label: role.label ?? "",
          translations: role.translations ?? undefined,
        }),
      }),
    [t, typeLabel],
  );
}

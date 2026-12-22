/**
 * How the data-quality breakdown's factors are ordered and read (#1334).
 * Shared by the pill's tooltip and `DataQualityBreakdownContent`, the full
 * breakdown the pill and the sticky score bar open.
 */
import { useMemo } from "react";
import { useTranslation } from "react-i18next";
import { useMetamodel } from "@/hooks/useMetamodel";
import { useFieldLabel, useRelationLabel, useTypeLabel } from "@/hooks/useResolveLabel";
import { useRequiredBuiltinName, useRequiredRoleName } from "@/hooks/useRequiredBuiltinName";
import type { DataQualityBreakdown, DataQualityFactor, DataQualityRequiredRole, FieldDef } from "@/types";

/** The daily sweep can lag the live breakdown. Use the same score for headings and approval. */
export function breakdownScore(data: DataQualityBreakdown | undefined, stored: number): number {
  return Math.max(0, Math.min(100, Math.round(data?.score ?? stored)));
}

/** Only missing required custom fields pin AREA's score to zero. */
export function unlocksScore(f: DataQualityFactor, blocked: readonly string[]): boolean {
  return f.kind === "field" && blocked.includes(f.key);
}

export function rankUnmet(
  factors: DataQualityFactor[],
  blocked: readonly string[],
): DataQualityFactor[] {
  const unlocks = (f: DataQualityFactor) => Number(unlocksScore(f, blocked));
  return factors
    .filter((f) => !f.filled)
    .sort(
      (a, b) => unlocks(b) - unlocks(a) || (b.gain ?? 0) - (a.gain ?? 0),
    );
}

/** A relation type mandatory on both ends of a self-referencing type is two
 * slots with one key, told apart by `side`. */
export function factorKey(f: DataQualityFactor): string {
  return `${f.kind}:${f.key}:${f.side ?? ""}`;
}

/** How each factor reads: the action that fills it, its name once it counts,
 * and what filling it adds to the score. */
export function useFactorText(cardType: string | undefined) {
  const { t } = useTranslation(["cards", "common"]);
  const { getType, relationTypes } = useMetamodel();
  const fieldLabel = useFieldLabel();
  const relLabel = useRelationLabel();
  const typeLabel = useTypeLabel();
  const builtinName = useRequiredBuiltinName();
  const roleName = useRequiredRoleName();

  return useMemo(() => {
    const fields = new Map<string, FieldDef>();
    for (const section of (cardType && getType(cardType)?.fields_schema) || []) {
      for (const f of section.fields || []) fields.set(f.key, f);
    }
    const relation = (f: DataQualityFactor) => {
      const rt = relationTypes.find((r) => r.key === f.key);
      if (!rt) return null;
      return {
        verb: relLabel(rt, f.side === "target"),
        type: typeLabel(f.other_type_key ? getType(f.other_type_key) : undefined),
      };
    };
    const action = (f: DataQualityFactor): string => {
      switch (f.kind) {
        case "field": {
          const def = fields.get(f.key);
          return def ? t("dataQuality.fillField", { field: fieldLabel(def) }) : t("dataQuality.fillAField");
        }
        case "subtype":
          return t("dataQuality.selectSubtype");
        case "description":
          return t("dataQuality.addDescription");
        case "lifecycle":
          return t("dataQuality.setLifecycle");
        case "relation": {
          const r = relation(f);
          return r ? t("dataQuality.addRelation", r) : t("dataQuality.addRequiredRelation");
        }
        case "tag_group":
          return t("dataQuality.addTag", { group: f.name ?? "" });
        case "stakeholders":
          return t("dataQuality.assignStakeholder");
      }
    };
    const noun = (f: DataQualityFactor): string => {
      switch (f.kind) {
        case "field": {
          const def = fields.get(f.key);
          return def ? fieldLabel(def) : t("dataQuality.field");
        }
        case "subtype":
          return t("requiredBuiltin.subtype");
        case "description":
          return t("dataQuality.description");
        case "lifecycle":
          return t("dataQuality.lifecycle");
        case "relation": {
          const r = relation(f);
          return r ? t("dataQuality.relation", r) : t("dataQuality.requiredRelation");
        }
        case "tag_group":
          return f.name ?? "";
        case "stakeholders":
          return t("dataQuality.stakeholders");
      }
    };
    const requiredField = (key: string) => {
      const def = fields.get(key);
      return def ? fieldLabel(def) : t("dataQuality.field");
    };
    const approvalNames = (builtins: readonly string[], roles: readonly DataQualityRequiredRole[]) =>
      [...builtins.map(builtinName), ...roles.map(roleName)].filter(Boolean).join(", ");
    const gain = (f: DataQualityFactor, blocked: readonly string[]) =>
      unlocksScore(f, blocked) ? t("dataQuality.required") : t("dataQuality.raiseTo", { pct: f.gain });
    return { action, noun, requiredField, approvalNames, gain };
  }, [cardType, getType, relationTypes, fieldLabel, relLabel, typeLabel, builtinName, roleName, t]);
}

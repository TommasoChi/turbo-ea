import type { TFunction } from "i18next";
import { apiErrorMessage } from "@/api/client";
import type { AutomationProblem } from "@/types";
import { problemsOf } from "./api";

type Names = Record<string, string>;

/** A field in words: its label when the metamodel gives one, else a neutral phrase, never the raw key. */
export const fieldWord = (fieldNames: Names | undefined, key: unknown, unnamed: string) =>
  fieldNames?.[`attributes.${typeof key === "string" ? key : ""}`] ?? unnamed;

/**
 * The one sentence for a problem the server reported; a code the UI has no words for reads as a generic one.
 * `fieldNames` names the field a problem is about; a place without them says "a field".
 */
export function problemText(t: TFunction<"automations">, p: AutomationProblem, fieldNames?: Names): string {
  const noType = p.code === "card_type_unknown" && !p.params?.subject_type;
  // Only a group's own path (`conditions`, `conditions.members[i]`...) is a group too large; any other place is a list too long.
  const list = p.code === "too_many_members" && !/^conditions(\.members\[\d+\])*$/.test(p.path);
  return t(noType ? "when.cardTypeMissing" : list ? "value.tooMany" : `problems.${p.code}`, {
    min: p.params?.min as number | undefined,
    max: p.params?.max as number | undefined,
    placeholder: p.params?.placeholder as string | undefined,
    host: p.params?.host as string | undefined,
    name: p.params?.name as string | undefined,
    field: fieldWord(fieldNames, p.params?.field, t("sum.unknownField")),
    defaultValue: t("problems.unknown"),
  });
}

/**
 * Why a request failed, for a notice: the words of each refused problem, else the server's message,
 * else `generic`. A refusal's own status line ("Unprocessable Entity") never reaches the reader.
 */
export function failureReason(t: TFunction<"automations">, e: unknown, generic: string): string {
  const refused = withoutRepeats(problemsOf(e));
  return refused.length ? refused.map((p) => problemText(t, p)).join(" ") : apiErrorMessage(e, generic);
}

/** The list without a problem reported twice for the same place. */
export function withoutRepeats(list: AutomationProblem[]): AutomationProblem[] {
  const seen = new Set<string>();
  return list.filter((p) => {
    const key = `${p.code}:${p.path}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

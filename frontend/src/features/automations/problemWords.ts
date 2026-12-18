import type { TFunction } from "i18next";
import type { AutomationProblem } from "@/types";

/** The one sentence for a problem the server reported; a code the UI has no words for reads as a generic one. */
export function problemText(t: TFunction<"automations">, p: AutomationProblem): string {
  return t(`problems.${p.code}`, { max: p.params?.max as number | undefined, defaultValue: t("problems.unknown") });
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

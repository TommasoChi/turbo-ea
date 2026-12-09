import type { TFunction } from "i18next";
import { shortFiscalYear } from "@/lib/costItems";
import type { SurveyCostOp, SurveyLicenseOp } from "@/types";

const DASH = "—";

type Ctx<L> = { t: TFunction; labelOf: L };

/** One line of words for an op; `old` is what the op replaces, null/absent when it adds. */
function line(
  t: TFunction,
  op: { op: string; year: number },
  item: string,
  old: string | null,
  value: string,
): string {
  const year = shortFiscalYear(op.year);
  if (op.op === "confirm") return t("admin:surveyResults.yearly.confirmed", { year });
  if (op.op === "copy_to_forecast") return t("admin:surveyResults.yearly.copied", { year, item });
  if (op.op === "remove") return t("admin:surveyResults.yearly.removed", { year, item, old: old ?? DASH });
  return old === null
    ? t("admin:surveyResults.yearly.added", { year, item, new: value })
    : t("admin:surveyResults.yearly.set", { year, item, old, new: value });
}

export function describeCostOp(
  op: SurveyCostOp,
  { t, labelOf, fmt }: Ctx<(key: string) => string> & { fmt: (n: number) => string },
): string {
  if (op.op === "confirm") return line(t, op, "", null, "");
  const old = op.old ? fmt(op.old.amount) : null;
  return line(t, op, labelOf(op.key), old, op.op === "set" ? fmt(op.amount) : "");
}

const licenseValue = (licensed: number, actual: number | null) =>
  `${licensed.toLocaleString()} / ${actual === null ? DASH : actual.toLocaleString()}`;

export function describeLicenseOp(
  op: SurveyLicenseOp,
  { t, labelOf }: Ctx<(metric: string, key: string) => string>,
): string {
  if (op.op === "confirm") return line(t, op, "", null, "");
  const old = op.old ? licenseValue(op.old.licensed, op.old.actual) : null;
  const value = op.op === "set" ? licenseValue(op.licensed, op.actual) : "";
  return line(t, op, labelOf(op.metric, op.key), old, value);
}

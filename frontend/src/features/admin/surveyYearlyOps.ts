import type { TFunction } from "i18next";
import { shortFiscalYear } from "@/lib/costItems";
import type { SurveyCostOp, SurveyLicenseOp } from "@/types";

const DASH = "—";

type Ctx<L> = { t: TFunction; labelOf: L };

const confirmLine = (t: TFunction, year: number) =>
  t("admin:surveyResults.yearly.confirmed", { year: shortFiscalYear(year) });

/** One line of words for a set / remove / copy op; `old` is what it replaces, null when it adds. */
function line(
  t: TFunction,
  op: { op: "set" | "remove" | "copy_to_forecast"; year: number },
  item: string,
  old: string | null,
  value: string,
  renewal?: string,
): string {
  const year = shortFiscalYear(op.year);
  if (op.op === "copy_to_forecast") return t("admin:surveyResults.yearly.copied", { year, item });
  if (op.op === "remove") return t("admin:surveyResults.yearly.removed", { year, item, old: old ?? DASH });
  if (old === null) {
    return renewal === undefined
      ? t("admin:surveyResults.yearly.added", { year, item, new: value })
      : t("admin:surveyResults.yearly.addedRenewal", { year, item, new: value, renewal });
  }
  return renewal === undefined
    ? t("admin:surveyResults.yearly.set", { year, item, old, new: value })
    : t("admin:surveyResults.yearly.setRenewal", { year, item, old, new: value, renewal });
}

export function describeCostOp(
  op: SurveyCostOp,
  {
    t,
    labelOf,
    fmt,
    fmtDate,
  }: Ctx<(key: string) => string> & { fmt: (n: number) => string; fmtDate: (iso: string) => string },
): string {
  if (op.op === "confirm") return confirmLine(t, op.year);
  const old = op.old ? fmt(op.old.amount) : null;
  // The renewal date is part of the line when this set adds it to a new item or changes it.
  const renewal =
    op.op === "set" && (op.old ? op.old.renewal_date !== op.renewal_date : op.renewal_date)
      ? op.renewal_date
        ? fmtDate(op.renewal_date)
        : DASH
      : undefined;
  return line(t, op, labelOf(op.key), old, op.op === "set" ? fmt(op.amount) : "", renewal);
}

export function describeLicenseOp(
  op: SurveyLicenseOp,
  {
    t,
    labelOf,
    fmtNumber,
  }: Ctx<(metric: string, key: string) => string> & { fmtNumber: (n: number) => string },
): string {
  if (op.op === "confirm") return confirmLine(t, op.year);
  const value = (licensed: number, actual: number | null) =>
    `${fmtNumber(licensed)} / ${actual === null ? DASH : fmtNumber(actual)}`;
  const old = op.old ? value(op.old.licensed, op.old.actual) : null;
  return line(t, op, labelOf(op.metric, op.key), old, op.op === "set" ? value(op.licensed, op.actual) : "");
}

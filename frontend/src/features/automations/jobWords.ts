/** The sentences of a test run and of Run now, worded from the codes and counters a job's result holds. */
import type { TFunction } from "i18next";
import type { AutomationActionOutcome, AutomationDelivery, AutomationScanResult } from "@/types";
import { fieldWord } from "./problemWords";
import type { SummaryLabels } from "./summary";

type T = TFunction<["automations", "common"]>;
export type JobMode = "test" | "run";

/** The counters a finished scan carries, in the order they are worded. */
const COUNTERS = [
  "cards_updated",
  "cards_created",
  "relations_created",
  "cards_archived",
  "stakeholders_assigned",
  "stakeholders_removed",
  "todos_created",
  "risks_created",
  "risks_updated",
  "decisions_created",
  "notified",
  "surveys",
  "reminded",
  "webhooks",
];

/** "a", "a and b", "a, b and c": the sentence's own joiners, so a translator owns the punctuation. */
function join(t: T, parts: string[]): string {
  if (parts.length < 2) return parts[0] ?? "";
  const head = parts.slice(1, -1).reduce((acc, x) => t("sum.list", { a: acc, b: x }), parts[0]);
  return t("sum.and", { a: head, b: parts[parts.length - 1] });
}

/** "It would update 3 cards and raise 2 risks." (a test run), "It updated 3 cards." (Run now), or that nothing changed. */
export function countsSentence(t: T, result: AutomationScanResult, mode: JobMode): string {
  const tense = mode === "test" ? "would" : "did";
  const parts = COUNTERS.filter((k) => (result.counters[k] ?? 0) > 0).map((k) =>
    t(`counts.${tense}.${k}`, { count: result.counters[k] }),
  );
  if (!parts.length) return t(mode === "test" ? "testRun.nothing" : "runResult.nothing");
  return t(mode === "test" ? "testRun.would" : "runResult.did", { list: join(t, parts) });
}

const DELIVERY_COUNTS: Record<string, string> = { people: "activity.people", cards: "activity.cards", surveys: "delivery.surveys" };
/** The delivery codes a test run words in the conditional. */
const WOULD = ["survey_sent", "reminders_sent"];

/** What a scan sent at its end, or why it could not: a test run's line, a Run now's and an Activity row's. */
export function deliveryText(t: T, { kind, state, code, params }: AutomationDelivery, mode: JobMode): string {
  // A scan stopped by a host that is being left alone.
  if (kind === "webhook") return t("delivery.failedWebhook", { host: text(params, "host") });
  if (state === "failed") {
    const reason = t(`failure.${code}`, { defaultValue: t("failure.unknown") });
    return t(kind === "survey_reminder" ? "delivery.failedReminders" : "delivery.failedSurvey", { reason });
  }
  const counts = Object.fromEntries(
    Object.entries(DELIVERY_COUNTS).map(([name, key]) => [name, t(key, { count: Number(params[name] ?? 0) })]),
  );
  const variant = mode === "test" && WOULD.includes(code) ? "_would" : "";
  return t(`delivery.${code}${variant}`, { ...counts, defaultValue: t("outcome.unknown") });
}

const text = (params: Record<string, unknown>, key: string) => (typeof params[key] === "string" ? (params[key] as string) : "");

/** The names an action's sentence needs, from the identifiers in its parameters; one that cannot be named reads as a neutral phrase. */
function wordsFor(t: T, labels: SummaryLabels, formatDate: (iso: string) => string, p: Record<string, unknown>) {
  const date = text(p, "date");
  return {
    count: typeof p.count === "number" ? p.count : 0,
    field: fieldWord(labels.fieldNames, p.field, t("sum.unknownField")),
    phase: t(`common:lifecycle.${text(p, "phase")}`, { defaultValue: t("value.phase") }),
    date: date ? formatDate(date) : "",
    subtype: labels.subtypeNames[text(p, "subtype")] ?? t("value.unnamedOption"),
    role: labels.roleNames[text(p, "role")] ?? t("names.role"),
    relation: labels.relationNames[text(p, "relation_type")] ?? t("names.relation"),
    host: text(p, "host"),
  };
}

/** Why an action could not be done; a code the UI has no words for reads as a refusal. */
export function failureText(t: T, labels: SummaryLabels, action: AutomationActionOutcome): string {
  const max = action.params.max as number | undefined;
  const field = fieldWord(labels.fieldNames, action.params.field, t("sum.unknownField"));
  const { host, status, name } = action.params;
  const reason = t(`failure.${action.code}`, { max, field, host, status, name, defaultValue: t("failure.unknown") });
  return t("testRun.couldNot", { reason });
}

/** An action as one plain line, for a cell that cannot hold a link: a card is named, never linked. */
export function actionPlainText(
  t: T,
  labels: SummaryLabels,
  formatDate: (iso: string) => string,
  action: AutomationActionOutcome,
): string {
  if (action.status === "failed") return failureText(t, labels, action);
  const { key, values, card } = actionSentence(t, labels, formatDate, action);
  return t(key, { ...values, defaultValue: t("action.unknown") }).replace("<card/>", card?.name ?? "");
}

/** Sentences that name a card: written with a `<card/>` slot, and in a plain variant when the reader cannot see it. */
export const CARD_CODES = ["parent_set", "parent_unchanged", "relation_linked", "related_card_created", "related_card_exists"];
/** Sentences that name a risk or decision by its reference, when the result carries one. */
export const REFERENCE_CODES = ["risk_exists", "risk_raised", "risk_updated", "decision_exists", "decision_filed"];

/** The sentence a successful action reads as: its key (the sentence may hold a `<card/>` slot) and the words it needs. */
export function actionSentence(
  t: T,
  labels: SummaryLabels,
  formatDate: (iso: string) => string,
  action: AutomationActionOutcome,
) {
  const base = `action.${action.code}`;
  const values = wordsFor(t, labels, formatDate, action.params);
  const card = action.refs[0] ?? null;
  let key = base;
  if (CARD_CODES.includes(action.code) && !card) key = `${base}_hidden`;
  if (REFERENCE_CODES.includes(action.code) && text(action.params, "reference")) key = `${base}_ref`;
  return { key, values: { ...values, reference: text(action.params, "reference") }, card };
}

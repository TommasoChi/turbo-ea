/** The words of the run log: what started a run, how it ended and what it did, from the codes a run row holds. */
import type { TFunction } from "i18next";
import { STATUS_COLORS } from "@/theme/tokens";
import type { AutomationActionOutcome, AutomationRun } from "@/types";
import { SURVEY_SUBJECT } from "./actionModel";
import { actionPlainText, deliveryText } from "./jobWords";
import type { SummaryLabels } from "./summary";

type T = TFunction<["automations", "common"]>;

/** Trigger kinds a run holds that the rule editor has no word for: a person's own request and the nightly pass. */
const OWN_WORDS = ["reconcile", "run_now", "test_run", "summary", "survey", "survey_reminder"];

/** A rule's trigger kind in words; a kind nobody knows reads as a neutral phrase. */
export const triggerName = (t: TFunction<"automations">, kind: string): string =>
  t(`trigger.${kind.replace(".", "_")}`, { defaultValue: t("trigger.generic") });

/** What started a run. */
export const triggerWord = (t: T, kind: string): string =>
  OWN_WORDS.includes(kind) ? t(`startedBy.${kind}`) : triggerName(t, kind);

/** The states a run can be filtered by. */
export const RUN_STATES = ["running", "done", "failed"] as const;

/** How a run ended; a state nobody knows reads as an unknown result. */
export const outcomeWord = (t: TFunction<"automations">, state: string): string => t(`outcome.${state}`, { defaultValue: t("outcome.unknown") });

export const OUTCOME_COLORS: Record<string, string> = {
  running: STATUS_COLORS.info,
  done: STATUS_COLORS.success,
  failed: STATUS_COLORS.error,
};

/** A run that failed without an action saying so (its error code is all there is), worded like one that has. */
export function unrecordedFailure(run: AutomationRun): AutomationActionOutcome | null {
  const recorded = (run.summary?.actions ?? []).some((a) => a.status === "failed");
  // A delivery row says why it failed in its own sentence.
  return run.error && !recorded && !run.summary?.code ? { kind: "", status: "failed", code: run.error, refs: [], params: {} } : null;
}

/** What a run did, action by action, with a failure only its error code records as the last. */
export const runActions = (run: AutomationRun): AutomationActionOutcome[] =>
  [...(run.summary?.actions ?? []), unrecordedFailure(run)].filter((a): a is AutomationActionOutcome => !!a);

/** "a", "a; b", "a; b; c": the sentence's own joiner, so a translator owns the punctuation. */
const join = (t: T, lines: string[]) => lines.reduce((a, b) => t("sum.actions", { a, b }));

/** What a delivery row says (a survey, reminders or a grouped notification): counts and no actions. */
export function sentSummary(t: T, run: AutomationRun): string {
  const { code, people = 0, cards = 0 } = run.summary ?? {};
  if (!code) return "";
  if (code !== "summary_sent") {
    return deliveryText(t, { kind: run.trigger_kind, state: run.state, code, params: { ...run.summary } }, "run");
  }
  return t("activity.summarySent", { people: t("activity.people", { count: people }), cards: t("activity.cards", { count: cards }) });
}

/** What a run did, in one line for the grid. */
export function runSummary(
  t: T,
  labels: SummaryLabels,
  formatDate: (iso: string) => string,
  run: AutomationRun,
): string {
  const actions = runActions(run);
  return actions.length ? join(t, actions.map((a) => actionPlainText(t, labels, formatDate, a))) : sentSummary(t, run);
}

/** The survey a row is about, or the one it sent; a row about a survey never links to a card. */
export const surveyRef = (run: AutomationRun) => {
  const about = run.subject_type === SURVEY_SUBJECT;
  return { about, id: about ? run.subject_id : (run.summary?.survey_id ?? null) };
};
export const resultsPath = (surveyId: string) => `/admin/surveys/${surveyId}/results`;

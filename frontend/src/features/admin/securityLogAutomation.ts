/**
 * The Security & admin log's sentences for a change to an Automations rule.
 *
 * The entry says which PART of a rule changed (its trigger, a condition's
 * field, an action, the order of the actions, an option), never what a
 * parameter holds. The words of a code (trigger kind, action kind, built-in
 * field path, option) are the rule editor's own, from the `automations`
 * namespace; a label an admin gave a field is shown as it is. A code with no
 * word reads as a neutral phrase, and an argument that is missing or not a
 * string never throws and never prints `undefined`.
 */
import { humanise, type ChangeItem } from "./securityLogDetails";

type T = (key: string, opts?: Record<string, unknown>) => string;

export function isAutomationItem(item: ChangeItem): boolean {
  return item.kind.startsWith("automation.");
}

const text = (value: unknown): string | undefined =>
  typeof value === "string" && value !== "" ? value : undefined;

/** The key part of a code: `card.created` -> `card_created`. */
const slug = (code: string) => code.replace(/[^A-Za-z0-9]/g, "_");

function trigger(t: T, kind: unknown): string {
  const code = text(kind);
  const generic = t("automations:trigger.generic");
  return code ? t(`automations:trigger.${slug(code)}`, { defaultValue: generic }) : generic;
}

function action(t: T, kind: unknown): string {
  const code = text(kind);
  const generic = t("automations:act.generic");
  return code ? t(`automations:act.${slug(code)}`, { defaultValue: generic }) : generic;
}

/** A built-in field in the editor's words; `change.<path>` is the change of that field. */
function builtinField(t: T, code: string): string {
  const change = code.startsWith("change.");
  const path = change ? code.slice("change.".length) : code;
  const lifecycle = /^lifecycle\.(plan|phaseIn|active|phaseOut|endOfLife)$/.exec(path);
  const word = lifecycle
    ? t("automations:field.lifecycle_date", { phase: t(`common:lifecycle.${lifecycle[1]}`) })
    : t(`automations:field.${slug(path)}`, { defaultValue: t("automations:sum.unknownField") });
  return change ? t("automations:sum.change", { field: word }) : word;
}

/** The field a condition is about: the admin's label as given, or the built-in field's words. */
function field(t: T, item: ChangeItem): string {
  const label = text(item.field);
  if (label) return t("securityLog.automation.label", { label });
  const code = text(item.field_code);
  return code ? builtinField(t, code) : t("automations:sum.unknownField");
}

function option(t: T, code: string): string {
  if (code === "once_per_subject") return t("automations:editor.oncePerCard");
  if (code === "reconcile") return t("automations:editor.nightly");
  return humanise(code);
}

const flag = (t: T, value: unknown) =>
  typeof value === "boolean" ? t(value ? "common:labels.yes" : "common:labels.no") : t("auditLog.batch.emptyValue");

const frame = (t: T, key: string, vars: Record<string, unknown> = {}) =>
  t(`securityLog.changes.automation_${key}`, vars);

/** The trigger sentence: its wording depends on which of the two kinds the item carries. */
function triggerSentence(item: ChangeItem, t: T): string {
  const from = text(item.old_kind);
  const to = text(item.new_kind);
  if (from && from === to) return frame(t, "trigger_changed_same", { trigger: trigger(t, to) });
  if (from && to) return frame(t, "trigger_changed", { old: trigger(t, from), new: trigger(t, to) });
  if (from) return frame(t, "trigger_changed_from", { old: trigger(t, from) });
  if (to) return frame(t, "trigger_changed_to", { new: trigger(t, to) });
  return frame(t, "trigger_changed_unnamed");
}

/** The sentence of one Automations change item (see the module doc). */
export function automationSentence(item: ChangeItem, t: T): string {
  const key = item.kind.slice("automation.".length);
  switch (item.kind) {
    case "automation.trigger_changed":
      return triggerSentence(item, t);
    case "automation.condition_added":
    case "automation.condition_removed":
    case "automation.condition_changed":
      return frame(t, key, { field: field(t, item) });
    case "automation.action_added":
    case "automation.action_removed":
    case "automation.action_changed":
      return text(item.action) ? frame(t, key, { action: action(t, item.action) }) : frame(t, `${key}_unnamed`);
    case "automation.actions_reordered":
      return frame(t, key);
    case "automation.option_changed": {
      const code = text(item.option);
      return code
        ? frame(t, key, { option: option(t, code), old: flag(t, item.old), new: flag(t, item.new) })
        : frame(t, `${key}_unnamed`);
    }
    default:
      return humanise(item.kind);
  }
}

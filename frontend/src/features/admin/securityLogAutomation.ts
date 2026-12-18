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

function option(t: T, code: unknown): string {
  const known = text(code);
  if (known === "once_per_subject") return t("automations:editor.oncePerCard");
  if (known === "reconcile") return t("automations:editor.nightly");
  return known ? humanise(known) : t("auditLog.batch.emptyValue");
}

const flag = (t: T, value: unknown) =>
  typeof value === "boolean" ? t(value ? "common:labels.yes" : "common:labels.no") : t("auditLog.batch.emptyValue");

/** The sentence of one Automations change item (see the module doc). */
export function automationSentence(item: ChangeItem, t: T): string {
  const frame = (key: string, vars: Record<string, unknown> = {}) =>
    t(`securityLog.changes.automation_${key}`, vars);
  switch (item.kind) {
    case "automation.trigger_changed": {
      const from = text(item.old_kind);
      const to = text(item.new_kind);
      if (from && from === to) return frame("trigger_changed_same", { trigger: trigger(t, to) });
      if (from && to) return frame("trigger_changed", { old: trigger(t, from), new: trigger(t, to) });
      if (from) return frame("trigger_changed_from", { old: trigger(t, from) });
      if (to) return frame("trigger_changed_to", { new: trigger(t, to) });
      return frame("trigger_changed_unnamed");
    }
    case "automation.condition_added":
      return frame("condition_added", { field: field(t, item) });
    case "automation.condition_removed":
      return frame("condition_removed", { field: field(t, item) });
    case "automation.condition_changed":
      return frame("condition_changed", { field: field(t, item) });
    case "automation.action_added":
      return text(item.action)
        ? frame("action_added", { action: action(t, item.action) })
        : frame("action_added_unnamed");
    case "automation.action_removed":
      return text(item.action)
        ? frame("action_removed", { action: action(t, item.action) })
        : frame("action_removed_unnamed");
    case "automation.action_changed":
      return text(item.action)
        ? frame("action_changed", { action: action(t, item.action) })
        : frame("action_changed_unnamed");
    case "automation.actions_reordered":
      return frame("actions_reordered");
    case "automation.option_changed":
      return frame("option_changed", {
        option: option(t, item.option),
        old: flag(t, item.old),
        new: flag(t, item.new),
      });
    default:
      return humanise(item.kind);
  }
}

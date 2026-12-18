/**
 * The Security & admin log's sentences for a change to an Automations rule.
 *
 * Every argument of these items is either a system code or a label / the
 * author's own text. A code is worded by the argument it arrived in
 * (`operator` → operator words, `phase` → state words, `*_kind` → its own small
 * set), under `securityLog.automation.<group>.*`, so a plain word such as "on"
 * can never reword an argument of another feature. A label is shown as given.
 * An action is built from the arguments it carries, so any subset reads well.
 */
import { humanise, type ChangeItem } from "./securityLogDetails";

type T = (key: string, opts?: Record<string, unknown>) => string;

export function isAutomationItem(item: ChangeItem): boolean {
  return item.kind.startsWith("automation.");
}

/** The words an argument's code is read in, by the (unprefixed) argument name. */
const CODE_GROUPS: Record<string, string> = {
  action: "action",
  operator: "operator",
  group: "group",
  option: "option",
  phase: "state",
  value_code: "state",
  mode: "mode",
  category: "category",
  probability: "level",
  impact: "level",
  date_kind: "dateKind",
  due_kind: "dateKind",
  assignee_kind: "personKind",
  owner_kind: "personKind",
  target_kind: "cardKind",
};

/** Arguments that have a label of their own; the rest are labelled by their suffix or `_kind` stem. */
const OWN_LABELS = new Set([
  "field",
  "value",
  "phase",
  "subtype",
  "template",
  "mode",
  "tags",
  "card_type",
  "relation_type",
  "name_template",
  "description_template",
  "role",
  "confirm",
  "cascade_children",
  "title_template",
  "context_template",
  "source_ref_template",
  "category",
  "probability",
  "impact",
]);

/** `assignee_role` is the role someone holds, `date_value` the fixed date. */
const SUFFIX_LABELS: Record<string, string> = {
  days: "days",
  user: "user",
  card: "card",
  relation: "relation",
  role: "role_held",
  value: "fixed",
};

const unprefixed = (name: string) => name.replace(/^(old|new)_/, "");

function word(t: T, group: string, code: unknown): string {
  const text = String(code);
  return t(`securityLog.automation.${group}.${text.replace(/[^A-Za-z0-9]/g, "_")}`, {
    defaultValue: humanise(text),
  });
}

function argLabel(t: T, name: string): string {
  const base = unprefixed(name);
  let key = base === "field_code" ? "field" : base;
  if (!OWN_LABELS.has(key)) {
    const stem = /^(.+)_(kind|days|user|card|relation|role|value)$/.exec(base);
    if (stem) key = stem[2] === "kind" ? stem[1] : SUFFIX_LABELS[stem[2]];
  }
  return t(`securityLog.automation.arg.${key}`, { defaultValue: humanise(key) });
}

type FieldLabel = (field: string) => string;

function show(t: T, fieldLabel: FieldLabel, name: string, value: unknown): string {
  if (Array.isArray(value)) return value.map((v) => show(t, fieldLabel, name, v)).join(", ");
  if (typeof value === "boolean") return t(value ? "common:labels.yes" : "common:labels.no");
  const base = unprefixed(name);
  if (base === "field_code") return fieldLabel(String(value).replace(/^change\./, ""));
  const group = CODE_GROUPS[base];
  return group ? word(t, group, value) : String(value);
}

const present = (value: unknown) => value !== undefined && value !== null;

/** A condition's field: the label an admin gave it, or the built-in field's own words. */
function fieldText(item: ChangeItem, fieldLabel: FieldLabel): string {
  if (present(item.field)) return String(item.field);
  return present(item.field_code)
    ? fieldLabel(String(item.field_code).replace(/^change\./, ""))
    : "";
}

/** "<field> <operator> <value>", leaving out what the operator does not take. */
function conditionText(
  t: T,
  item: ChangeItem,
  fieldLabel: FieldLabel,
  prefix: string,
  field?: string,
): string {
  const codes = item[`${prefix}value_code`];
  const labels = item[`${prefix}value`];
  const value = present(codes)
    ? show(t, fieldLabel, "value_code", codes)
    : present(labels)
      ? show(t, fieldLabel, "value", labels)
      : "";
  const operator = item[`${prefix}operator`];
  return [field, present(operator) ? word(t, "operator", operator) : "", value]
    .filter((part) => part)
    .join(" ");
}

function trigger(t: T, item: ChangeItem, side: "old" | "new"): string {
  const kind = item[`${side}_kind`];
  const shown = present(kind) ? word(t, "trigger", kind) : t("auditLog.batch.emptyValue");
  const detail = item[`${side}_detail`];
  return present(detail) ? t("securityLog.automation.trigger_with_detail", { trigger: shown, detail }) : shown;
}

/** One part per argument the action carries, in the order the backend wrote them. */
function actionParts(t: T, item: ChangeItem, fieldLabel: FieldLabel): string[] {
  return Object.entries(item)
    .filter(([name, value]) => name !== "kind" && name !== "action" && present(value))
    .map(([name, value]) =>
      t("securityLog.automation.part", {
        label: argLabel(t, name),
        value: show(t, fieldLabel, name, value),
      }),
    );
}

/** One part per argument that changed: `<label>: <before> → <after>`. */
function actionEdits(t: T, item: ChangeItem, fieldLabel: FieldLabel): string[] {
  const names = new Set<string>();
  for (const key of Object.keys(item)) {
    if (/^(old|new)_/.test(key)) names.add(unprefixed(key));
  }
  const side = (name: string, which: "old" | "new") =>
    present(item[`${which}_${name}`])
      ? show(t, fieldLabel, name, item[`${which}_${name}`])
      : t("auditLog.batch.emptyValue");
  return [...names].map((name) =>
    t("securityLog.automation.change", {
      label: argLabel(t, name),
      old: side(name, "old"),
      new: side(name, "new"),
    }),
  );
}

/** The sentence of one Automations change item (see the module doc). */
export function automationSentence(item: ChangeItem, t: T, fieldLabel: FieldLabel): string {
  const frame = (key: string, vars: Record<string, unknown>) =>
    t(`securityLog.changes.automation_${key}`, vars);
  const action = present(item.action) ? word(t, "action", item.action) : "";
  const group = (code: unknown) => word(t, "group", present(code) ? code : "all");
  switch (item.kind) {
    case "automation.trigger_changed":
      return frame("trigger_changed", { old: trigger(t, item, "old"), new: trigger(t, item, "new") });
    case "automation.condition_added":
    case "automation.condition_removed":
      return frame(item.kind.slice("automation.".length), {
        condition: conditionText(t, item, fieldLabel, "", fieldText(item, fieldLabel)),
        group: group(item.group),
      });
    case "automation.condition_changed": {
      const field = fieldText(item, fieldLabel);
      return frame(present(item.old_group) ? "condition_changed_group" : "condition_changed", {
        field,
        old: conditionText(t, item, fieldLabel, "old_"),
        new: conditionText(t, item, fieldLabel, "new_"),
        old_group: group(item.old_group),
        new_group: group(item.new_group),
      });
    }
    case "automation.action_added":
    case "automation.action_removed": {
      const details = actionParts(t, item, fieldLabel).join("; ");
      const key = item.kind.slice("automation.".length);
      return frame(details ? `${key}_details` : key, { action, details });
    }
    case "automation.action_changed": {
      const details = actionEdits(t, item, fieldLabel).join("; ");
      return frame(details ? "action_changed_details" : "action_changed", { action, details });
    }
    case "automation.actions_reordered": {
      const order = Array.isArray(item.order) ? item.order : [];
      return frame("actions_reordered", { order: order.map((a) => word(t, "action", a)).join(", ") });
    }
    case "automation.option_changed":
      return frame("option_changed", {
        option: word(t, "option", item.option),
        old: show(t, fieldLabel, "old", item.old),
        new: show(t, fieldLabel, "new", item.new),
      });
    default:
      return humanise(item.kind);
  }
}

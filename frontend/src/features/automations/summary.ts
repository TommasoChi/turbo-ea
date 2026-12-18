/**
 * The sentence shown above the editor, built from the draft the engine runs:
 * "When …, if …, then …". It names things by their metamodel labels, never by a
 * path or an id, and every piece of punctuation and word order is a translatable
 * template: a translator can move any part.
 */
import type {
  AutomationAction,
  AutomationConditionGroup,
  AutomationConditionRow,
  AutomationRuleDraft,
  AutomationVocabulary,
} from "@/types";
import { isGroup, valueKind } from "./ruleModel";

type Values = Record<string, string | number>;
/** A bound `t` of the `automations` namespace. */
type SummaryT = (key: string, values?: Values) => string;
type Names = Record<string, string>;

export interface SummaryLabels {
  t: SummaryT;
  vocabulary: AutomationVocabulary | null | undefined;
  typeNames: Names;
  /** By field path, as the vocabulary lists it. */
  fieldNames: Names;
  /** By field path, then option key. */
  optionNames: Record<string, Names>;
  roleNames: Names;
  relationNames: Names;
  tagNames: Names;
  userNames: Names;
  cardNames: Names;
  subtypeNames: Names;
}

const missing = (l: SummaryLabels) => l.t("sum.missing");
const quote = (l: SummaryLabels, v: unknown) => l.t("sum.quote", { v: String(v) });
/** A key built from data: one the table does not hold reads as the missing text. */
const tOr = (l: SummaryLabels, key: string, values: Values = {}) =>
  l.t(key, { ...values, defaultValue: missing(l) });
/** A label the maps know, else the missing text: never the key or id behind it. */
const nameOf = (l: SummaryLabels, names: Names, key: unknown) => names[String(key)] ?? missing(l);
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [v]);

/** Folds items with a two-slot template (`{{a}}`, `{{b}}`), so a translation owns the separator. */
function fold(l: SummaryLabels, key: string, items: string[]): string {
  return items.length ? items.reduce((a, b) => l.t(key, { a, b })) : "";
}
const quotedNames = (l: SummaryLabels, v: unknown, names: Names) =>
  fold(l, "sum.list", list(v).map((k) => quote(l, nameOf(l, names, k))));

function fieldName(path: string, l: SummaryLabels): string {
  const change = path.startsWith("change.");
  const name = l.fieldNames[change ? path.slice("change.".length) : path];
  if (!name) return l.t("sum.unknownField");
  return change ? l.t("sum.change", { field: name }) : name;
}

function optionNames(row: AutomationConditionRow, l: SummaryLabels): Names {
  const path = row.field.replace(/^change\./, "");
  const fromVocabulary = Object.fromEntries(
    (l.vocabulary?.fields.find((f) => f.path === path)?.options ?? []).map((o) => [o.key, o.label]),
  );
  return { ...fromVocabulary, ...l.optionNames[path] };
}

type ValueRenderer = (row: AutomationConditionRow, l: SummaryLabels) => string;
const VALUE_RENDERERS: Record<string, ValueRenderer> = {
  between: (row, l) => {
    const [from, to] = row.value as unknown[];
    return l.t("sum.range", { from: String(from), to: String(to) });
  },
  int: (row, l) => l.t("sum.days", { count: Number(row.value) }),
  options: (row, l) => quotedNames(l, row.value, optionNames(row, l)),
  phases: (row, l) =>
    fold(l, "sum.list", list(row.value).map((k) => quote(l, tOr(l, `common:lifecycle.${String(k)}`)))),
  tags: (row, l) => quotedNames(l, row.value, l.tagNames),
  user: (row, l) => quotedNames(l, row.value, l.userNames),
  cards: (row, l) => quotedNames(l, row.value, l.cardNames),
};
const KIND_ALIASES: Record<string, string> = { option: "options", phase: "phases", card: "cards" };

function valueText(row: AutomationConditionRow, l: SummaryLabels): string {
  const kind = l.vocabulary ? valueKind(l.vocabulary, row.field, row.op) : "text";
  if (kind === "none") return "";
  const v = row.value;
  if (v === null || v === undefined || v === "") return missing(l);
  const render = VALUE_RENDERERS[KIND_ALIASES[kind] ?? kind];
  return render ? render(row, l) : quote(l, v);
}

function rowText(row: AutomationConditionRow, l: SummaryLabels): string {
  const value = valueText(row, l);
  const field = fieldName(row.field, l);
  const op = row.op ? tOr(l, `operator.${row.op}`) : missing(l);
  return value ? l.t("sum.row", { field, op, value }) : l.t("sum.rowNoValue", { field, op });
}

function groupText(group: AutomationConditionGroup, l: SummaryLabels): string {
  const parts = group.members.map((m) => (isGroup(m) ? l.t("sum.group", { inner: groupText(m, l) }) : rowText(m, l)));
  return fold(l, group.mode === "any" ? "sum.or" : "sum.and", parts);
}

type Ref = { kind?: string; user_id?: string; role?: string; card_id?: string; relation_type?: string };

function personText(ref: unknown, l: SummaryLabels): string {
  const r = ref as Ref | null | undefined;
  if (!r) return l.t("sum.nobody");
  if (r.kind === "user") return quote(l, nameOf(l, l.userNames, r.user_id));
  if (r.kind === "actor") return l.t("ref.actor");
  const role = nameOf(l, l.roleNames, r.role);
  return l.t(r.kind === "parent_role_holder" ? "sum.parentRole" : "sum.role", { role });
}

function cardText(ref: unknown, l: SummaryLabels): string {
  const r = ref as Ref | null | undefined;
  if (!r?.kind) return missing(l);
  if (r.kind === "card") return quote(l, nameOf(l, l.cardNames, r.card_id));
  if (r.kind === "related") {
    return l.t("sum.relatedVia", { relation: quote(l, nameOf(l, l.relationNames, r.relation_type)) });
  }
  return tOr(l, `ref.${r.kind}`);
}

function dateText(spec: unknown, l: SummaryLabels): string {
  const s = spec as { kind?: string; days?: number; date?: string } | null | undefined;
  if (!s) return missing(l);
  if (s.kind === "today") return l.t("sum.date.today");
  if (s.kind === "today_plus") return l.t("sum.date.today_plus", { count: Number(s.days ?? 0) });
  return s.date ?? missing(l);
}

type ActionRenderer = (a: AutomationAction, l: SummaryLabels) => string;
const text = (l: SummaryLabels, v: unknown) => (v ? quote(l, v) : missing(l));

const ACTION_RENDERERS: Record<string, ActionRenderer> = {
  set_field: (a, l) =>
    l.t("sum.act.set_field", {
      field: fieldName(String(a.field), l),
      value: a.value === "" || a.value == null ? missing(l) : quote(l, a.value),
    }),
  clear_field: (a, l) => l.t("sum.act.clear_field", { field: fieldName(String(a.field), l) }),
  set_lifecycle_date: (a, l) =>
    l.t("sum.act.set_lifecycle_date", {
      phase: tOr(l, `common:lifecycle.${String(a.phase)}`),
      date: dateText(a.date, l),
    }),
  set_subtype: (a, l) => l.t("sum.act.set_subtype", { subtype: nameOf(l, l.subtypeNames, a.subtype) }),
  set_parent: (a, l) => l.t("sum.act.set_parent", { card: cardText(a.target, l) }),
  set_name: (a, l) => l.t("sum.act.set_name", { template: text(l, a.template) }),
  set_tags: (a, l) => {
    const ids = list(a.tag_ids ?? []);
    return tOr(l, `sum.act.set_tags_${String(a.mode ?? "add")}`, {
      tags: ids.length ? quotedNames(l, ids, l.tagNames) : missing(l),
    });
  },
  create_related_card: (a, l) =>
    l.t("sum.act.create_related_card", {
      type: nameOf(l, l.typeNames, a.card_type),
      name: text(l, a.name_template),
    }),
  link_relation: (a, l) =>
    l.t("sum.act.link_relation", {
      relation: quote(l, nameOf(l, l.relationNames, a.relation_type)),
      card: cardText(a.target, l),
    }),
  assign_stakeholder: (a, l) =>
    l.t("sum.act.assign_stakeholder", { role: nameOf(l, l.roleNames, a.role), who: personText(a.assignee, l) }),
  remove_stakeholder: (a, l) =>
    l.t("sum.act.remove_stakeholder", { role: nameOf(l, l.roleNames, a.role), who: personText(a.assignee, l) }),
  create_todo: (a, l) =>
    l.t("sum.act.create_todo", { who: personText(a.assignee, l), text: text(l, a.description_template) }),
  create_risk: (a, l) => l.t("sum.act.create_risk", { title: text(l, a.title_template) }),
  create_decision: (a, l) => l.t("sum.act.create_decision", { title: text(l, a.title_template) }),
  set_description: (_a, l) => l.t("sum.act.set_description"),
  archive_card: (_a, l) => l.t("sum.act.archive_card"),
  update_risk: (_a, l) => l.t("sum.act.update_risk"),
  stop: (_a, l) => l.t("sum.act.stop"),
};

const actionText = (a: AutomationAction, l: SummaryLabels) =>
  (ACTION_RENDERERS[a.kind] ?? ((_a, lab) => lab.t("sum.act.generic")))(a, l);

const PLAIN_TRIGGERS = ["card_created", "card_updated", "card_archived", "card_restored", "todo_completed"];

function whenText(d: AutomationRuleDraft, l: SummaryLabels): string {
  const type = nameOf(l, l.typeNames, d.subject_type);
  const { kind, cron, relation_type: rel } = d.trigger;
  const key = kind.replace(".", "_");
  if (kind === "schedule") return l.t("sum.when.schedule", { type, cron: cron || missing(l) });
  if (kind === "relation.created" || kind === "relation.deleted") {
    const relation = rel ? nameOf(l, l.relationNames, rel) : l.t("sum.anyRelation");
    return l.t(`sum.when.${key}`, { type, relation });
  }
  return PLAIN_TRIGGERS.includes(key) ? l.t(`sum.when.${key}`, { type }) : l.t("sum.when.generic", { type });
}

/** "When a card of type X is updated, if …, then …." */
export function summarize(draft: AutomationRuleDraft, labels: SummaryLabels): string {
  const l = labels;
  const cond = draft.conditions.members.length ? groupText(draft.conditions, l) : "";
  const condition = cond ? l.t("sum.if", { conditions: cond }) : l.t("sum.always");
  const actions = draft.actions.map((a) => actionText(a, l));
  const then = actions.length ? l.t("sum.then", { actions: fold(l, "sum.actions", actions) }) : l.t("sum.noActions");
  return l.t("sum.sentence", { when: whenText(draft, l), condition, then });
}

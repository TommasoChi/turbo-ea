/**
 * The sentence shown above the editor, built from the draft the engine runs:
 * "When …, if …, then …". It names things by their metamodel labels, never by a
 * path or an id, and every piece of punctuation and word order is a translatable
 * template: a translator can move any part.
 */
import type {
  AutomationAction,
  AutomationCardRef,
  AutomationConditionGroup,
  AutomationConditionRow,
  AutomationRuleDraft,
  AutomationVocabulary,
} from "@/types";
import { parseIsoDate, toIsoDate } from "@/lib/dates";
import { SURVEY_SUBJECT } from "./actionModel";
import { bareField, isGroup, isHiddenCard, valueKind } from "./ruleModel";
import { fromCron, type ScheduleForm } from "./schedule";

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

/** The labels plus the locale the dates, times and weekdays are written in. */
type Ctx = SummaryLabels & { locale: string };

const missing = (l: Ctx) => l.t("sum.missing");
const hiddenCard = (l: Ctx) => l.t("names.hiddenCard");
const quote = (l: Ctx, v: unknown) => l.t("sum.quote", { v: String(v) });
/** A key built from data: one the table does not hold reads as the missing text. */
const tOr = (l: Ctx, key: string, values: Values = {}) =>
  l.t(key, { ...values, defaultValue: missing(l) });
/** A label the maps know, else the missing text: never the key or id behind it. */
const nameOf = (l: Ctx, names: Names, key: unknown) => names[String(key)] ?? missing(l);
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [v]);

/** Folds items with a two-slot template (`{{a}}`, `{{b}}`), so a translation owns the separator. */
function fold(l: Ctx, key: string, items: string[]): string {
  let text = items[0] ?? "";
  for (let i = 1; i < items.length; i++) {
    text = l.t(key, { a: text, b: items[i] });
  }
  return text;
}
const quotedNames = (l: Ctx, v: unknown, names: Names) =>
  fold(l, "sum.list", list(v).map((k) => quote(l, nameOf(l, names, k))));

function fieldName(path: string, l: Ctx): string {
  const bare = bareField(path);
  const name = l.fieldNames[bare];
  if (!name) return l.t("sum.unknownField");
  return bare === path ? name : l.t("sum.change", { field: name });
}

/** The vocabulary's entry for the field a row or an action reads. */
const vocabField = (l: Ctx, path: string) => l.vocabulary?.fields.find((f) => f.path === bareField(path));

const optionNames = (row: AutomationConditionRow, l: Ctx): Names => l.optionNames[bareField(row.field)] ?? {};

type ValueRenderer = (row: AutomationConditionRow, l: Ctx) => string;
const VALUE_RENDERERS: Record<string, ValueRenderer> = {
  between: (row, l) => {
    const [from, to] = row.value as unknown[];
    return l.t("sum.range", { from: String(from), to: String(to) });
  },
  int: (row, l) => {
    const n = row.value;
    if (typeof n !== "number" || !Number.isInteger(n) || n < 0) return missing(l);
    return l.vocabulary?.count_value_ops.includes(row.op) ? String(n) : l.t("sum.days", { count: n });
  },
  options: (row, l) => quotedNames(l, row.value, optionNames(row, l)),
  phases: (row, l) =>
    fold(l, "sum.list", list(row.value).map((k) => quote(l, tOr(l, `common:lifecycle.${String(k)}`)))),
  tags: (row, l) => quotedNames(l, row.value, l.tagNames),
  user: (row, l) => quotedNames(l, row.value, l.userNames),
  cards: (row, l) =>
    fold(l, "sum.list", list(row.value).map((k) => quote(l, isHiddenCard(k) ? hiddenCard(l) : nameOf(l, l.cardNames, k)))),
  date: (row, l) => quote(l, dateOnly(row.value, l)),
};
const KIND_ALIASES: Record<string, string> = { option: "options", phase: "phases", card: "cards" };

function kindOf(row: AutomationConditionRow, l: Ctx) {
  return l.vocabulary ? valueKind(l.vocabulary, row.field, row.op) : "text";
}

function valueText(row: AutomationConditionRow, l: Ctx): string {
  // Without the vocabulary the kind of value is unknown, and a raw value may be an id.
  if (!l.vocabulary) return missing(l);
  const kind = kindOf(row, l);
  if (kind === "none") return "";
  const v = row.value;
  if (v === null || v === undefined || v === "") return missing(l);
  const render = VALUE_RENDERERS[KIND_ALIASES[kind] ?? kind];
  if (render) return render(row, l);
  // A select the vocabulary lists no options for has nothing to name its value by: the raw key stays out.
  return vocabField(l, row.field)?.type === "select" && kind === "text" ? missing(l) : quote(l, v);
}

/** Whole-sentence patterns for a relation row: its verb label cannot be a subject on its own. */
function relationRowText(row: AutomationConditionRow, l: Ctx): string | null {
  const field = vocabField(l, row.field);
  if (field?.source !== "relation" || !l.vocabulary?.operators.relation?.includes(row.op)) return null;
  const named = Boolean(l.fieldNames[bareField(row.field)]);
  // A relation the metamodel no longer holds has its own sentences, so none reads «a field».
  const key = named ? `sum.relationRow.${row.op}` : `sum.relationUnnamed.${row.op}`;
  const values: Values = named ? { field: quote(l, fieldName(row.field, l)) } : {};
  const n = row.value;
  if (kindOf(row, l) !== "int") return tOr(l, key, values);
  if (typeof n !== "number" || !Number.isInteger(n) || n < 0) return null;
  return tOr(l, key, { ...values, count: n });
}

function rowText(row: AutomationConditionRow, l: Ctx): string {
  // Without the vocabulary neither the field nor the operator can be read back: say so, never guess.
  if (!l.vocabulary) return missing(l);
  const field = fieldName(row.field, l);
  if (!row.op) return l.t("sum.rowNoValue", { field, op: missing(l) });
  const relation = relationRowText(row, l);
  if (relation) return relation;
  const value = valueText(row, l);
  // A day or count operator's phrase takes its value inside ("was more than {{value}} ago").
  if (kindOf(row, l) === "int") {
    return l.t("sum.rowNoValue", { field, op: tOr(l, `operator.${row.op}`, { value }) });
  }
  const op = tOr(l, `operator.${row.op}`);
  return value ? l.t("sum.row", { field, op, value }) : l.t("sum.rowNoValue", { field, op });
}

/** An empty group matches every card, so one that cannot fail says nothing and one that always matches ends the condition. */
function alwaysTrue(g: AutomationConditionGroup): boolean {
  if (!g.members.length) return true;
  const subgroups = g.members.map((m) => isGroup(m) && alwaysTrue(m));
  return g.mode === "any" ? subgroups.some(Boolean) : subgroups.every(Boolean);
}

function groupText(group: AutomationConditionGroup, l: Ctx): string {
  if (alwaysTrue(group)) return "";
  const parts = group.members
    .map((m) => {
      if (!isGroup(m)) return rowText(m, l);
      const inner = groupText(m, l);
      return inner ? l.t("sum.group", { inner }) : "";
    })
    .filter(Boolean);
  return fold(l, group.mode === "any" ? "sum.or" : "sum.and", parts);
}

type Ref = Partial<AutomationCardRef> & { user_id?: string; role?: string };

function personText(ref: unknown, l: Ctx): string {
  const r = ref as Ref | null | undefined;
  if (!r) return l.t("sum.nobody");
  if (r.kind === "user") return quote(l, nameOf(l, l.userNames, r.user_id));
  if (r.kind === "actor") return l.t("ref.actor");
  const role = nameOf(l, l.roleNames, r.role);
  return l.t(r.kind === "parent_role_holder" ? "sum.parentRole" : "sum.role", { role });
}

function cardText(ref: unknown, l: Ctx): string {
  const r = ref as Ref | null | undefined;
  if (!r?.kind) return missing(l);
  if (r.kind === "card") return quote(l, r.hidden ? hiddenCard(l) : nameOf(l, l.cardNames, r.card_id));
  if (r.kind === "related") {
    return l.t("sum.relatedVia", { relation: quote(l, nameOf(l, l.relationNames, r.relation_type)) });
  }
  return tOr(l, `ref.${r.kind}`);
}

/** Intl in the user's locale; a locale the browser rejects falls back to English. */
export function intl(locale: string, options: Intl.DateTimeFormatOptions, date: Date): string {
  try {
    return new Intl.DateTimeFormat(locale, options).format(date);
  } catch {
    return new Intl.DateTimeFormat("en", options).format(date);
  }
}

/** A `YYYY-MM-DD` that is a real calendar day, in the locale; anything else reads as the missing text. */
function dateOnly(value: unknown, l: Ctx): string {
  const v = typeof value === "string" ? value : "";
  const d = parseIsoDate(v);
  // A day that rolled over (30 February) does not read back as itself.
  if (!d || toIsoDate(d) !== v) return missing(l);
  return intl(l.locale, { dateStyle: "medium" }, d);
}

function dateText(spec: unknown, l: Ctx): string {
  const s = spec as { kind?: string; days?: number; date?: string } | null | undefined;
  if (!s) return missing(l);
  if (s.kind === "today") return l.t("sum.date.today");
  if (s.kind === "today_plus") return l.t("sum.date.today_plus", { count: Number(s.days ?? 0) });
  return dateOnly(s.date, l);
}

const isDateSpec = (v: unknown) => typeof v === "object" && !!(v as { kind?: string }).kind;

/** A date given as a spec: a fixed day is quoted like any value, today and today plus days read as they are. */
function dateSpecValueText(spec: unknown, l: Ctx): string {
  const s = spec as { kind?: string; date?: string };
  if (s.kind !== "fixed") return dateText(spec, l);
  const day = dateOnly(s.date, l);
  return day === missing(l) ? day : quote(l, day);
}

/** A set_field value reads like a condition's: an option, card or user shows its name, never its key or id. */
function fieldValueText(path: string, value: unknown, l: Ctx): string {
  if (value === "" || value == null) return missing(l);
  if (isDateSpec(value)) return dateSpecValueText(value, l);
  const type = vocabField(l, path)?.type;
  if (type === "boolean") return typeof value === "boolean" ? quote(l, tOr(l, `common:labels.${value ? "yes" : "no"}`)) : missing(l);
  return valueText({ field: path, op: "is", value }, l) || quote(l, value);
}

/** The server stores the action's field as a bare attribute key; the vocabulary and the names use the path. */
const attributePath = (a: AutomationAction) => `attributes.${String(a.field)}`;

/** "a", "a and b", "a, b and c"; nobody when there is none. */
function peopleList(l: Ctx, people: string[]): string {
  const rest = [...people];
  const last = rest.pop();
  if (!last) return l.t("sum.nobody");
  return rest.length ? l.t("sum.and", { a: fold(l, "sum.list", rest), b: last }) : last;
}

/** The host alone: the rest of an address often holds a token. */
function webhookHost(url: unknown, l: Ctx): string {
  try {
    const u = new URL(String(url));
    return u.protocol === "https:" ? u.hostname : missing(l);
  } catch {
    return missing(l);
  }
}

type ActionRenderer = (a: AutomationAction, l: Ctx) => string;
const text = (l: Ctx, v: unknown) => (v ? quote(l, v) : missing(l));

const ACTION_RENDERERS: Record<string, ActionRenderer> = {
  set_field: (a, l) =>
    l.t("sum.act.set_field", {
      field: fieldName(attributePath(a), l),
      value: fieldValueText(attributePath(a), a.value, l),
    }),
  clear_field: (a, l) => l.t("sum.act.clear_field", { field: fieldName(attributePath(a), l) }),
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
  notify: (a, l) => l.t("sum.act.notify", { who: peopleList(l, list(a.recipients ?? []).map((r) => personText(r, l))) }),
  send_survey: (a, l) =>
    l.t("sum.act.send_survey", { who: peopleList(l, list(a.roles ?? []).map((role) => l.t("sum.role", { role: nameOf(l, l.roleNames, role) }))) }),
  remind_survey: (_a, l) => l.t("sum.act.remind_survey"),
  create_risk: (a, l) => l.t("sum.act.create_risk", { title: text(l, a.title_template) }),
  create_decision: (a, l) => l.t("sum.act.create_decision", { title: text(l, a.title_template) }),
  set_description: (_a, l) => l.t("sum.act.set_description"),
  archive_card: (_a, l) => l.t("sum.act.archive_card"),
  update_risk: (_a, l) => l.t("sum.act.update_risk"),
  stop: (_a, l) => l.t("sum.act.stop"),
  webhook: (a, l) => l.t("sum.act.webhook", { host: webhookHost(a.url, l) }),
};

const actionText = (a: AutomationAction, l: Ctx) =>
  (ACTION_RENDERERS[a.kind] ?? ((_a, lab) => lab.t("sum.act.generic")))(a, l);

/** One action in words, as the whole sentence words it. */
export const summarizeAction = (a: AutomationAction, labels: SummaryLabels, locale: string) =>
  actionText(a, { ...labels, locale });

const PLAIN_TRIGGERS = ["card_created", "card_updated", "card_archived", "card_restored", "todo_completed"];

function scheduleText(form: ScheduleForm, when: string, type: string, l: Ctx): string {
  const at = new Date(Date.UTC(2000, 0, 1, form.hour, form.minute));
  const time = intl(l.locale, { hour: "numeric", minute: "2-digit", timeZone: "UTC", timeZoneName: "short" }, at);
  // 2023-01-01 was a Sunday, so weekday 0 to 6 maps onto the first week.
  const weekday = intl(l.locale, { weekday: "long", timeZone: "UTC" }, new Date(Date.UTC(2023, 0, 1 + form.weekday)));
  return l.t(`${when}.schedule_${form.every}`, { type, time, weekday, day: form.day, minute: form.minute });
}

function scheduledText(d: AutomationRuleDraft, type: string, l: Ctx): string {
  const { cron } = d.trigger;
  const when = d.subject_type === SURVEY_SUBJECT ? "sum.whenSurvey" : "sum.when";
  const form = fromCron(cron ?? "");
  return form ? scheduleText(form, when, type, l) : l.t(`${when}.schedule`, { type, cron: cron || missing(l) });
}

function whenText(d: AutomationRuleDraft, l: Ctx): string {
  // A rule about surveys names no card type: its schedule has sentences of its own.
  const type = d.subject_type === SURVEY_SUBJECT ? "" : nameOf(l, l.typeNames, d.subject_type);
  const { kind, relation_type: rel } = d.trigger;
  const key = kind.replace(".", "_");
  if (kind === "schedule") return scheduledText(d, type, l);
  if (kind === "relation.created" || kind === "relation.deleted") {
    return rel
      ? l.t(`sum.when.${key}`, { type, relation: nameOf(l, l.relationNames, rel) })
      : l.t(`sum.when.${key}_any`, { type });
  }
  return PLAIN_TRIGGERS.includes(key) ? l.t(`sum.when.${key}`, { type }) : l.t("sum.when.generic", { type });
}

/** "When a card of type X is updated, if …, then …." `locale` writes the dates, times and weekdays. */
export function summarize(draft: AutomationRuleDraft, labels: SummaryLabels, locale: string): string {
  const l: Ctx = { ...labels, locale };
  const cond = groupText(draft.conditions, l);
  const condition = cond ? l.t("sum.if", { conditions: cond }) : l.t("sum.always");
  const actions = draft.actions.map((a) => actionText(a, l));
  const then = actions.length ? l.t("sum.then", { actions: fold(l, "sum.actions", actions) }) : l.t("sum.noActions");
  // Sonar S7739: {{then}} interpolates a translated string and cannot be called.
  return l.t("sum.sentence", { when: whenText(draft, l), condition, then }); // NOSONAR
}

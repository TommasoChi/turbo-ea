/**
 * The sentence shown above the editor, built from the draft the engine runs:
 * "When …, if …, then …". It names things by their metamodel labels, never by a path.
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

export interface SummaryLabels {
  t: SummaryT;
  vocabulary: AutomationVocabulary | null | undefined;
  typeNames: Record<string, string>;
  /** By field path, as the vocabulary lists it. */
  fieldNames: Record<string, string>;
  /** By field path, then option key. */
  optionNames: Record<string, Record<string, string>>;
  roleNames: Record<string, string>;
  relationNames: Record<string, string>;
  tagNames: Record<string, string>;
  userNames: Record<string, string>;
  cardNames: Record<string, string>;
  subtypeNames: Record<string, string>;
}

const quote = (v: unknown) => `«${String(v)}»`;
const list = (v: unknown): unknown[] => (Array.isArray(v) ? v : [v]);
const quoted = (v: unknown, names: Record<string, string>) =>
  list(v)
    .map((k) => quote(names[String(k)] ?? k))
    .join(", ");

function fieldName(path: string, l: SummaryLabels): string {
  const change = path.startsWith("change.");
  const base = change ? path.slice("change.".length) : path;
  const name = l.fieldNames[base];
  if (!name) return l.t("sum.unknownField");
  return change ? l.t("sum.change", { field: name }) : name;
}

function valueText(row: AutomationConditionRow, l: SummaryLabels): string {
  const { t, vocabulary } = l;
  const kind = vocabulary ? valueKind(vocabulary, row.field, row.op) : "text";
  if (kind === "none") return "";
  const v = row.value;
  if (v === null || v === undefined || v === "") return t("sum.missing");
  if (kind === "between" && Array.isArray(v)) return `${v[0]} – ${v[1]}`;
  if (kind === "int") return t("sum.days", { n: String(v) });
  if (kind === "options" || kind === "option") {
    const path = row.field.replace(/^change\./, "");
    const fromVocabulary = Object.fromEntries(
      (vocabulary?.fields.find((f) => f.path === path)?.options ?? []).map((o) => [o.key, o.label]),
    );
    return quoted(v, { ...fromVocabulary, ...l.optionNames[path] });
  }
  if (kind === "phases" || kind === "phase") {
    return list(v)
      .map((k) => quote(t(`phase.${String(k)}`)))
      .join(", ");
  }
  if (kind === "tags") return quoted(v, l.tagNames);
  if (kind === "user") return quoted(v, l.userNames);
  if (kind === "card" || kind === "cards") return quoted(v, l.cardNames);
  return quote(v);
}

function rowText(row: AutomationConditionRow, l: SummaryLabels): string {
  const { t } = l;
  const value = valueText(row, l);
  const op = row.op ? t(`operator.${row.op}`) : t("sum.missing");
  return `${fieldName(row.field, l)} ${op}${value ? ` ${value}` : ""}`;
}

function groupText(group: AutomationConditionGroup, l: SummaryLabels): string {
  const joiner = ` ${l.t(group.mode === "any" ? "sum.or" : "sum.and")} `;
  return group.members
    .map((m) => (isGroup(m) ? `(${groupText(m, l)})` : rowText(m, l)))
    .join(joiner);
}

type Ref = { kind?: string; user_id?: string; role?: string; card_id?: string; relation_type?: string };

function personText(ref: unknown, l: SummaryLabels): string {
  const { t } = l;
  const r = ref as Ref | null | undefined;
  if (!r) return t("sum.nobody");
  if (r.kind === "user") return quote(l.userNames[r.user_id ?? ""] ?? r.user_id ?? t("sum.missing"));
  if (r.kind === "actor") return t("ref.actor");
  const role = l.roleNames[r.role ?? ""] ?? t("sum.missing");
  return t(r.kind === "parent_role_holder" ? "sum.parentRole" : "sum.role", { role });
}

function cardText(ref: unknown, l: SummaryLabels): string {
  const { t } = l;
  const r = ref as Ref | null | undefined;
  if (!r?.kind) return t("sum.missing");
  if (r.kind === "card") return quote(l.cardNames[r.card_id ?? ""] ?? t("sum.missing"));
  if (r.kind === "related") {
    const relation = l.relationNames[r.relation_type ?? ""];
    return t("sum.relatedVia", { relation: relation ? quote(relation) : t("sum.missing") });
  }
  return t(`ref.${r.kind}`);
}

function dateText(spec: unknown, l: SummaryLabels): string {
  const s = spec as { kind?: string; days?: number; date?: string } | null | undefined;
  if (!s) return l.t("sum.missing");
  if (s.kind === "today") return l.t("sum.date.today");
  if (s.kind === "today_plus") return l.t("sum.date.today_plus", { n: s.days ?? 0 });
  return s.date ?? l.t("sum.missing");
}

function actionText(a: AutomationAction, l: SummaryLabels): string {
  const { t } = l;
  const text = (v: unknown) => (v ? quote(v) : t("sum.missing"));
  const named = (v: unknown, names: Record<string, string>) => names[String(v)] ?? t("sum.missing");
  switch (a.kind) {
    case "set_field":
      return t("sum.act.set_field", {
        field: fieldName(String(a.field), l),
        value: a.value === "" || a.value == null ? t("sum.missing") : quote(a.value),
      });
    case "clear_field":
      return t("sum.act.clear_field", { field: fieldName(String(a.field), l) });
    case "set_lifecycle_date":
      return t("sum.act.set_lifecycle_date", { phase: t(`phase.${String(a.phase)}`), date: dateText(a.date, l) });
    case "set_subtype":
      return t("sum.act.set_subtype", { subtype: named(a.subtype, l.subtypeNames) });
    case "set_parent":
      return t("sum.act.set_parent", { card: cardText(a.target, l) });
    case "set_name":
      return t("sum.act.set_name", { template: text(a.template) });
    case "set_tags": {
      const tags = list(a.tag_ids ?? []);
      return t(`sum.act.set_tags_${String(a.mode ?? "add")}`, {
        tags: tags.length ? quoted(tags, l.tagNames) : t("sum.missing"),
      });
    }
    case "create_related_card":
      return t("sum.act.create_related_card", {
        type: named(a.card_type, l.typeNames),
        name: text(a.name_template),
      });
    case "link_relation": {
      const relation = l.relationNames[String(a.relation_type)];
      return t("sum.act.link_relation", {
        relation: relation ? quote(relation) : t("sum.missing"),
        card: cardText(a.target, l),
      });
    }
    case "assign_stakeholder":
    case "remove_stakeholder":
      return t(`sum.act.${a.kind}`, { role: named(a.role, l.roleNames), who: personText(a.assignee, l) });
    case "create_todo":
      return t("sum.act.create_todo", { who: personText(a.assignee, l), text: text(a.description_template) });
    case "create_risk":
      return t("sum.act.create_risk", { title: text(a.title_template) });
    case "create_decision":
      return t("sum.act.create_decision", { title: text(a.title_template) });
    case "set_description":
    case "archive_card":
    case "update_risk":
    case "stop":
      return t(`sum.act.${a.kind}`);
    default:
      return t("sum.act.generic", { kind: a.kind });
  }
}

function whenText(d: AutomationRuleDraft, l: SummaryLabels): string {
  const { t } = l;
  const type = l.typeNames[d.subject_type] ?? t("sum.missing");
  const { kind, cron, relation_type: rel } = d.trigger;
  if (kind === "schedule") return t("sum.when.schedule", { type, cron: cron || t("sum.missing") });
  if (kind === "relation.created" || kind === "relation.deleted") {
    const relation = rel ? (l.relationNames[rel] ?? t("sum.missing")) : t("sum.anyRelation");
    return t(`sum.when.${kind.replace(".", "_")}`, { type, relation });
  }
  const key = `sum.when.${kind.replace(".", "_")}`;
  return ["card_created", "card_updated", "card_archived", "card_restored", "todo_completed"].includes(
    kind.replace(".", "_"),
  )
    ? t(key, { type })
    : t("sum.when.generic", { type });
}

/** "When a card of type X is updated, if …, then …." */
export function summarize(draft: AutomationRuleDraft, labels: SummaryLabels): string {
  const { t } = labels;
  const cond = draft.conditions.members.length ? groupText(draft.conditions, labels) : "";
  const ifPart = cond ? t("sum.if", { conditions: cond }) : t("sum.always");
  const actions = draft.actions.map((a) => actionText(a, labels));
  const thenPart = actions.length ? t("sum.then", { actions: actions.join("; ") }) : t("sum.noActions");
  return `${whenText(draft, labels)}, ${ifPart}, ${thenPart}.`;
}

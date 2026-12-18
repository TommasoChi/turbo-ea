/**
 * The editor's draft of a rule. The trigger, field, operator and action tables
 * are not mirrored here: they come from the vocabulary the server returns.
 */
import type {
  AutomationConditionGroup,
  AutomationConditionRow,
  AutomationOptions,
  AutomationProblem,
  AutomationRule,
  AutomationRuleDraft,
  AutomationVocabulary,
  AutomationVocabularyField,
} from "@/types";

const CHANGE_PREFIX = "change.";
const DEFAULT_LIMITS: AutomationVocabulary["limits"] = {
  max_depth: 2,
  max_members: 50,
  max_actions: 25,
  name_length: 200,
  template_length: 4000,
};

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

export function isGroup(
  m: AutomationConditionRow | AutomationConditionGroup,
): m is AutomationConditionGroup {
  return Array.isArray((m as AutomationConditionGroup).members);
}

const cardOptions = (): AutomationOptions => ({ once_per_subject: true, reconcile: true });

export function emptyDraft(subjectType = ""): AutomationRuleDraft {
  return {
    name: "",
    description: "",
    subject_type: subjectType,
    trigger: { kind: "card.updated" },
    conditions: { mode: "all", members: [] },
    actions: [],
    options: cardOptions(),
    enabled: false,
  };
}

/** Only the eight keys the server accepts; a stored `chained` option is dropped. */
function pick(r: AutomationRuleDraft): AutomationRuleDraft {
  return clone({
    name: r.name,
    description: r.description,
    subject_type: r.subject_type,
    trigger: r.trigger,
    conditions: r.conditions,
    actions: r.actions,
    options: {
      once_per_subject: r.options?.once_per_subject ?? true,
      reconcile: r.options?.reconcile ?? true,
    },
    enabled: r.enabled,
  });
}

export function draftFromRule(rule: AutomationRule): AutomationRuleDraft {
  return pick(rule);
}

export function toPayload(draft: AutomationRuleDraft): AutomationRuleDraft {
  return { ...pick(draft), name: draft.name.trim() };
}

/** A new card type invalidates the trigger, the conditions and the actions; name and description stay. */
export function clearForTypeChange(draft: AutomationRuleDraft): AutomationRuleDraft {
  return {
    ...emptyDraft(draft.subject_type),
    name: draft.name,
    description: draft.description,
  };
}

interface ResolvedField {
  field: AutomationVocabularyField;
  operators: string[];
  /** The type that decides the value control: a change row reads the field it watches. */
  type: string;
}

function resolveField(vocab: AutomationVocabulary, path: string): ResolvedField | null {
  const change = path.startsWith(CHANGE_PREFIX);
  const field = vocab.fields.find((f) => f.path === (change ? path.slice(CHANGE_PREFIX.length) : path));
  if (!field) return null;
  const operators = change ? (vocab.change_operators[field.type] ?? []) : (vocab.operators[field.type] ?? []);
  return { field, operators, type: field.type };
}

export type ValueKind =
  | "none"
  | "int"
  | "between"
  | "user"
  | "tags"
  | "options"
  | "phases"
  | "cards"
  | "list"
  | "phase"
  | "option"
  | "card"
  | "number"
  | "date"
  | "text";

/** Which value control a row needs. */
export function valueKind(
  vocab: AutomationVocabulary,
  path: string,
  op: string,
): ValueKind {
  const resolved = resolveField(vocab, path);
  if (!resolved || !op || vocab.no_value_ops.includes(op)) return "none";
  if (vocab.int_value_ops.includes(op)) return "int";
  if (op === "between") return "between";
  if (op === "has_user" || op === "not_has_user") return "user";
  const { type, field } = resolved;
  if (vocab.list_value_ops.includes(op)) {
    if (type === "tags") return "tags";
    if (type === "select" || type === "multiselect") return "options";
    if (type === "phase") return "phases";
    if (type === "card") return "cards";
    return "list";
  }
  if (op === "entered_phase" || op === "left_phase" || type === "phase") return "phase";
  if (type === "select") return field.options?.length ? "option" : "text";
  if (type === "multiselect") return "option";
  if (type === "card") return "card";
  if (type === "number") return "number";
  if (type === "date") return "date";
  if (type === "boolean") return "none";
  return "text";
}

const blank = (v: unknown) =>
  v === null || v === undefined || v === "" || (Array.isArray(v) && v.length === 0);

/**
 * What can be checked while typing: required values, the value's shape for the
 * operator, and the limits. The server stays authoritative on save.
 */
export function clientProblems(
  draft: AutomationRuleDraft,
  vocab: AutomationVocabulary | null | undefined,
): AutomationProblem[] {
  const limits = vocab?.limits ?? DEFAULT_LIMITS;
  const out: AutomationProblem[] = [];
  const add = (code: string, path: string, params: Record<string, unknown> = {}) =>
    out.push({ code, path, params });

  if (!draft.name.trim()) add("name_required", "name");
  else if (draft.name.length > limits.name_length) add("name_too_long", "name", { max: limits.name_length });
  if (draft.trigger.kind === "schedule" && !String(draft.trigger.cron ?? "").trim()) {
    add("cron_required", "trigger.cron");
  }

  const walk = (group: AutomationConditionGroup, path: string, level: number) => {
    if (group.members.length > limits.max_members) add("too_many_members", path, { max: limits.max_members });
    group.members.forEach((m, i) => {
      const here = `${path}.members[${i}]`;
      if (isGroup(m)) {
        if (level + 1 >= limits.max_depth) add("group_too_deep", here, { max: limits.max_depth });
        else walk(m, here, level + 1);
        return;
      }
      if (!vocab) return;
      const resolved = resolveField(vocab, m.field);
      if (!resolved) return add("condition_field_unknown", `${here}.field`);
      if (!resolved.operators.includes(m.op)) return add("condition_operator_invalid", `${here}.op`);
      const kind = valueKind(vocab, m.field, m.op);
      if (kind === "none") return;
      const v = m.value;
      const badBetween =
        kind === "between" &&
        !(Array.isArray(v) && v.length === 2 && v.every((x) => x !== "" && x !== null && !Number.isNaN(Number(x))));
      if (blank(v) || badBetween) add("condition_value_required", `${here}.value`);
    });
  };
  walk(draft.conditions, "conditions", 0);

  if (!draft.actions.length) add("actions_required", "actions");
  else if (draft.actions.length > limits.max_actions) add("too_many_actions", "actions", { max: limits.max_actions });
  draft.actions.forEach((a, i) => {
    const spec = vocab?.actions.find((x) => x.kind === a.kind);
    for (const p of spec?.required ?? []) {
      if (blank(a[p])) add("action_param_required", `actions[${i}].${p}`, { param: p });
    }
    for (const [k, v] of Object.entries(a)) {
      if (/template$/.test(k) && typeof v === "string" && v.length > limits.template_length) {
        add("template_too_long", `actions[${i}].${k}`, { max: limits.template_length });
      }
    }
  });
  return out;
}

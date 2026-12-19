/**
 * The editor's draft of a rule. The trigger, field, operator and action tables
 * are not mirrored here: they come from the vocabulary the server returns.
 */
import type {
  AutomationAction,
  AutomationConditionGroup,
  AutomationConditionRow,
  AutomationOptions,
  AutomationProblem,
  AutomationRule,
  AutomationRuleDraft,
  AutomationVocabulary,
  AutomationVocabularyField,
} from "@/types";
import { ROLE_ACTIONS } from "./actionModel";

const CHANGE_PREFIX = "change.";
const DEFAULT_LIMITS: AutomationVocabulary["limits"] = {
  max_depth: 2,
  max_members: 50,
  max_actions: 25,
  name_length: 200,
  template_length: 4000,
};

const clone = <T>(v: T): T => JSON.parse(JSON.stringify(v)) as T;

/** A card id the caller may not read arrives as `hidden:<token>`; it is never looked up and goes back unchanged. */
export const isHiddenCard = (v: unknown): v is string => typeof v === "string" && v.startsWith("hidden:");

export function isGroup(
  m: AutomationConditionRow | AutomationConditionGroup,
): m is AutomationConditionGroup {
  return Array.isArray((m as AutomationConditionGroup).members);
}

/** Is `path` the part of the rule named by `prefix`, or inside it (`actions[1]` holds `actions[1].field`, not `actions[10]`)? */
export const isUnder = (path: string, prefix: string) =>
  path === prefix || path.startsWith(`${prefix}.`) || path.startsWith(`${prefix}[`);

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

/** A new card type invalidates the conditions, the actions and a trigger's relation type; everything else stays. */
export function clearForTypeChange(draft: AutomationRuleDraft): AutomationRuleDraft {
  return {
    ...draft,
    trigger: { ...draft.trigger, relation_type: undefined },
    conditions: { mode: "all", members: [] },
    actions: [],
  };
}

interface ResolvedField {
  field: AutomationVocabularyField;
  operators: string[];
  /** The type that decides the value control: a change row reads the field it watches. */
  type: string;
}

/** The field a row reads: a change row (`change.<path>`) watches the field at `<path>`. */
export const bareField = (path: string) => (path.startsWith(CHANGE_PREFIX) ? path.slice(CHANGE_PREFIX.length) : path);

function resolveField(vocab: AutomationVocabulary, path: string): ResolvedField | null {
  const change = path.startsWith(CHANGE_PREFIX);
  const field = vocab.fields.find((f) => f.path === bareField(path));
  if (!field) return null;
  const operators = change ? (vocab.change_operators[field.type] ?? []) : (vocab.operators[field.type] ?? []);
  return { field, operators, type: field.type };
}

/** The operators a row's field offers: none for a field the vocabulary does not list. */
export function operatorsFor(vocab: AutomationVocabulary, path: string): string[] {
  return resolveField(vocab, path)?.operators ?? [];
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

const LIST_KINDS: Record<string, ValueKind> = {
  tags: "tags",
  select: "options",
  multiselect: "options",
  phase: "phases",
  card: "cards",
};
const SINGLE_KINDS: Record<string, ValueKind> = {
  phase: "phase",
  multiselect: "option",
  card: "card",
  number: "number",
  date: "date",
  boolean: "none",
};

/** The control an operator alone decides, or null when the field's type decides. */
function opKind(vocab: AutomationVocabulary, op: string): ValueKind | null {
  if (vocab.no_value_ops.includes(op)) return "none";
  if (vocab.int_value_ops.includes(op)) return "int";
  if (vocab.range_value_ops.includes(op)) return "between";
  if (vocab.user_value_ops.includes(op)) return "user";
  return null;
}

/** Which value control a row needs. */
export function valueKind(vocab: AutomationVocabulary, path: string, op: string): ValueKind {
  const resolved = resolveField(vocab, path);
  if (!resolved || !op) return "none";
  const byOp = opKind(vocab, op);
  if (byOp) return byOp;
  const { type, field } = resolved;
  if (vocab.list_value_ops.includes(op)) return LIST_KINDS[type] ?? "list";
  if (vocab.phase_value_ops.includes(op)) return "phase";
  if (type === "select") return field.options?.length ? "option" : "text";
  return SINGLE_KINDS[type] ?? "text";
}

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null && !Array.isArray(v);

const blank = (v: unknown) =>
  v === null || v === undefined || v === "" || (Array.isArray(v) && v.length === 0);

/** The server's `_is_number`: a real number, never a numeric string or a boolean. */
const isNumber = (x: unknown) => typeof x === "number" && Number.isFinite(x);

type Add = (code: string, path: string, params?: Record<string, unknown>) => void;
type Limits = AutomationVocabulary["limits"];

function checkRow(
  row: AutomationConditionRow,
  path: string,
  vocab: AutomationVocabulary,
  add: Add,
): void {
  const resolved = resolveField(vocab, row.field);
  if (!resolved) return add("condition_field_unknown", `${path}.field`);
  if (!resolved.operators.includes(row.op)) return add("condition_operator_invalid", `${path}.op`);
  const kind = valueKind(vocab, row.field, row.op);
  if (kind === "none") return;
  const v = row.value;
  const badRange = kind === "between" && !(Array.isArray(v) && v.length === 2 && v.every(isNumber));
  const badInt = kind === "int" && !(typeof v === "number" && Number.isInteger(v) && v >= 0);
  if (blank(v) || badRange || badInt) add("condition_value_required", `${path}.value`);
}

function checkGroup(
  group: AutomationConditionGroup,
  path: string,
  level: number,
  ctx: { vocab: AutomationVocabulary | null | undefined; limits: Limits; add: Add },
): void {
  const { vocab, limits, add } = ctx;
  if (group.members.length > limits.max_members) add("too_many_members", path, { max: limits.max_members });
  group.members.forEach((m, i) => {
    const here = `${path}.members[${i}]`;
    if (!isGroup(m)) return vocab ? checkRow(m, here, vocab, add) : undefined;
    if (level + 1 >= limits.max_depth) add("group_too_deep", here, { max: limits.max_depth });
    else checkGroup(m, here, level + 1, ctx);
  });
}

/** The server wants an explicit true, not just a value (a missing one is already reported as required). */
function checkArchive(a: AutomationAction, i: number, add: Add): void {
  if (a.kind === "archive_card" && !blank(a.confirm) && a.confirm !== true) add("archive_confirm_required", `actions[${i}].confirm`);
}

function checkAction(
  a: AutomationAction,
  i: number,
  vocab: AutomationVocabulary | null | undefined,
  limits: Limits,
  add: Add,
): void {
  const spec = vocab?.actions.find((x) => x.kind === a.kind);
  // The vocabulary lists what this caller may author: a stored action outside it is refused on save.
  if (vocab && !spec) add(ROLE_ACTIONS.includes(a.kind) ? "role_permission_required" : "not_available", `actions[${i}].kind`);
  for (const p of spec?.required ?? []) {
    if (blank(a[p])) add("action_param_required", `actions[${i}].${p}`, { param: p });
  }
  checkArchive(a, i, add);
  for (const [k, v] of Object.entries(a)) checkParam(k, v, `actions[${i}].${k}`, limits, add);
}

/** A fixed date needs its day, and a text stays within the length the server accepts. */
function checkParam(name: string, v: unknown, path: string, limits: Limits, add: Add): void {
  if (isRecord(v) && v.kind === "fixed" && blank(v.date)) add("action_param_required", path, { param: name });
  if (/template$/.test(name) && typeof v === "string" && v.length > limits.template_length) {
    add("template_too_long", path, { max: limits.template_length });
  }
}

function checkActions(
  actions: AutomationRuleDraft["actions"],
  vocab: AutomationVocabulary | null | undefined,
  limits: Limits,
  add: Add,
): void {
  if (!actions.length) add("actions_required", "actions");
  else if (actions.length > limits.max_actions) add("too_many_actions", "actions", { max: limits.max_actions });
  actions.forEach((a, i) => checkAction(a, i, vocab, limits, add));
}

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
  const add: Add = (code, path, params = {}) => out.push({ code, path, params });

  // The payload sends the trimmed name, so the limit counts that.
  const name = draft.name.trim();
  if (!name) add("name_required", "name");
  else if (name.length > limits.name_length) add("name_too_long", "name", { max: limits.name_length });
  if (!draft.subject_type) add("card_type_unknown", "subject_type");
  if (draft.trigger.kind === "schedule" && !String(draft.trigger.cron ?? "").trim()) {
    add("cron_required", "trigger.cron");
  }
  checkGroup(draft.conditions, "conditions", 0, { vocab, limits, add });
  checkActions(draft.actions, vocab, limits, add);
  return out;
}

/** What the action forms and the actions list know about the released kinds, apart from how they look. */
import type { AutomationAction } from "@/types";

/** The two actions that hand out stakeholder roles: they need their own permission. */
export const ROLE_ACTIONS = ["assign_stakeholder", "remove_stakeholder"];
/** The groups of the Add action menu, in order. */
export const CATEGORIES = ["cards", "people", "governance", "integration", "flow"];
export const ACTION_ICONS: Record<string, string> = {
  set_field: "edit",
  clear_field: "backspace",
  set_lifecycle_date: "event",
  set_subtype: "category",
  set_parent: "account_tree",
  set_name: "title",
  set_description: "notes",
  set_tags: "sell",
  create_related_card: "add_box",
  link_relation: "link",
  archive_card: "archive",
  assign_stakeholder: "person_add",
  remove_stakeholder: "person_remove",
  create_todo: "checklist",
  notify: "notifications",
  create_risk: "warning",
  update_risk: "edit_note",
  create_decision: "gavel",
  stop: "block",
  webhook: "webhook",
  send_survey: "assignment",
  remind_survey: "assignment_late",
};

/** The most recipients the server takes on one notify action. */
export const MAX_RECIPIENTS = 20;

/** The subject of a rule about surveys rather than cards. */
export const SURVEY_SUBJECT = "__surveys__";
export const MAX_SURVEY_FIELDS = 20;
/** The most a reminder waits, in days, and the most reminders one person gets. */
export const MAX_AFTER_DAYS = 365;
export const MAX_REMINDERS_CAP = 20;
/** A scan acts once for these, so a rule holds one of each at most. */
export const ONCE_PER_RULE = ["send_survey", "remind_survey"];

/** A survey has no role holders: a rule about surveys notifies named people only. */
export const newRecipient = (surveys: boolean) => (surveys ? { kind: "user", user_id: "" } : rolePerson());

export const rolePerson = () => ({ kind: "role_holder", role: "" });
const cardTarget = () => ({ kind: "card", card_id: "" });

const DEFAULTS: Record<string, () => AutomationAction> = {
  set_field: () => ({ kind: "set_field", field: "", value: "" }),
  clear_field: () => ({ kind: "clear_field", field: "" }),
  set_lifecycle_date: () => ({ kind: "set_lifecycle_date", phase: "endOfLife", date: { kind: "today_plus", days: 0 } }),
  set_subtype: () => ({ kind: "set_subtype", subtype: "" }),
  set_parent: () => ({ kind: "set_parent", target: cardTarget() }),
  set_name: () => ({ kind: "set_name", template: "{{card.name}}", mode: "replace" }),
  set_description: () => ({ kind: "set_description", template: "", mode: "append" }),
  set_tags: () => ({ kind: "set_tags", tag_ids: [], mode: "add" }),
  create_related_card: () => ({ kind: "create_related_card", card_type: "", name_template: "{{card.name}}", relation_type: "", subtype: null }),
  link_relation: () => ({ kind: "link_relation", relation_type: "", target: cardTarget() }),
  archive_card: () => ({ kind: "archive_card", confirm: false, cascade_children: false }),
  assign_stakeholder: () => ({ kind: "assign_stakeholder", role: "", assignee: rolePerson() }),
  remove_stakeholder: () => ({ kind: "remove_stakeholder", role: "", assignee: rolePerson() }),
  create_todo: () => ({ kind: "create_todo", description_template: "", assignee: rolePerson(), due: { kind: "today_plus", days: 14 } }),
  notify: () => ({ kind: "notify", recipients: [rolePerson()], title_template: "", message_template: "", summary_title_template: "" }),
  create_risk: () => ({
    kind: "create_risk",
    title_template: "",
    description_template: "",
    category: "operational",
    probability: "medium",
    impact: "medium",
    owner: null,
    target: null,
  }),
  update_risk: () => ({ kind: "update_risk", title_template: "", description_template: "", owner: null, target: null }),
  create_decision: () => ({ kind: "create_decision", title_template: "", context_template: "" }),
  stop: () => ({ kind: "stop" }),
  webhook: () => ({ kind: "webhook", url: "" }),
  send_survey: () => ({ kind: "send_survey", name_template: "", message_template: "", description_template: "", roles: [], fields: [] }),
  remind_survey: () => ({ kind: "remind_survey", title_template: "", message_template: "", after_days: 7, max_reminders: 3 }),
};

/** A new action of `kind` with every parameter the server needs, empty or at a sensible start. */
export const defaultAction = (kind: string, surveys = false): AutomationAction => {
  const action = (DEFAULTS[kind] ?? (() => ({ kind })))();
  return surveys && kind === "notify" ? { ...action, recipients: [newRecipient(true)] } : action;
};

/** A kind a stored action already holds stays on offer, so its select never shows blank. */
export const keeping = (kinds: string[], held?: string) => (held && !kinds.includes(held) ? [...kinds, held] : kinds);

/** The kinds of person on offer: nobody triggers a scheduled rule, and only a type with a hierarchy has a parent. */
export function personKinds(offered: string[], triggerKind: string, hasHierarchy: boolean, held?: string) {
  return keeping(
    offered.filter((k) => (k !== "actor" || triggerKind !== "schedule") && (k !== "parent_role_holder" || hasHierarchy)),
    held,
  );
}

/** The kinds of card on offer: the other end of a relation needs a relation trigger, a parent a hierarchy, a related card a relation. */
export function cardKinds(offered: string[], triggerKind: string, hasHierarchy: boolean, relationCount: number, held?: string) {
  return keeping(
    offered.filter(
      (k) =>
        (k !== "trigger_card" || triggerKind.startsWith("relation.")) &&
        (k !== "parent" || hasHierarchy) &&
        (k !== "related" || relationCount > 0),
    ),
    held,
  );
}

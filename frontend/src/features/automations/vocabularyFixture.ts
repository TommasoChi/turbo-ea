import type { AutomationVocabulary } from "@/types";

export const vocabularyFixture: AutomationVocabulary = {
  triggers: ["card.created", "card.updated", "relation.created", "schedule"],
  fields: [
    { path: "name", type: "text", label: "Name", group: "card" },
    { path: "data_quality", type: "number", label: "Data quality", group: "card" },
    { path: "lifecycle.phase", type: "phase", label: "Lifecycle phase", group: "lifecycle" },
    {
      path: "attributes.criticality",
      type: "select",
      label: "Business criticality",
      group: "attributes",
      options: [
        { key: "high", label: "Mission critical" },
        { key: "low", label: "Low" },
      ],
    },
    { path: "stakeholders.owner", type: "stakeholder_role", label: "Owner", group: "stakeholders" },
  ],
  operators: {
    text: ["is", "contains", "is_empty"],
    number: ["eq", "gt", "between", "within_next_days", "is_empty"],
    phase: ["is", "is_one_of"],
    select: ["is", "is_one_of", "is_empty"],
    stakeholder_role: ["has_anyone", "has_user"],
  },
  change_operators: {
    text: ["changed", "changed_from", "changed_to"],
    number: ["changed", "increased_above"],
  },
  no_value_ops: ["is_empty", "has_anyone", "changed"],
  list_value_ops: ["is_one_of"],
  int_value_ops: ["within_next_days", "more_than_days_ago", "more_than_days_ahead", "count_gte"],
  count_value_ops: ["count_gte"],
  range_value_ops: ["between"],
  user_value_ops: ["has_user", "not_has_user"],
  phase_value_ops: ["entered_phase", "left_phase"],
  actions: [
    { kind: "set_field", category: "cards", params: ["field", "value"], required: ["field"] },
    {
      kind: "create_todo",
      category: "people",
      params: ["description_template", "assignee"],
      required: ["description_template"],
    },
    { kind: "stop", category: "flow", params: [], required: [] },
  ],
  person_refs: ["role_holder", "user", "actor"],
  card_refs: ["card", "subject", "parent"],
  limits: { max_depth: 2, max_members: 50, max_actions: 25, name_length: 200, template_length: 4000 },
};

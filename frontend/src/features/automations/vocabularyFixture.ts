import type { AutomationVocabulary } from "@/types";

/** The server's vocabulary in its real shape: identifiers only, no display text. */
export const vocabularyFixture: AutomationVocabulary = {
  triggers: ["card.created", "card.updated", "relation.created", "schedule"],
  fields: [
    { path: "name", type: "text", group: "card", source: "builtin" },
    { path: "data_quality", type: "number", group: "card", source: "builtin" },
    { path: "tags", type: "tags", group: "card", source: "tag" },
    {
      path: "subtype",
      type: "select",
      group: "card",
      source: "builtin",
      options: [{ key: "businessApplication" }, { key: "microservice" }],
    },
    { path: "lifecycle.phase", type: "phase", group: "lifecycle", source: "builtin" },
    { path: "lifecycle.plan", type: "date", group: "lifecycle", source: "builtin" },
    {
      path: "attributes.criticality",
      type: "select",
      group: "attributes",
      source: "attribute",
      key: "criticality",
      options: [{ key: "high" }, { key: "low" }],
    },
    {
      path: "eol.status",
      type: "select",
      group: "eol",
      source: "eol",
      options: [{ key: "eol" }, { key: "approaching" }, { key: "supported" }, { key: "unknown" }],
    },
    { path: "stakeholders.owner", type: "stakeholder_role", group: "stakeholders", source: "stakeholder", key: "owner" },
    { path: "relations.uses", type: "relation", group: "relations", source: "relation", key: "uses" },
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
    { kind: "set_field", category: "cards", params: ["field", "value"], required: ["field", "value"] },
    {
      kind: "create_todo",
      category: "people",
      params: ["description_template", "assignee", "due"],
      required: ["description_template", "assignee"],
    },
    { kind: "stop", category: "flow", params: [], required: [] },
  ],
  person_refs: ["user", "role_holder", "actor", "parent_role_holder"],
  card_refs: ["card", "subject", "parent", "related", "trigger_card"],
  risk: {
    categories: ["security", "operational"],
    probabilities: ["very_high", "high", "medium", "low"],
    impacts: ["critical", "high", "medium", "low"],
  },
  limits: { max_depth: 2, max_members: 50, max_actions: 25, name_length: 200, template_length: 4000 },
};

import { describe, expect, it } from "vitest";

import en from "@/i18n/locales/en/automations.json";

/**
 * Copied from the backend's `PROBLEM_CODES`. To regenerate it, from `backend/`:
 *   ./venv/Scripts/python.exe -c "from app.services.automations.model import PROBLEM_CODES; print(sorted(PROBLEM_CODES))"
 * (`venv/bin/python` on Linux and macOS), and paste the list below.
 */
const PROBLEM_CODES = [
  "action_field_unknown", "action_not_object", "action_param_required", "action_phase_invalid",
  "action_subtype_unknown", "action_tag_unknown", "action_unknown", "actions_required",
  "archive_confirm_required", "card_ref_card_required", "card_ref_invalid", "card_ref_relation_required",
  "card_type_unknown", "change_needs_update_trigger", "condition_field_unknown", "condition_not_object",
  "condition_operator_invalid", "condition_phase_invalid", "condition_subtype_unknown", "condition_tag_unknown",
  "condition_value_not_count", "condition_value_not_list", "condition_value_not_number",
  "condition_value_required", "cron_invalid", "cron_required", "group_members_not_list", "group_mode_invalid",
  "group_not_object", "group_too_deep", "name_required", "name_too_long", "not_available", "option_not_boolean",
  "options_not_object", "organization_needs_admin", "person_ref_invalid", "person_ref_user_required",
  "relation_card_type_mismatch", "relation_not_reaching", "risk_category_invalid", "risk_impact_invalid",
  "risk_probability_invalid", "role_permission_required", "role_unknown", "rule_not_object", "tag_mode_invalid",
  "template_too_long", "too_many_actions", "too_many_members", "trigger_invalid",
  "value_too_deep",
];

const table = en as Record<string, string>;
/** The one sentence a code the client does not know falls back to; it belongs to no code. */
const GENERIC = "problems.unknown";

describe("problem codes", () => {
  it("has one English sentence for every code the backend can send", () => {
    const missing = PROBLEM_CODES.filter((c) => !table[`problems.${c}`]);
    expect(missing).toEqual([]);
  });

  it("has no sentence for a code the backend no longer sends", () => {
    const stale = Object.keys(table)
      .filter((k) => k.startsWith("problems.") && k !== GENERIC)
      .filter((k) => !PROBLEM_CODES.includes(k.slice("problems.".length)));
    expect(stale).toEqual([]);
  });

  it("keeps the code list sorted and free of repeats, as the command prints it", () => {
    expect(PROBLEM_CODES).toEqual([...new Set(PROBLEM_CODES)].sort());
  });

  it("uses only placeholders a problem carries as a plain number", () => {
    const used = Object.entries(table)
      .filter(([k]) => k.startsWith("problems."))
      .flatMap(([, v]) => [...v.matchAll(/\{\{(\w+)\}\}/g)].map((m) => m[1]));
    expect(new Set(used)).toEqual(new Set(["max"]));
  });
});

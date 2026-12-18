import { describe, expect, it } from "vitest";

import en from "@/i18n/locales/en/automations.json";

/**
 * Copied from the backend. To regenerate, from `backend/app/services/automations/`:
 *   success codes: grep -ohE 'ActionResult\("[a-z_]+", "[a-z_]+"' actions.py | sed -E 's/.*, "//; s/"//' | sort -u
 *   failure codes: grep -ohE '(ActionError|Refused)\("[a-z_]+"' actions.py gateway.py | sed -E 's/.*\("//; s/"//' | sort -u
 * (plus `unexpected_error`, which the engine reports), and paste the lists below. A success code the UI has no
 * sentence for reads as "Act on the card"; a failure code with none reads as "the action was refused".
 */
const SUCCESS_CODES = [
  "card_archived", "decision_exists", "decision_filed", "description_set", "description_unchanged",
  "field_already_empty", "field_cleared", "field_set", "field_unchanged", "lifecycle_set", "lifecycle_unchanged",
  "name_set", "name_unchanged", "nobody_to_assign", "parent_set", "parent_unchanged", "related_card_created",
  "relation_linked", "risk_exists", "risk_not_found", "risk_raised", "risk_updated", "stakeholder_assigned",
  "stakeholder_removed", "stopped", "subtype_set", "subtype_unchanged", "tags_set", "todos_created",
];

const FAILURE_CODES = [
  "action_not_available", "already_archived", "archive_not_confirmed", "archived", "card_is_its_own_parent",
  "card_ref_unresolved", "date_missing", "description_empty", "field_not_writable", "has_children",
  "inactive_user", "invalid_date", "invalid_lifecycle", "invalid_relation_endpoints", "name_empty", "not_automation_risk",
  "not_found", "template_too_long", "title_empty", "unexpected_error", "unknown_relation_type", "value_not_a_number",
];

/** Failure codes read through the generic sentence on purpose: a bare validation answer or an HTTP status. */
const GENERIC_FAILURES = ["invalid", "invalid_id"];

const table = en as Record<string, string>;
/** A sentence key without its plural suffix or its variant: `action.x_one` and `action.x_hidden` belong to code `x`. */
const codeOf = (key: string, prefix: string) =>
  key
    .slice(prefix.length)
    .replace(/_(one|other)$/, "")
    .replace(/_(hidden|ref)$/, "");

const has = (prefix: string, code: string) =>
  Object.keys(table).some((k) => k.startsWith(prefix) && codeOf(k, prefix) === code);

describe("action codes", () => {
  it("has a sentence for every code an action can succeed with", () => {
    expect(SUCCESS_CODES.filter((c) => !has("action.", c))).toEqual([]);
  });

  it("has a sentence for every code an action can fail with", () => {
    expect(FAILURE_CODES.filter((c) => !has("failure.", c))).toEqual([]);
  });

  it("has no sentence for a code the backend no longer sends", () => {
    const stale = (prefix: string, codes: string[], keep: string[]) =>
      Object.keys(table)
        .filter((k) => k.startsWith(prefix))
        .map((k) => codeOf(k, prefix))
        .filter((c) => !keep.includes(c) && !codes.includes(c));
    expect(stale("action.", SUCCESS_CODES, ["unknown"])).toEqual([]);
    expect(stale("failure.", FAILURE_CODES, ["unknown"])).toEqual([]);
  });

  it("keeps the generic failures out of the list, and the lists sorted and free of repeats", () => {
    expect(FAILURE_CODES.filter((c) => GENERIC_FAILURES.includes(c))).toEqual([]);
    expect(SUCCESS_CODES).toEqual([...new Set(SUCCESS_CODES)].sort());
    expect(FAILURE_CODES).toEqual([...new Set(FAILURE_CODES)].sort());
  });
});

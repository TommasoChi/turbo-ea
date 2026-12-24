import { describe, expect, it } from "vitest";
import { createInstance } from "i18next";
import en from "@/i18n/locales/en/automations.json";
import type { AutomationProblem } from "@/types";
import { problemText, withoutRepeats } from "./problemWords";

const p = (code: string, path: string): AutomationProblem => ({ code, path, params: {} });

describe("withoutRepeats", () => {
  it("keeps one problem per code and place, in order", () => {
    expect(withoutRepeats([p("a", "x"), p("a", "x"), p("a", "y"), p("b", "x")])).toEqual([p("a", "x"), p("a", "y"), p("b", "x")]);
  });
});

describe("problemText: the card type", () => {
  const t = ((key: string) =>
    ({
      "when.cardTypeMissing": "Choose a card type.",
      "problems.card_type_unknown": "The card type of this rule does not exist.",
    })[key] ?? key) as never;

  it("asks for a card type when none was chosen, with no params or an empty one", () => {
    expect(problemText(t, { code: "card_type_unknown", path: "subject_type" })).toBe("Choose a card type.");
    expect(problemText(t, p("card_type_unknown", "subject_type"))).toBe("Choose a card type.");
    expect(problemText(t, { code: "card_type_unknown", path: "subject_type", params: { subject_type: "" } })).toBe("Choose a card type.");
  });

  it("says the type does not exist when a named one is unknown", () => {
    expect(problemText(t, { code: "card_type_unknown", path: "subject_type", params: { subject_type: "Gone" } })).toBe(
      "The card type of this rule does not exist.",
    );
  });
});

describe("problemText: the refusals a person's role causes", () => {
  const i18n = createInstance();
  i18n.init({ lng: "en", resources: { en: { automations: en } }, interpolation: { escapeValue: false } });
  const t = i18n.getFixedT("en", "automations") as never;

  it.each([
    ["fallback_grant_required", "fallback_user_id", "You are not allowed to change the fallback person, because that person can receive stakeholder roles."],
    ["read_scope_restricted", "", "Some cards are hidden from you, and a rule runs on every card of its type, so you are not allowed to do this."],
    ["cost_view_required", "actions[0]", "This uses a cost field, and you are not allowed to see costs."],
    ["cost_edit_required", "actions[0]", "This action changes a cost field, and you are not allowed to change costs."],
  ])("words %s in its own sentence", (code, path, text) => {
    expect(problemText(t, p(code, path))).toBe(text);
  });

  it.each([
    ["conditions", "A group holds at most 20 conditions."],
    ["conditions.members[1].members[0]", "A group holds at most 20 conditions."],
    ["conditions.members[0].value", "A list holds at most 20 values."],
    ["actions[0].value", "A list holds at most 20 values."],
  ])("words too_many_members at %s for a group or a list, with the limit", (path, text) => {
    expect(problemText(t, { code: "too_many_members", path, params: { max: 20 } })).toBe(text);
  });
});

describe("problemText: the survey refusals", () => {
  const i18n = createInstance();
  i18n.init({ lng: "en", resources: { en: { automations: en } }, interpolation: { escapeValue: false } });
  const t = i18n.getFixedT("en", "automations") as never;
  const names = { "attributes.cost": "Cost" };

  it.each([
    ["action_needs_schedule", {}, "A survey can only be sent by a rule that runs on a schedule."],
    ["survey_action_repeated", {}, "A rule can send one survey, or one reminder."],
    ["too_many_survey_fields", { max: 20 }, "A survey asks for at most 20 fields."],
    ["survey_field_repeated", { field: "cost" }, "The survey lists Cost twice."],
    ["survey_field_is_cost", { field: "cost" }, "A survey cannot ask for the cost field Cost."],
    ["action_not_for_subject", {}, "An action does not fit what this rule is about."],
    ["number_out_of_range", { min: 1, max: 365 }, "Enter a whole number from 1 to 365."],
    ["survey_permission_required", {}, "This needs the permission to manage surveys, which you do not have."],
  ])("words %s", (code, params, text) => {
    expect(problemText(t, { code, path: "actions[0]", params }, names)).toBe(text);
  });
});

describe("problemText: the webhook refusals", () => {
  const i18n = createInstance();
  i18n.init({ lng: "en", resources: { en: { automations: en } }, interpolation: { escapeValue: false } });
  const t = i18n.getFixedT("en", "automations") as never;

  it.each([
    ["webhook_url_invalid", {}, "Enter a full address that starts with https:// and holds no user name or password."],
    ["webhook_host_not_allowed", { host: "a.example" }, "a.example is not one of the allowed hosts."],
    ["webhook_secret_unknown", { name: "billing" }, "There is no signing secret named billing."],
    ["webhook_host_invalid", {}, "Write a host name only, without a scheme, port or path."],
    ["webhook_too_many_hosts", { max: 50 }, "List at most 50 hosts."],
    ["webhook_secret_invalid", { min: 16, max: 500 }, "A secret name takes up to 50 lower-case letters, digits, dashes and underscores; the secret takes 16 to 500 characters."],
    ["webhook_too_many_secrets", { max: 20 }, "At most 20 signing secrets can be saved."],
    ["person_ref_unknown", {}, "The rule names a person who does not exist."],
  ])("words %s", (code, params, text) => {
    expect(problemText(t, { code, path: "actions[0].url", params })).toBe(text);
  });
});

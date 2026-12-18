/**
 * The sentences the Security & admin log shows for a change to an Automations
 * rule: each kind rendered from the arguments the backend writes (a code under
 * the name of the argument it arrives in, a label or the author's own text
 * everywhere else), the labels of the fields a rule or the settings entry
 * carries, and the action names.
 */
import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import i18n from "@/i18n";
import en from "@/i18n/locales/en/admin.json";

vi.mock("@/hooks/useDateFormat", async () => {
  const actual = await vi.importActual<typeof import("@/hooks/useDateFormat")>("@/hooks/useDateFormat");
  return {
    ...actual,
    useDateFormat: () => ({
      dateFormat: "YYYY-MM-DD",
      loading: false,
      formatDate: (d?: string | null) => (d ? `D[${d}]` : ""),
      formatDateTime: (d?: string | null) => (d ? `DT[${d}]` : ""),
      invalidate: vi.fn(),
      example: "",
    }),
  };
});

import { type ChangeItem } from "./securityLogDetails";
import { actionLabelKey } from "./SecurityLogTypes";
import { useItemSentence, useValueFormatter } from "./SecurityLogEntryDrawer";

const labels = en as Record<string, string>;
const t = (key: string) => i18n.t(`admin:${key}`, { lng: "en" }) as string;
const YES = i18n.t("common:labels.yes", { lng: "en" }) as string;
const NO = i18n.t("common:labels.no", { lng: "en" }) as string;

function sentence(item: ChangeItem): string {
  const { result } = renderHook(() => useItemSentence(useValueFormatter({}, "automation")));
  return result.current(item);
}

describe("Automations sentences in the Security & admin log", () => {
  it("words a trigger change, with what narrows each trigger", () => {
    expect(
      sentence({
        kind: "automation.trigger_changed",
        old_kind: "card.created",
        new_kind: "schedule",
        new_detail: "0 3 * * *",
      }),
    ).toBe("Changed the trigger from “When created” to “On a schedule (0 3 * * *)”");
    expect(
      sentence({
        kind: "automation.trigger_changed",
        old_kind: "card.updated",
        new_kind: "relation.created",
        old_detail: "Runs on",
      }),
    ).toBe("Changed the trigger from “When updated (Runs on)” to “When a relation is added”");
    expect(
      sentence({
        kind: "automation.trigger_changed",
        old_kind: "card.archived",
        new_kind: "card.restored",
      }),
    ).toBe("Changed the trigger from “When archived” to “When restored”");
  });

  it("words an added condition whose value is a list of labels", () => {
    expect(
      sentence({
        kind: "automation.condition_added",
        field: "Business criticality",
        operator: "is_one_of",
        value: ["Mission critical", "High"],
        group: "all",
      }),
    ).toBe(
      "Added the condition “Business criticality is one of Mission critical, High” (group: All)",
    );
  });

  it("names a built-in field by its words when the condition has no value", () => {
    expect(
      sentence({
        kind: "automation.condition_added",
        field_code: "parent_id",
        operator: "is_empty",
        group: "any",
      }),
    ).toBe("Added the condition “Parent is empty” (group: Any)");
  });

  it("words the codes of a system enumeration in a condition value", () => {
    expect(
      sentence({
        kind: "automation.condition_added",
        field_code: "lifecycle.phase",
        operator: "is_one_of",
        value_code: ["active", "phaseOut"],
        group: "all",
      }),
    ).toBe("Added the condition “Lifecycle phase is one of Active, Phase out” (group: All)");
    expect(
      sentence({
        kind: "automation.condition_removed",
        field_code: "approval_status",
        operator: "is",
        value_code: ["APPROVED"],
        group: "all",
      }),
    ).toBe("Removed the condition “Approval status is Approved” (group: All)");
  });

  it("words a removed condition and keeps the author's text as typed", () => {
    expect(
      sentence({
        kind: "automation.condition_removed",
        field: "Cost centre",
        operator: "contains",
        value: ["R&D", "is_on"],
        group: "all",
      }),
    ).toBe("Removed the condition “Cost centre contains R&D, is_on” (group: All)");
  });

  it("words a changed condition and the group it moved to", () => {
    expect(
      sentence({
        kind: "automation.condition_changed",
        field: "Status",
        old_operator: "is",
        new_operator: "is_not",
        old_value: ["Active"],
        new_value: ["Active"],
      }),
    ).toBe("Changed the condition on “Status” from “is Active” to “is not Active”");
    expect(
      sentence({
        kind: "automation.condition_changed",
        field_code: "lifecycle.phase",
        old_operator: "is",
        new_operator: "is_one_of",
        old_value_code: ["active"],
        new_value_code: ["active", "phaseOut"],
        old_group: "all",
        new_group: "any",
      }),
    ).toBe(
      "Changed the condition on “Lifecycle phase” from “is Active” to “is one of Active, Phase out” (group: All → Any)",
    );
  });

  it("builds an action from the arguments it carries, whatever the subset", () => {
    expect(
      sentence({
        kind: "automation.action_added",
        action: "set_field",
        field: "Status",
        value: ["Active"],
      }),
    ).toBe("Added the action “Set a field” (Field: Status; Value: Active)");
    expect(sentence({ kind: "automation.action_added", action: "stop" })).toBe(
      "Added the action “Stop”",
    );
    expect(
      sentence({
        kind: "automation.action_added",
        action: "set_lifecycle_date",
        phase: "active",
        date_kind: "today_plus",
        date_days: 30,
      }),
    ).toBe(
      "Added the action “Set a lifecycle date” (Phase: Active; Date: today plus a number of days; Days after today: 30)",
    );
    expect(
      sentence({
        kind: "automation.action_added",
        action: "create_risk",
        title_template: "Review {{name}}",
        category: "security",
        probability: "very_high",
        impact: "high",
        owner_kind: "role_holder",
        owner_role: "Application Owner",
        target_kind: "subject",
      }),
    ).toBe(
      "Added the action “Raise a risk” (Title: Review {{name}}; Category: Security; Probability: Very high; Impact: High; Owner: the holder of a role; Role held: Application Owner; Target: the card itself)",
    );
    expect(
      sentence({
        kind: "automation.action_added",
        action: "assign_stakeholder",
        role: "Technical Owner",
        assignee_kind: "user",
        assignee_user: "Dana Rossi",
      }),
    ).toBe(
      "Added the action “Assign a stakeholder” (Stakeholder role: Technical Owner; Assign to: a person; Person: Dana Rossi)",
    );
    expect(
      sentence({
        kind: "automation.action_added",
        action: "set_tags",
        mode: "add",
        tags: ["Cloud", "Strategic"],
      }),
    ).toBe("Added the action “Change the tags” (How: add; Tags: Cloud, Strategic)");
    expect(
      sentence({
        kind: "automation.action_added",
        action: "archive_card",
        confirm: true,
        cascade_children: false,
      }),
    ).toBe(
      `Added the action “Archive the card” (Confirmed: ${YES}; Archive the child cards too: ${NO})`,
    );
  });

  it("words a removed action", () => {
    expect(
      sentence({
        kind: "automation.action_removed",
        action: "create_todo",
        description_template: "Review {{card}}",
        due_kind: "today_plus",
        due_days: 7,
      }),
    ).toBe(
      "Removed the action “Create a to-do” (Description: Review {{card}}; Due date: today plus a number of days; Days after today: 7)",
    );
    expect(sentence({ kind: "automation.action_removed", action: "update_risk" })).toBe(
      "Removed the action “Update the risk”",
    );
  });

  it("words a changed action with only the arguments that changed", () => {
    expect(
      sentence({
        kind: "automation.action_changed",
        action: "set_field",
        old_value: ["Draft"],
        new_value: ["Active"],
      }),
    ).toBe("Changed the action “Set a field”: Value: Draft → Active");
    expect(
      sentence({
        kind: "automation.action_changed",
        action: "create_risk",
        old_category: "security",
        new_category: "compliance",
        new_owner_kind: "actor",
      }),
    ).toBe(
      "Changed the action “Raise a risk”: Category: Security → Compliance; Owner: — → the person who made the change",
    );
    expect(sentence({ kind: "automation.action_changed", action: "stop" })).toBe(
      "Changed the action “Stop”",
    );
  });

  it("lists the new order of the actions as action names", () => {
    expect(
      sentence({
        kind: "automation.actions_reordered",
        order: ["create_todo", "set_field", "stop"],
      }),
    ).toBe("Reordered the actions: Create a to-do, Set a field, Stop");
  });

  it("words an option change with the option's own name", () => {
    expect(
      sentence({
        kind: "automation.option_changed",
        option: "once_per_subject",
        old: true,
        new: false,
      }),
    ).toBe(`Changed the option “Act once per card” from ${YES} to ${NO}`);
    expect(
      sentence({ kind: "automation.option_changed", option: "reconcile", old: true, new: false }),
    ).toBe(`Changed the option “Check again every night” from ${YES} to ${NO}`);
  });

  it("leaves the arguments of another feature's item exactly as they were", () => {
    expect(sentence({ kind: "image.replaced", image: "on" })).toBe("on replaced");
    expect(sentence({ kind: "image.replaced", image: "is_not" })).toBe("is_not replaced");
  });
});

describe("Automations words in the Security & admin log", () => {
  const WORDS: Record<string, string[]> = {
    trigger: [
      "card.created",
      "card.updated",
      "card.archived",
      "card.restored",
      "relation.created",
      "relation.deleted",
      "todo.completed",
      "schedule",
    ],
    operator: [
      "is", "is_not", "contains", "not_contains", "starts_with", "is_empty", "is_not_empty",
      "eq", "ne", "gt", "gte", "lt", "lte", "between", "is_true", "is_false", "before", "after",
      "on", "within_next_days", "within_past_days", "more_than_days_ago", "more_than_days_ahead",
      "is_one_of", "is_not_one_of", "contains_any", "contains_all", "contains_none", "has_any",
      "has_all", "has_none", "has_anyone", "has_nobody", "has_user", "not_has_user", "count_gte",
      "count_lte", "count_eq", "changed", "changed_from", "changed_to", "increased_above",
      "decreased_below", "crossed_above", "crossed_below", "entered_phase", "left_phase",
    ],
    group: ["all", "any"],
    state: [
      "plan", "phaseIn", "active", "phaseOut", "endOfLife", "DRAFT", "APPROVED", "BROKEN",
      "REJECTED", "eol", "approaching", "supported", "unknown", "api", "manual", "custom",
    ],
    mode: ["replace", "add", "remove", "prefix", "suffix", "append", "prepend"],
    category: [
      "security", "compliance", "operational", "technology", "financial", "reputational", "strategic",
    ],
    level: ["very_high", "high", "medium", "low", "critical"],
    dateKind: ["today", "today_plus", "fixed"],
    personKind: ["user", "role_holder", "actor", "parent_role_holder"],
    cardKind: ["card", "subject", "parent", "related", "trigger_card"],
    option: ["once_per_subject", "reconcile"],
  };

  it("has a word for every code the backend writes, in the group of its argument", () => {
    for (const [group, codes] of Object.entries(WORDS)) {
      for (const code of codes) {
        const key = `securityLog.automation.${group}.${code.replace(/[^A-Za-z0-9]/g, "_")}`;
        expect(typeof labels[key] === "string" && labels[key].trim().length > 0, key).toBe(true);
      }
    }
  });

  it("has a word for every action kind and a label for every argument", () => {
    const actions = [
      "set_field", "clear_field", "set_lifecycle_date", "set_subtype", "set_parent", "set_name",
      "set_description", "set_tags", "create_related_card", "link_relation", "archive_card",
      "assign_stakeholder", "remove_stakeholder", "create_todo", "create_risk", "update_risk",
      "create_decision", "stop",
    ];
    for (const a of actions) {
      expect(labels[`securityLog.automation.action.${a}`], a).toBeTruthy();
    }
    const args = [
      "field", "value", "phase", "date", "due", "target", "assignee", "owner", "subtype",
      "template", "mode", "tags", "card_type", "relation_type", "name_template",
      "description_template", "role", "confirm", "cascade_children", "title_template",
      "context_template", "source_ref_template", "category", "probability", "impact", "days",
      "user", "card", "relation", "role_held", "fixed",
    ];
    for (const a of args) {
      expect(labels[`securityLog.automation.arg.${a}`], a).toBeTruthy();
    }
  });

  it("names every key an Automations entry changes or carries", () => {
    const fields: Record<string, string> = {
      name: "Name",
      description: "Description",
      card_type: "Card type",
      fallback_user: "Fallback person",
      max_cards_per_scan: "Most cards a scan reads",
      cards: "Cards",
      again: "Include cards it already acted on",
    };
    for (const [key, label] of Object.entries(fields)) {
      expect(t(`securityLog.fields.${key}`), key).toBe(label);
    }
    expect(t("securityLog.targetTypes.automation")).toBe("Automation rule");
  });

  it("labels every action the Automations routes record", () => {
    const names: Record<string, string> = {
      created: "Automation rule created",
      updated: "Automation rule updated",
      enabled: "Automation rule turned on",
      disabled: "Automation rule paused",
      deleted: "Automation rule deleted",
      holds_cleared: "Automation rule allowed to act again",
      run_started: "Automation rule run started",
      settings_changed: "Automations settings changed",
    };
    for (const [verb, label] of Object.entries(names)) {
      expect(t(actionLabelKey(`admin.automation.${verb}`)), verb).toBe(label);
    }
  });
});

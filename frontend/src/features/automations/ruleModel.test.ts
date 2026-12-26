import { describe, it, expect } from "vitest";
import type { AutomationRule, AutomationRuleDraft } from "@/types";
import {
  clearForTypeChange,
  clientProblems,
  draftFromRule,
  emptyDraft,
  operatorsFor,
  toPayload,
  valueKind,
} from "./ruleModel";
import { vocabularyFixture as vocab } from "./vocabularyFixture";

describe("operatorsFor", () => {
  it("lists the operators of the field's type", () => {
    expect(operatorsFor(vocab, "data_quality")).toEqual(vocab.operators.number);
  });
  it("lists the change operators of the field a change row watches", () => {
    expect(operatorsFor(vocab, "change.data_quality")).toEqual(vocab.change_operators.number);
  });
  it("lists none for a field the vocabulary does not know", () => {
    expect(operatorsFor(vocab, "nope")).toEqual([]);
    expect(operatorsFor(vocab, "")).toEqual([]);
  });
});

const valid = (over: Partial<AutomationRuleDraft> = {}): AutomationRuleDraft => ({
  ...emptyDraft("Application"),
  name: "Keep quality up",
  actions: [{ kind: "stop" }],
  ...over,
});
const codes = (d: AutomationRuleDraft) => clientProblems(d, vocab).map((p) => [p.code, p.path]);
const DRAFT_KEYS = [
  "actions",
  "conditions",
  "description",
  "enabled",
  "name",
  "options",
  "subject_type",
  "trigger",
];

describe("emptyDraft", () => {
  it("starts paused on card.updated with the card options", () => {
    expect(emptyDraft("Application")).toMatchObject({
      subject_type: "Application",
      trigger: { kind: "card.updated" },
      conditions: { mode: "all", members: [] },
      actions: [],
      options: { once_per_subject: true, reconcile: true },
      enabled: false,
    });
  });
  it("has no chained option", () => {
    expect(emptyDraft().options).not.toHaveProperty("chained");
  });
});

describe("draftFromRule / toPayload", () => {
  const rule = {
    ...valid(),
    id: "r1",
    template_key: null,
    last_run_at: null,
    last_outcome: null,
    problems: [{ code: "x", path: "", params: {} }],
    warnings: [],
    created_at: "a",
    updated_at: "b",
    options: { once_per_subject: true, reconcile: false, chained: true },
  } as unknown as AutomationRule;

  it("draftFromRule drops what the server adds and a stored chained key", () => {
    const d = draftFromRule(rule);
    expect(Object.keys(d).sort()).toEqual(DRAFT_KEYS);
    expect(d.options).toEqual({ once_per_subject: true, reconcile: false });
  });
  it("draftFromRule copies, never shares, the nested values", () => {
    const d = draftFromRule(rule);
    d.actions.push({ kind: "stop" });
    expect(rule.actions).toHaveLength(1);
  });
  it("toPayload sends the eight keys with a trimmed name", () => {
    const p = toPayload(valid({ name: "  Hi  " }));
    expect(Object.keys(p).sort()).toEqual(DRAFT_KEYS);
    expect(p.name).toBe("Hi");
  });
});

describe("clearForTypeChange", () => {
  const held = valid({
    description: "why",
    subject_type: "ITComponent",
    trigger: { kind: "schedule", cron: "0 6 * * 1" },
    conditions: { mode: "any", members: [{ field: "name", op: "is", value: "x" }] },
    options: { once_per_subject: false, reconcile: false },
    enabled: true,
  });
  it("clears the conditions and actions and nothing else", () => {
    expect(clearForTypeChange(held)).toEqual({
      ...held,
      conditions: { mode: "all", members: [] },
      actions: [],
    });
  });
  it("keeps the trigger but drops the relation type that belonged to the old card type", () => {
    const out = clearForTypeChange({ ...held, trigger: { kind: "relation.created", relation_type: "uses" } });
    expect(out.trigger).toEqual({ kind: "relation.created" });
    expect(clearForTypeChange(held).trigger).toEqual({ kind: "schedule", cron: "0 6 * * 1" });
  });
});

describe("clientProblems", () => {
  const rows = (...members: AutomationRuleDraft["conditions"]["members"]) =>
    valid({ conditions: { mode: "all", members } });

  it("accepts a complete rule", () => {
    expect(codes(valid())).toEqual([]);
  });
  it("asks for a name and an action", () => {
    expect(codes(valid({ name: " ", actions: [] }))).toEqual([
      ["name_required", "name"],
      ["actions_required", "actions"],
    ]);
  });
  it("limits the name length, counting the trimmed name the payload sends", () => {
    expect(codes(valid({ name: "x".repeat(201) }))).toEqual([["name_too_long", "name"]]);
    expect(codes(valid({ name: `  ${"x".repeat(200)}  ` }))).toEqual([]);
  });
  it("asks for a schedule on a schedule trigger", () => {
    expect(codes(valid({ trigger: { kind: "schedule", cron: " " } }))).toEqual([
      ["cron_required", "trigger.cron"],
    ]);
  });
  it("flags an empty value, an unknown field and a wrong operator by path", () => {
    const d = rows(
      { field: "name", op: "contains", value: "" },
      { field: "nope", op: "is", value: "x" },
      { field: "name", op: "gt", value: 1 },
      { field: "", op: "", value: null },
    );
    expect(codes(d)).toEqual([
      ["condition_value_required", "conditions.members[0].value"],
      ["condition_field_unknown", "conditions.members[1].field"],
      ["condition_operator_invalid", "conditions.members[2].op"],
      ["condition_field_unknown", "conditions.members[3].field"],
    ]);
  });
  it("does not ask for a value on an operator that takes none", () => {
    expect(codes(rows({ field: "name", op: "is_empty", value: null }))).toEqual([]);
  });
  it("needs two numbers for between and a list for is_one_of", () => {
    const d = rows(
      { field: "data_quality", op: "between", value: [1, ""] },
      { field: "lifecycle.phase", op: "is_one_of", value: [] },
    );
    expect(codes(d)).toEqual([
      ["condition_value_required", "conditions.members[0].value"],
      ["condition_value_required", "conditions.members[1].value"],
    ]);
  });
  it("holds between to the server's rule: real numbers, never numeric strings or booleans", () => {
    const between = (value: unknown) => codes(rows({ field: "data_quality", op: "between", value }));
    expect(between(["1", "2"])).toEqual([["condition_value_required", "conditions.members[0].value"]]);
    expect(between([true, false])).toEqual([["condition_value_required", "conditions.members[0].value"]]);
    expect(between([1, 2])).toEqual([]);
  });
  it("reads a change row's operators from the field it watches", () => {
    expect(codes(rows({ field: "change.name", op: "changed", value: null }))).toEqual([]);
    expect(codes(rows({ field: "change.name", op: "increased_above", value: 1 }))).toEqual([
      ["condition_operator_invalid", "conditions.members[0].op"],
    ]);
  });
  it("walks a nested group and limits its depth and size", () => {
    const row = { field: "name", op: "is", value: "" };
    expect(codes(rows({ mode: "any", members: [row] }))).toEqual([
      ["condition_value_required", "conditions.members[0].members[0].value"],
    ]);
    const deep = rows({
      mode: "any",
      members: [{ mode: "any", members: [{ mode: "any", members: [] }] }],
    });
    expect(codes(deep)).toEqual([["group_too_deep", "conditions.members[0].members[0]"]]);
    const many = rows(...Array.from({ length: 51 }, () => ({ field: "name", op: "is_empty", value: null })));
    expect(codes(many)).toEqual([["too_many_members", "conditions"]]);
  });
  it("flags a missing required action parameter by path", () => {
    const d = valid({
      actions: [{ kind: "stop" }, { kind: "set_field", field: "" }, { kind: "set_field", field: "name", value: "" }],
    });
    // set_field requires both its field and its value, as the server's vocabulary says.
    expect(codes(d)).toEqual([
      ["action_param_required", "actions[1].field"],
      ["action_param_required", "actions[1].value"],
      ["action_param_required", "actions[2].value"],
    ]);
  });
  it("reports a stored action the caller cannot author, before Save, as the server would", () => {
    const limited = { ...vocab, actions: vocab.actions.filter((a) => a.kind !== "assign_stakeholder") };
    const of = (kind: string) =>
      clientProblems(valid({ actions: [{ kind, role: "owner", assignee: { kind: "actor" } }] }), limited).map((p) => [p.code, p.path]);
    expect(of("assign_stakeholder")).toEqual([["role_permission_required", "actions[0].kind"]]);
    expect(of("inherit_lifecycle")).toEqual([["not_available", "actions[0].kind"]]);
    expect(of("stop")).toEqual([]);
  });
  it("asks for the date of a fixed date, as the server does", () => {
    const todo = (due: unknown) =>
      codes(valid({ actions: [{ kind: "create_todo", description_template: "x", assignee: { kind: "actor" }, due }] }));
    expect(todo({ kind: "fixed", date: "" })).toEqual([["action_param_required", "actions[0].due"]]);
    expect(todo({ kind: "fixed", date: "2027-01-01" })).toEqual([]);
    expect(todo({ kind: "today_plus", days: 3 })).toEqual([]);
  });
  it("asks for the explicit confirmation of an archive action, as the server does", () => {
    const archive = (confirm: unknown) =>
      codes(valid({ actions: [{ kind: "archive_card", confirm, cascade_children: false }] }));
    expect(archive(false)).toEqual([["archive_confirm_required", "actions[0].confirm"]]);
    expect(archive("true")).toEqual([["archive_confirm_required", "actions[0].confirm"]]);
    expect(archive(true)).toEqual([]);
  });
  it("limits the number of actions and the template length", () => {
    const many = valid({ actions: Array.from({ length: 26 }, () => ({ kind: "stop" })) });
    expect(codes(many)).toEqual([["too_many_actions", "actions"]]);
    const long = valid({
      actions: [{ kind: "create_todo", description_template: "x".repeat(4001), assignee: { kind: "actor" } }],
    });
    expect(codes(long)).toEqual([["template_too_long", "actions[0].description_template"]]);
  });
  it("reads which operators take a range, a user or a phase from the vocabulary", () => {
    const custom = {
      ...vocab,
      range_value_ops: ["gt"],
      user_value_ops: ["is_empty_x"],
      phase_value_ops: ["is"],
    };
    const gt = rows({ field: "data_quality", op: "gt", value: 5 });
    expect(clientProblems(gt, custom).map((p) => p.code)).toEqual(["condition_value_required"]);
    expect(codes(gt)).toEqual([]);
    expect(valueKind(custom, "name", "is")).toBe("phase");
    expect(valueKind(vocab, "stakeholders.owner", "has_user")).toBe("user");
    expect(valueKind(custom, "stakeholders.owner", "has_user")).toBe("text");
    expect(valueKind(vocab, "lifecycle.phase", "is")).toBe("phase");
    expect(valueKind(vocab, "name", "is")).toBe("text");
    expect(valueKind(vocab, "attributes.criticality", "is")).toBe("option");
    expect(valueKind(vocab, "attributes.criticality", "is_one_of")).toBe("options");
  });
  it("refuses an int operator's value that is not a whole number from 0", () => {
    const row = (value: unknown) => rows({ field: "lifecycle.plan", op: "within_next_days", value });
    for (const bad of ["abc", -1, 1.5, "2.5", NaN, "7", "  ", true]) {
      expect(codes(row(bad))).toEqual([["condition_value_required", "conditions.members[0].value"]]);
    }
    for (const ok of [0, 3]) expect(codes(row(ok))).toEqual([]);
  });
  it("only checks what needs no vocabulary while it has not loaded", () => {
    const d = rows({ field: "name", op: "is", value: "x" });
    expect(clientProblems(d, null)).toEqual([]);
    expect(clientProblems(valid({ name: "" }), null).map((p) => p.code)).toEqual(["name_required"]);
  });
});

describe("clientProblems without a card type", () => {
  it("asks for the card type on the field that holds it", () => {
    expect(codes(valid({ subject_type: "" }))).toContainEqual(["card_type_unknown", "subject_type"]);
  });
  it("does not once a type is chosen", () => {
    expect(codes(valid()).map(([code]) => code)).not.toContain("card_type_unknown");
  });
});

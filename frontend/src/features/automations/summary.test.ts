import { describe, it, expect } from "vitest";
import en from "@/i18n/locales/en/automations.json";
import type { AutomationRuleDraft } from "@/types";
import { emptyDraft } from "./ruleModel";
import { summarize, type SummaryLabels } from "./summary";
import { vocabularyFixture } from "./vocabularyFixture";

const table = en as Record<string, string>;
const t = (key: string, values: Record<string, string | number> = {}) =>
  (table[key] ?? `?${key}`).replace(/\{\{(\w+)\}\}/g, (_m, k: string) => String(values[k] ?? `{{${k}}}`));

const labels = (over: Partial<SummaryLabels> = {}): SummaryLabels => ({
  t,
  vocabulary: vocabularyFixture,
  typeNames: { Application: "Application" },
  fieldNames: { name: "Name", data_quality: "Data quality", "attributes.criticality": "Business criticality" },
  optionNames: { "attributes.criticality": { high: "Mission critical" } },
  roleNames: { owner: "Owner" },
  relationNames: { uses: "uses" },
  tagNames: {},
  userNames: { u1: "Ada Lovelace" },
  cardNames: { c1: "Billing" },
  subtypeNames: {},
  ...over,
});

const draft = (over: Partial<AutomationRuleDraft> = {}): AutomationRuleDraft => ({
  ...emptyDraft("Application"),
  ...over,
});
const conds = (...members: AutomationRuleDraft["conditions"]["members"]) =>
  draft({ conditions: { mode: "all", members } });

describe("summarize", () => {
  it("reads when, if and then", () => {
    const d = draft({
      conditions: { mode: "all", members: [{ field: "data_quality", op: "lt", value: 50 }] },
      actions: [
        { kind: "create_todo", description_template: "Fix it", assignee: { kind: "role_holder", role: "owner" } },
      ],
    });
    expect(summarize(d, labels())).toBe(
      "When a card of type Application is updated, if Data quality is less than «50», then create a to-do for the Owner: «Fix it».",
    );
  });
  it("uses the field label, not the path", () => {
    const s = summarize(conds({ field: "attributes.criticality", op: "is", value: "high" }), labels());
    expect(s).toContain("Business criticality");
    expect(s).toContain("«Mission critical»");
    expect(s).not.toContain("attributes.criticality");
  });
  it("never prints a raw field path for an unlabelled field", () => {
    const s = summarize(conds({ field: "attributes.secret", op: "is_empty", value: null }), labels());
    expect(s).not.toContain("attributes.secret");
  });
  it("says the rule applies in every case when there are no conditions", () => {
    expect(summarize(draft({ actions: [{ kind: "stop" }] }), labels())).toBe(
      "When a card of type Application is updated, in every case, then stop here.",
    );
  });
  it("says there is nothing to do yet without actions", () => {
    expect(summarize(draft(), labels())).toContain("then do nothing yet");
  });
  it("joins members with and / or and parenthesises a nested group", () => {
    const row = (v: string) => ({ field: "name", op: "is", value: v });
    const d = draft({
      conditions: { mode: "any", members: [row("a"), { mode: "all", members: [row("b"), row("c")] }] },
    });
    expect(summarize(d, labels())).toContain("Name is «a» or (Name is «b» and Name is «c»)");
  });
  it("shows a missing value as an ellipsis", () => {
    expect(summarize(conds({ field: "name", op: "is", value: "" }), labels())).toContain("Name is …");
  });
  it("phrases a schedule and a relation trigger", () => {
    expect(summarize(draft({ trigger: { kind: "schedule", cron: "0 6 * * 1" } }), labels())).toMatch(
      /^On schedule «0 6 \* \* 1», for every card of type Application, /,
    );
    const rel = summarize(draft({ trigger: { kind: "relation.created", relation_type: "uses" } }), labels());
    expect(rel).toMatch(/^When a relation \(uses\) is added to a card of type Application, /);
    expect(summarize(draft({ trigger: { kind: "relation.created" } }), labels())).toContain("(any)");
  });
  it("names people and cards through the label maps", () => {
    const d = draft({
      actions: [
        { kind: "assign_stakeholder", role: "owner", assignee: { kind: "user", user_id: "u1" } },
        { kind: "set_parent", target: { kind: "card", card_id: "c1" } },
        { kind: "link_relation", relation_type: "uses", target: { kind: "related", relation_type: "uses" } },
      ],
    });
    const s = summarize(d, labels());
    expect(s).toContain("make «Ada Lovelace» the Owner");
    expect(s).toContain("set the parent to «Billing»");
    expect(s).toContain("add the relation «uses» to the card related through «uses»");
  });
  it("renders each phase, range and day count", () => {
    const d = draft({
      conditions: {
        mode: "all",
        members: [
          { field: "lifecycle.phase", op: "is_one_of", value: ["active", "endOfLife"] },
          { field: "data_quality", op: "between", value: [10, 20] },
        ],
      },
      actions: [{ kind: "set_lifecycle_date", phase: "endOfLife", date: { kind: "today_plus", days: 30 } }],
    });
    const s = summarize(d, labels());
    expect(s).toContain("«Active», «End of life»");
    expect(s).toContain("10 – 20");
    expect(s).toContain("set the End of life date to 30 days from today");
  });
  it("falls back to a neutral phrase for an action it does not know", () => {
    expect(summarize(draft({ actions: [{ kind: "teleport" }] }), labels())).toContain("do teleport");
  });
});

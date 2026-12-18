import { describe, it, expect } from "vitest";
import common from "@/i18n/locales/en/common.json";
import en from "@/i18n/locales/en/automations.json";
import type { AutomationRuleDraft } from "@/types";
import { emptyDraft } from "./ruleModel";
import { summarize, type SummaryLabels } from "./summary";
import { vocabularyFixture } from "./vocabularyFixture";

type Table = Record<string, string>;
const tables: Record<string, Table> = { automations: en as Table, common: common as Table };

/** A bound `t` over the English tables: namespaces, `count` plurals and `defaultValue`, like i18next. */
const makeT =
  (overrides: Table = {}) =>
  (key: string, values: Record<string, string | number> = {}) => {
    const [ns, k] = key.includes(":") ? key.split(":") : ["automations", key];
    const table = { ...tables[ns], ...(ns === "automations" ? overrides : {}) };
    const plural = values.count === undefined ? undefined : table[`${k}_${values.count === 1 ? "one" : "other"}`];
    const raw = plural ?? table[k] ?? (values.defaultValue as string | undefined) ?? `?${key}`;
    return raw.replace(/\{\{(\w+)\}\}/g, (_m, name: string) => String(values[name] ?? `{{${name}}}`));
  };

const labels = (over: Partial<SummaryLabels> = {}): SummaryLabels => ({
  t: makeT(),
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
    expect(s).toContain("«Active», «End of Life»");
    expect(s).toContain("10 – 20");
    expect(s).toContain("set the End of Life date to 30 days from today");
  });
  it("falls back to a neutral phrase that does not echo an unknown action kind", () => {
    const s = summarize(draft({ actions: [{ kind: "teleport" }] }), labels());
    expect(s).toContain("then do something");
    expect(s).not.toContain("teleport");
  });
  it("lets a translation move every part: order, quotes, separators", () => {
    const t = makeT({
      "sum.sentence": "{{then}} | {{when}} | {{condition}}",
      "sum.row": "{{value}} <- {{op}} <- {{field}}",
      "sum.quote": "“{{v}}”",
      "sum.range": "{{to}}..{{from}}",
      "sum.group": "[{{inner}}]",
      "sum.or": "{{b}} ou {{a}}",
      "sum.actions": "{{a}} / {{b}}",
    });
    const d = draft({
      conditions: {
        mode: "any",
        members: [
          { field: "name", op: "is", value: "a" },
          { mode: "all", members: [{ field: "data_quality", op: "between", value: [10, 20] }] },
        ],
      },
      actions: [{ kind: "stop" }, { kind: "archive_card" }],
    });
    expect(summarize(d, labels({ t }))).toBe(
      "then stop here / archive the card | When a card of type Application is updated | " +
        "if [20..10 <- is between <- Data quality] ou “a” <- is <- Name",
    );
  });
  it("says 1 day, not 1 days, and passes the count to the translation", () => {
    const seen: unknown[] = [];
    const base = makeT();
    const t = (key: string, values?: Record<string, string | number>) => {
      if (key.startsWith("sum.days") || key.startsWith("sum.date.today_plus")) seen.push(values?.count);
      return base(key, values);
    };
    const days = (n: number) =>
      summarize(conds({ field: "data_quality", op: "within_next_days", value: n }), labels({ t }));
    expect(days(1)).toContain("1 day,");
    expect(days(2)).toContain("2 days,");
    const when = (n: number) =>
      summarize(
        draft({ actions: [{ kind: "set_lifecycle_date", phase: "active", date: { kind: "today_plus", days: n } }] }),
        labels({ t }),
      );
    expect(when(1)).toContain("1 day from today");
    expect(when(0)).toContain("0 days from today");
    expect(seen).toEqual([1, 2, 1, 0]);
  });
  it("shows the missing text, never an id or a key, for what it cannot name", () => {
    const d = draft({
      conditions: {
        mode: "all",
        members: [
          { field: "attributes.criticality", op: "is", value: "secret-option" },
          { field: "name", op: "is_nonsense", value: null },
        ],
      },
      actions: [
        { kind: "assign_stakeholder", role: "ghost-role", assignee: { kind: "user", user_id: "uuid-of-user" } },
        { kind: "set_parent", target: { kind: "card", card_id: "uuid-of-hidden-card" } },
        { kind: "set_tags", tag_ids: ["uuid-of-tag"], mode: "add" },
        { kind: "set_tags", tag_ids: ["x"], mode: "weird" },
        { kind: "set_lifecycle_date", phase: "teleport", date: { kind: "today" } },
        { kind: "set_parent", target: { kind: "nonsense" } },
      ],
    });
    const s = summarize(d, labels({ userNames: {}, cardNames: {}, optionNames: {} }));
    for (const leak of ["secret-option", "is_nonsense", "ghost-role", "uuid-", "weird", "teleport", "nonsense"]) {
      expect(s).not.toContain(leak);
    }
    expect(s).toContain("make «…» the …");
    expect(s).toContain("set the parent to «…»");
  });
  it("copes with an empty nested group", () => {
    const d = draft({ conditions: { mode: "all", members: [{ mode: "any", members: [] }] } });
    expect(summarize(d, labels())).toContain("if ()");
  });
});

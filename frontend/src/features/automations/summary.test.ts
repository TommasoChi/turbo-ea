import { describe, it, expect } from "vitest";
import common from "@/i18n/locales/en/common.json";
import en from "@/i18n/locales/en/automations.json";
import type { AutomationRuleDraft, AutomationVocabulary } from "@/types";
import { emptyDraft } from "./ruleModel";
import { summarize as summarizeIn, type SummaryLabels } from "./summary";
import { vocabularyFixture } from "./vocabularyFixture";

const summarize = (d: AutomationRuleDraft, l: SummaryLabels, locale = "en") => summarizeIn(d, l, locale);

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
      /^Every Monday at 6:00 AM UTC, for every card of type Application, /,
    );
    const rel = summarize(draft({ trigger: { kind: "relation.created", relation_type: "uses" } }), labels());
    expect(rel).toMatch(/^When a relation \(uses\) is added to a card of type Application, /);
    expect(summarize(draft({ trigger: { kind: "relation.created" } }), labels())).toMatch(
      /^When any relation is added to a card of type Application, /,
    );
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
    expect(s).toContain("is between 10 and 20");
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
  it("skips an empty nested group: it adds nothing to the sentence", () => {
    const row = { field: "name", op: "is", value: "a" };
    const d = draft({ conditions: { mode: "all", members: [row, { mode: "any", members: [] }] } });
    expect(summarize(d, labels())).toContain("if Name is «a», then");
    const only = draft({ conditions: { mode: "all", members: [{ mode: "any", members: [] }] } });
    expect(summarize(only, labels())).toContain("in every case");
  });
  it("renders a count operator as a bare number, never as days", () => {
    const s = summarize(conds({ field: "data_quality", op: "count_gte", value: 3 }), labels());
    expect(s).toContain("Data quality has at least 3, ");
    expect(s).not.toContain("day");
  });
  it("puts the value inside a day operator, so it reads naturally", () => {
    const row = (op: string) => summarize(conds({ field: "data_quality", op, value: 3 }), labels());
    expect(row("more_than_days_ago")).toContain("was more than 3 days ago");
    expect(row("more_than_days_ahead")).toContain("is more than 3 days ahead");
    expect(row("within_next_days")).toContain("is within the next 3 days");
  });
  it("shows an unreadable day count as the missing text, never NaN", () => {
    const s = summarize(conds({ field: "data_quality", op: "within_next_days", value: "abc" }), labels());
    expect(s).not.toContain("NaN");
    expect(s).toContain("is within the next …");
  });
  it("shows a condition value as the missing text while the vocabulary is absent: never an id", () => {
    const id = "33333333-cccc-4ccc-8ccc-333333333333";
    for (const vocabulary of [null, undefined]) {
      const s = summarize(conds({ field: "parent_id", op: "is", value: id }), labels({ vocabulary }));
      expect(s).not.toContain(id);
      expect(s).toContain("is …");
    }
  });
  it("renders set_field values by the field's kind: no option key, card id or user id", () => {
    const vocabulary: AutomationVocabulary = {
      ...vocabularyFixture,
      fields: [...vocabularyFixture.fields, { path: "parent_id", type: "card", group: "card", source: "builtin" }],
    };
    const set = (field: string, value: unknown) =>
      summarize(draft({ actions: [{ kind: "set_field", field, value }] }), labels({ vocabulary, cardNames: { c1: "Billing" } }));
    const unknownOption = set("attributes.criticality", "secret-key");
    expect(unknownOption).not.toContain("secret-key");
    expect(unknownOption).toContain("to «…»");
    expect(set("attributes.criticality", "high")).toContain("to «Mission critical»");
    expect(set("parent_id", "uuid-of-card")).not.toContain("uuid-");
    expect(set("parent_id", "c1")).toContain("to «Billing»");
    expect(set("name", "Hello")).toContain("to «Hello»");
  });
  it("describes a schedule the form can show in words, in the locale's own formats", () => {
    const at = (cron: string, locale = "en") =>
      summarize(draft({ trigger: { kind: "schedule", cron } }), labels(), locale);
    expect(at("0 6 * * *")).toMatch(/^Every day at 6:00 AM UTC, for every card of type Application/);
    expect(at("30 6 * * 1")).toMatch(/^Every Monday at 6:30 AM UTC, /);
    expect(at("30 6 * * 1", "de")).toContain("Montag");
    expect(at("0 6 15 * *")).toMatch(/^On day 15 of every month at 6:00 AM UTC, /);
    expect(at("0 6 15 1,4,7,10 *")).toMatch(/^On day 15 of every quarter at 6:00 AM UTC, /);
    expect(at("15 * * * *")).toMatch(/^Every hour at minute 15, /);
  });
  it("keeps the raw expression for a schedule the form cannot show", () => {
    const s = summarize(draft({ trigger: { kind: "schedule", cron: "*/5 * * * *" } }), labels());
    expect(s).toMatch(/^On schedule «\*\/5 \* \* \* \*», for every card of type Application, /);
  });
  it("formats a fixed date for the locale and shows the missing text for an unreadable one", () => {
    const on = (date: string, locale = "en") =>
      summarize(
        draft({ actions: [{ kind: "set_lifecycle_date", phase: "active", date: { kind: "date", date } }] }),
        labels(),
        locale,
      );
    expect(on("2026-12-18")).toContain("Dec 18, 2026");
    expect(on("2026-12-18", "de")).toContain("18.12.2026");
    expect(on("not a date")).toContain("date to …");
  });
});

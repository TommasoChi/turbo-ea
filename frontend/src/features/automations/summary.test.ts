import { describe, it, expect } from "vitest";
import { fixtureLabels } from "./formEnvFixture";
import common from "@/i18n/locales/en/common.json";
import en from "@/i18n/locales/en/automations.json";
import type { AutomationRuleDraft, AutomationVocabulary } from "@/types";
import { emptyDraft } from "./ruleModel";
import { summarize as summarizeIn, summarizeAction, type SummaryLabels } from "./summary";
import { surveyVocabularyFixture, vocabularyFixture } from "./vocabularyFixture";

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
  fieldNames: {
    name: "Name",
    data_quality: "Data quality",
    "attributes.criticality": "Business criticality",
    "attributes.active": "Active",
    "attributes.launched": "Launch date",
    "relations.uses": "uses",
    parent_id: "Parent",
  },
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
  it("words a hidden card in a condition as a neutral phrase, alone or among others", () => {
    const vocabulary: AutomationVocabulary = {
      ...vocabularyFixture,
      fields: [...vocabularyFixture.fields, { path: "parent_id", type: "card", group: "card", source: "builtin" }],
    };
    const l = labels({ vocabulary });
    expect(summarize(conds({ field: "parent_id", op: "is", value: "hidden:t1" }), l)).toContain(
      "Parent is «A card you cannot see»",
    );
    expect(summarize(conds({ field: "parent_id", op: "is_one_of", value: ["c1", "hidden:t2"] }), l)).toContain(
      "«Billing», «A card you cannot see»",
    );
    expect(summarize(conds({ field: "parent_id", op: "is", value: "hidden:t1" }), l)).not.toContain("t1");
  });

  it("words an action's hidden card reference as the same neutral phrase", () => {
    const d = draft({ actions: [{ kind: "set_parent", target: { kind: "card", hidden: "tok9" } }] });
    const s = summarize(d, labels());
    expect(s).toContain("set the parent to «A card you cannot see»");
    expect(s).not.toContain("tok9");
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
      summarize(conds({ field: "attributes.launched", op: "within_next_days", value: n }), labels({ t }));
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
  it("skips an empty nested group under an all parent: it adds nothing", () => {
    const row = { field: "name", op: "is", value: "a" };
    const d = draft({ conditions: { mode: "all", members: [row, { mode: "any", members: [] }] } });
    expect(summarize(d, labels())).toContain("if Name is «a», then");
    const only = draft({ conditions: { mode: "all", members: [{ mode: "any", members: [] }] } });
    expect(summarize(only, labels())).toContain("in every case");
  });
  it("reads an any group holding an empty group as always true, because it matches every card", () => {
    const row = { field: "name", op: "is", value: "a" };
    const d = draft({ conditions: { mode: "any", members: [row, { mode: "all", members: [] }] } });
    const s = summarize(d, labels());
    expect(s).toContain("in every case");
    expect(s).not.toContain("Name is");
    const deep = draft({
      conditions: { mode: "all", members: [row, { mode: "any", members: [row, { mode: "all", members: [] }] }] },
    });
    expect(summarize(deep, labels())).toContain("if Name is «a», then");
  });
  it("renders a count operator as a bare number, never as days", () => {
    const s = summarize(conds({ field: "relations.uses", op: "count_gte", value: 3 }), labels());
    expect(s).toContain("at least 3 «uses» relations");
    expect(s).not.toContain("day");
  });
  it("puts the value inside a day operator, so it reads naturally", () => {
    const row = (op: string) => summarize(conds({ field: "attributes.launched", op, value: 3 }), labels());
    expect(row("more_than_days_ago")).toContain("was more than 3 days ago");
    expect(row("more_than_days_ahead")).toContain("is more than 3 days ahead");
    expect(row("within_next_days")).toContain("is within the next 3 days");
  });
  it("shows an unreadable day count as the missing text, never NaN", () => {
    for (const value of ["abc", "3"]) {
      const s = summarize(conds({ field: "attributes.launched", op: "within_next_days", value }), labels());
      expect(s).not.toContain("NaN");
      expect(s).toContain("is within the next …");
    }
  });
  it("states no field, operator or value reading while the vocabulary is absent", () => {
    const id = "33333333-cccc-4ccc-8ccc-333333333333";
    const rowsAbsent = conds(
      { field: "parent_id", op: "is", value: id },
      { field: "name", op: "is_empty", value: null },
      { field: "attributes.launched", op: "more_than_days_ago", value: 3 },
    );
    for (const vocabulary of [null, undefined]) {
      const s = summarize(rowsAbsent, labels({ vocabulary }));
      expect(s).not.toContain(id);
      expect(s).not.toContain("is empty");
      expect(s).not.toContain("Name");
      expect(s).not.toContain("ago");
      expect(s).toContain("if … and … and …, then");
    }
  });
  it("renders set_field and clear_field by the server's bare attribute key: names, never option keys", () => {
    const set = (field: string, value: unknown) =>
      summarize(draft({ actions: [{ kind: "set_field", field, value }] }), labels());
    expect(set("criticality", "high")).toContain("set Business criticality to «Mission critical»");
    const unknownOption = set("criticality", "secret-key");
    expect(unknownOption).not.toContain("secret-key");
    expect(unknownOption).toContain("to «…»");
    expect(set("criticality", "high")).not.toContain("a field");
    const cleared = summarize(draft({ actions: [{ kind: "clear_field", field: "criticality" }] }), labels());
    expect(cleared).toContain("clear Business criticality");
  });
  it("renders set_field boolean and date attributes in the user's words and locale", () => {
    const set = (field: string, value: unknown, locale = "en") =>
      summarize(draft({ actions: [{ kind: "set_field", field, value }] }), labels(), locale);
    expect(set("active", true)).toContain("set Active to «Yes»");
    expect(set("active", false)).toContain("set Active to «No»");
    expect(set("launched", "2026-12-18")).toContain("set Launch date to «Dec 18, 2026»");
    expect(set("launched", "2026-12-18", "de")).toContain("«18.12.2026»");
    expect(set("launched", "2026-02-30")).toContain("to «…»");
  });
  it("words a relative or fixed date value of set_field", () => {
    const set = (value: unknown) => summarize(draft({ actions: [{ kind: "set_field", field: "launched", value }] }), labels());
    expect(set({ kind: "today" })).toContain("set Launch date to today");
    expect(set({ kind: "today_plus", days: 30 })).toContain("set Launch date to 30 days from today");
    expect(set({ kind: "fixed", date: "2026-12-18" })).toContain("set Launch date to «Dec 18, 2026»");
    expect(set({ kind: "fixed", date: "" })).toContain("set Launch date to …");
  });
  it("words a relation row as a sentence about the relation", () => {
    const row = (op: string, value: unknown = null) =>
      summarize(conds({ field: "relations.uses", op, value }), labels());
    expect(row("has_any")).toContain("if the card has at least one «uses» relation, then");
    expect(row("has_none")).toContain("the card has no «uses» relation");
    expect(row("count_gte", 3)).toContain("the card has at least 3 «uses» relations");
    expect(row("count_gte", 1)).toContain("the card has at least 1 «uses» relation,");
  });
  it("reads a date condition row in the locale, and an unreadable value as the missing text", () => {
    const before = (value: unknown, locale = "en") =>
      summarize(conds({ field: "attributes.launched", op: "before", value }), labels(), locale);
    expect(before("2026-12-18")).toContain("Launch date is before «Dec 18, 2026»");
    expect(before("2026-12-18", "de")).toContain("«18.12.2026»");
    expect(before("12/18/2026")).toContain("Launch date is before «…»");
  });
  it("words an unnamed relation with its own phrase, never as «a field»", () => {
    const vocabulary: AutomationVocabulary = {
      ...vocabularyFixture,
      fields: [
        ...vocabularyFixture.fields,
        { path: "relations.gone", type: "relation", group: "relations", source: "relation", key: "gone" },
      ],
    };
    const row = (op: string, value: unknown = null) =>
      summarize(conds({ field: "relations.gone", op, value }), labels({ vocabulary }));
    for (const s of [row("has_any"), row("has_none"), row("count_gte", 3), row("count_eq", 1)]) {
      expect(s).not.toContain("a field");
      expect(s).toContain("no longer in the metamodel");
    }
    expect(row("has_any")).toContain("the card has at least one relation that is no longer in the metamodel");
    expect(row("count_lte", 2)).toContain("the card has at most 2 relations that are no longer in the metamodel");
  });
  it("reads a set_field number, multiselect and option-less select by what each is", () => {
    const vocabulary: AutomationVocabulary = {
      ...vocabularyFixture,
      fields: [
        ...vocabularyFixture.fields,
        { path: "attributes.score", type: "number", group: "attributes", source: "attribute", key: "score" },
        {
          path: "attributes.tools",
          type: "multiselect",
          group: "attributes",
          source: "attribute",
          key: "tools",
          options: [{ key: "git" }, { key: "ci" }],
        },
        { path: "attributes.bare", type: "select", group: "attributes", source: "attribute", key: "bare" },
      ],
    };
    const l = labels({
      vocabulary,
      fieldNames: { ...labels().fieldNames, "attributes.score": "Score", "attributes.tools": "Tools", "attributes.bare": "Bare" },
      optionNames: { "attributes.tools": { git: "Git", ci: "CI" } },
    });
    const set = (field: string, value: unknown) =>
      summarize(draft({ actions: [{ kind: "set_field", field, value }] }), l);
    expect(set("score", 7)).toContain("set Score to «7»");
    expect(set("tools", ["git", "ci"])).toContain("set Tools to «Git», «CI»");
    const unknown = set("tools", ["git", "secret-key"]);
    expect(unknown).toContain("«Git», «…»");
    expect(unknown).not.toContain("secret-key");
    const bare = set("bare", "raw-key");
    expect(bare).toContain("set Bare to …");
    expect(bare).not.toContain("raw-key");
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
    expect(on("1")).toContain("date to …");
    expect(on("2026-02-30")).toContain("date to …");
    expect(on("12/18/2026")).toContain("date to …");
  });
});

describe("summarizeAction", () => {
  it("words one action exactly as the whole sentence words it", () => {
    const action = { kind: "assign_stakeholder", role: "owner", assignee: { kind: "user", user_id: "u1" } };
    expect(summarizeAction(action, labels(), "en")).toBe("make «Ada Lovelace» the Owner");
    expect(summarize(draft({ actions: [action] }), labels())).toContain(summarizeAction(action, labels(), "en"));
  });
  it("words a kind it does not know as something done, never by its kind", () => {
    expect(summarizeAction({ kind: "inherit_lifecycle" }, labels(), "en")).toBe("do something");
  });
});

describe("the notify sentence", () => {
  it("names every recipient", () => {
    const l = fixtureLabels();
    const action = {
      kind: "notify",
      recipients: [{ kind: "role_holder", role: "owner" }, { kind: "user", user_id: "u1" }],
      title_template: "x",
    };
    expect(summarizeAction(action, l, "en")).toBe("notify the Owner and «Ada Lovelace»");
    expect(summarizeAction({ ...action, recipients: [] }, l, "en")).toBe("notify nobody");
  });
});

describe("summarize: surveys", () => {
  it("says who a scheduled rule sends one survey to", () => {
    const d = draft({ trigger: { kind: "schedule", cron: "0 8 * * 1" }, actions: [{ kind: "send_survey", roles: ["owner"] }] });
    expect(summarize(d, labels())).toBe(
      "Every Monday at 8:00 AM UTC, for every card of type Application, in every case, then send one survey to the Owner.",
    );
  });

  it("words a reminder rule about surveys", () => {
    const d = draft({
      subject_type: "__surveys__",
      trigger: { kind: "schedule", cron: "0 8 * * 1" },
      conditions: { mode: "all", members: [{ field: "completion", op: "lt", value: 100 }] },
      actions: [{ kind: "remind_survey" }],
    });
    const l = labels({ vocabulary: surveyVocabularyFixture, fieldNames: { completion: "completion" } });
    expect(summarize(d, l)).toBe(
      "Every Monday at 8:00 AM UTC, for each active survey, if completion is less than «100», then remind the people who have not answered.",
    );
  });
});

describe("summarizeAction: webhook", () => {
  const say = (url: unknown) => summarizeAction({ kind: "webhook", url }, labels(), "en");

  it("names the host only, never the port, the path or the query", () => {
    expect(say("https://hooks.example.com:8443/a/token?key=1")).toBe("call hooks.example.com");
    expect(say("https://hooks.example.com/…")).toBe("call hooks.example.com");
  });

  it.each(["", "not an address", "http://example.com/x", undefined])("reads %j as the missing text", (url) => {
    expect(say(url)).toBe(`call ${(en as Table)["sum.missing"]}`);
  });
});

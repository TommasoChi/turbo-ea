import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("@/api/client", () => import("@/test/apiMock").then((m) => m.apiClientModule()));
import i18n from "@/i18n";
import { invalidateUserOptions } from "@/components/UserMultiSelect";
import { mockApi } from "@/test/apiMock";
import type { AutomationRule, AutomationVocabulary, AutomationVocabularyField, CardType } from "@/types";
import { fieldNamesFor, useSentenceNames } from "./useSentenceNames";
import { vocabularyFixture } from "./vocabularyFixture";

const en = i18n.getFixedT("en", "automations");
const exists = (key: string) => i18n.exists(key, { ns: "automations", lng: "en" });
const GENERIC = en("sum.unknownField");

/** Every built-in path the backend emits (`CARD_FIELDS`, `LIFECYCLE_PHASES`, `EOL_FIELDS`). */
const BUILTIN: [string, string, AutomationVocabularyField["source"]][] = [
  ["name", "text", "builtin"],
  ["description", "text", "builtin"],
  ["alias", "text", "builtin"],
  ["reference", "text", "builtin"],
  ["subtype", "select", "builtin"],
  ["parent_id", "card", "builtin"],
  ["approval_status", "select", "builtin"],
  ["data_quality", "number", "builtin"],
  ["created_at", "date", "builtin"],
  ["updated_at", "date", "builtin"],
  ["lifecycle.phase", "phase", "builtin"],
  ["tags", "tags", "tag"],
  ...["plan", "phaseIn", "active", "phaseOut", "endOfLife"].map(
    (p): [string, string, AutomationVocabularyField["source"]] => [`lifecycle.${p}`, "date", "builtin"],
  ),
  ["eol.status", "select", "eol"],
  ["eol.date", "date", "eol"],
  ["eol.support_date", "date", "eol"],
  ["eol.source", "select", "eol"],
  ["eol.linked", "boolean", "eol"],
];
const keys = (...k: string[]) => k.map((key) => ({ key }));
const OPTIONS: Record<string, { key: string }[]> = {
  subtype: keys("web", "batch"),
  approval_status: keys("DRAFT", "APPROVED", "BROKEN", "REJECTED"),
  "eol.status": keys("eol", "approaching", "supported", "unknown"),
  "eol.source": keys("api", "manual", "custom"),
};

const vocabulary: AutomationVocabulary = {
  ...vocabularyFixture,
  fields: [
    ...BUILTIN.map(([path, type, source]) => ({
      path,
      type,
      source,
      group: "g",
      ...(OPTIONS[path] ? { options: OPTIONS[path] } : {}),
    })),
    { path: "attributes.hosting", type: "select", group: "attributes", source: "attribute", key: "hosting", options: keys("cloud") },
    { path: "stakeholders.owner", type: "stakeholder_role", group: "stakeholders", source: "stakeholder", key: "owner" },
    { path: "relations.uses", type: "relation", group: "relations", source: "relation", key: "uses" },
  ],
};

const type = {
  key: "Application",
  subtypes: [
    { key: "web", label: "Web application" },
    { key: "batch", label: "Batch job" },
  ],
  fields_schema: [
    { section: "Main", fields: [{ key: "hosting", label: "Hosting", type: "single_select", options: [{ key: "cloud", label: "Cloud" }] }] },
  ],
} as unknown as CardType;

const names = () =>
  fieldNamesFor({
    type,
    vocabulary,
    roleNames: { owner: "Owner" },
    relationNames: { uses: "uses" },
    label: { field: (e) => `<${e.label}>`, option: (e) => `<${e.label}>`, subtype: (e) => `<${e.label}>` },
    t: en as (key: string, values?: Record<string, string | number>) => string,
    exists,
  });

describe("fieldNamesFor, with the real English resources", () => {
  it("gives every field the backend can emit a real name, never the neutral phrase or a key", () => {
    const { fieldNames } = names();
    for (const { path } of vocabulary.fields) {
      expect(fieldNames[path], path).toBeTruthy();
      expect(fieldNames[path], path).not.toBe(GENERIC);
      expect(fieldNames[path], path).not.toMatch(/^(field|option)\./);
    }
  });

  it("names an attribute, a relation and a stakeholder role from the metamodel, by key", () => {
    const { fieldNames } = names();
    expect(fieldNames["attributes.hosting"]).toBe("<Hosting>");
    expect(fieldNames["relations.uses"]).toBe("uses");
    expect(fieldNames["stakeholders.owner"]).toBe("Owner");
  });

  it("names a lifecycle date after its phase", () => {
    expect(names().fieldNames["lifecycle.phaseIn"]).toBe("the Phase In date");
  });

  it("names every option of a built-in select and of an attribute", () => {
    const { optionNames } = names();
    expect(optionNames["attributes.hosting"]).toEqual({ cloud: "<Cloud>" });
    expect(optionNames.subtype).toEqual({ web: "<Web application>", batch: "<Batch job>" });
    for (const path of ["approval_status", "eol.status", "eol.source"]) {
      const shown = optionNames[path];
      expect(Object.keys(shown), path).toEqual(OPTIONS[path].map((o) => o.key));
      for (const [k, v] of Object.entries(shown)) {
        expect(v, `${path}.${k}`).toBeTruthy();
        expect(v, `${path}.${k}`).not.toMatch(/^option\./);
      }
    }
  });

  it("words the end-of-life statuses as the card page does", () => {
    const card = i18n.getFixedT("en", "cards");
    expect(names().optionNames["eol.status"]).toEqual({
      eol: card("eol.status.endOfLife"),
      approaching: card("eol.status.approachingEol"),
      supported: card("eol.status.supported"),
      unknown: card("eol.status.unknown"),
    });
  });

  it("leaves a field it cannot name out, so the sentence says 'a field', never a key or an empty text", () => {
    const { fieldNames } = fieldNamesFor({
      type,
      vocabulary: {
        ...vocabulary,
        fields: [
          { path: "attributes.gone", type: "text", group: "attributes", source: "attribute", key: "gone" },
          { path: "stakeholders.ghost", type: "stakeholder_role", group: "stakeholders", source: "stakeholder", key: "ghost" },
          { path: "mystery", type: "text", group: "card", source: "builtin" },
        ],
      },
      roleNames: {},
      relationNames: {},
      label: { field: (e) => e.label, option: (e) => e.label, subtype: (e) => e.label },
      t: en as (key: string, values?: Record<string, string | number>) => string,
      exists,
    });
    expect(fieldNames).toEqual({});
  });
});

const rule = (id: string, over: Partial<AutomationRule> = {}): AutomationRule =>
  ({
    id,
    name: id,
    subject_type: "Application",
    trigger: { kind: "card.updated" },
    conditions: { mode: "all", members: [] },
    actions: [],
    ...over,
  }) as AutomationRule;

const USER = "11111111-aaaa-4aaa-8aaa-111111111111";
const TAG_A = "22222222-bbbb-4bbb-8bbb-222222222222";
const TAG_B = "55555555-eeee-4eee-8eee-555555555555";
const withRefs = (tag: string) =>
  rule("r", {
    actions: [
      { kind: "create_todo", assignee: { kind: "user", user_id: USER } },
      { kind: "set_tags", mode: "add", tag_ids: [tag] },
    ],
  });
const calls = (path: string) => mockApi.calls.filter((c) => c.method === "get" && c.path === path).length;

describe("useSentenceNames", () => {
  beforeEach(() => {
    mockApi.reset();
    invalidateUserOptions();
    mockApi.on("get", /^\/automations\/vocabulary/, vocabularyFixture);
    mockApi.on("get", "/users", [{ id: USER, display_name: "Ada" }]);
    mockApi.on("get", "/tag-groups", [
      { id: "g", name: "G", mode: "multi", tags: [{ id: TAG_A, name: "Critical" }, { id: TAG_B, name: "Legacy" }] },
    ]);
  });

  it("asks again only for the ids that changed", async () => {
    const { result, rerender } = renderHook(({ rules }) => useSentenceNames(rules), {
      initialProps: { rules: [withRefs(TAG_A)] },
    });
    await waitFor(() => expect(result.current.tagNames[TAG_A]).toBe("Critical"));
    expect([calls("/users"), calls("/tag-groups")]).toEqual([1, 1]);
    rerender({ rules: [withRefs(TAG_B)] });
    await waitFor(() => expect(result.current.tagNames[TAG_B]).toBe("Legacy"));
    expect([calls("/users"), calls("/tag-groups")]).toEqual([1, 1]);
    expect(result.current.userNames[USER]).toBe("Ada");
  });

  it("does not refetch vocabularies, users or cards when the rules are reordered", async () => {
    mockApi.on("get", "/users", [
      { id: USER, display_name: "Ada" },
      { id: "u2", display_name: "Bob" },
    ]);
    mockApi.on("get", /^\/cards/, {
      items: [
        { id: "c1", name: "Billing", type: "Application" },
        { id: "c2", name: "Hosting", type: "Service" },
      ],
      total: 2,
    });
    const referencing = (subject_type: string, user_id: string, card_id: string) =>
      rule(subject_type, {
        subject_type,
        actions: [
          { kind: "create_todo", assignee: { kind: "user", user_id } },
          { kind: "set_parent", target: { kind: "card", card_id } },
        ],
      });
    const rules = [referencing("Service", "u2", "c2"), referencing("Application", USER, "c1")];
    const { result, rerender } = renderHook(useSentenceNames, { initialProps: rules });
    await waitFor(() => {
      expect(result.current.vocabularies.Application).toBeDefined();
      expect(result.current.vocabularies.Service).toBeDefined();
      expect(result.current.userNames).toEqual({ [USER]: "Ada", u2: "Bob" });
      expect(result.current.cardNames).toEqual({ c1: "Billing", c2: "Hosting" });
    });

    const before = mockApi.calls.length;
    invalidateUserOptions(); // A cache hit would hide a repeated lookup.
    rerender([...rules].reverse());
    expect(mockApi.calls.length).toBe(before);
  });

  it("does not fetch the whole user list again when the rule points at another person", async () => {
    const OTHER = "66666666-ffff-4fff-8fff-666666666666";
    mockApi.on("get", "/users", [{ id: USER, display_name: "Ada" }, { id: OTHER, display_name: "Bob" }]);
    const asking = (id: string) => rule("r", { actions: [{ kind: "create_todo", assignee: { kind: "user", user_id: id } }] });
    const { result, rerender } = renderHook(({ rules }) => useSentenceNames(rules), { initialProps: { rules: [asking(USER)] } });
    await waitFor(() => expect(result.current.userNames[USER]).toBe("Ada"));
    rerender({ rules: [asking(OTHER)] });
    await waitFor(() => expect(result.current.userNames[OTHER]).toBe("Bob"));
    expect(calls("/users")).toBe(1);
  });

  it("uses the tag groups it is given instead of asking for them", async () => {
    const groups = [{ id: "g", name: "G", mode: "multi", tags: [{ id: TAG_A, name: "Given" }] }] as never;
    const { result } = renderHook(() => useSentenceNames([withRefs(TAG_A)], { data: groups }));
    await waitFor(() => expect(result.current.tagNames[TAG_A]).toBe("Given"));
    expect(calls("/tag-groups")).toBe(0);
  });

  it("tells a card type that no longer exists from a vocabulary that failed to load", async () => {
    mockApi.fail("get", /^\/automations\/vocabulary/, 404);
    const gone = renderHook(() => useSentenceNames([rule("r")]));
    await waitFor(() => expect(gone.result.current.vocabularyMissing).toBe(true));
    expect(gone.result.current.vocabularyFailed).toBe(false);
    mockApi.fail("get", /^\/automations\/vocabulary/, 500);
    const broken = renderHook(() => useSentenceNames([rule("r")]));
    await waitFor(() => expect(broken.result.current.vocabularyFailed).toBe(true));
    expect(broken.result.current.vocabularyMissing).toBe(false);
  });

  it("asks for nothing when the language changes", async () => {
    mockApi.on("get", "/users", []);
    const { result } = renderHook(() => useSentenceNames([withRefs(TAG_A)]));
    await waitFor(() => expect(result.current.userNames[USER]).toBe("a person"));
    const before = mockApi.calls.length;
    await act(async () => {
      await i18n.changeLanguage("fr");
    });
    expect(mockApi.calls.length).toBe(before);
    await act(async () => {
      await i18n.changeLanguage("en");
    });
    expect(mockApi.calls.length).toBe(before);
  });

  it("never sends a hidden card's token to the card-name lookup", async () => {
    const CARD = "33333333-cccc-4ccc-8ccc-333333333333";
    mockApi.on("get", /^\/automations\/vocabulary/, {
      ...vocabularyFixture,
      fields: [...vocabularyFixture.fields, { path: "parent_id", type: "card", group: "card", source: "builtin" }],
      operators: { ...vocabularyFixture.operators, card: ["is_one_of"] },
    });
    mockApi.on("get", /^\/cards/, { items: [{ id: CARD, name: "Billing", type: "Application" }], total: 1 });
    const conditions = {
      mode: "all" as const,
      members: [{ field: "parent_id", op: "is_one_of", value: [CARD, "hidden:tok1"] }],
    };
    const { result } = renderHook(() => useSentenceNames([rule("r", { conditions })]));
    await waitFor(() => expect(result.current.cardNames[CARD]).toBe("Billing"));
    const cardCalls = mockApi.calls.filter((c) => c.path.startsWith("/cards"));
    expect(cardCalls.length).toBeGreaterThan(0);
    expect(cardCalls.every((c) => !c.path.includes("hidden") && c.path.includes(CARD))).toBe(true);
    expect(Object.keys(result.current.cardNames)).not.toContain("hidden:tok1");
  });

  it("asks for no card at all when every card is hidden", async () => {
    mockApi.on("get", /^\/automations\/vocabulary/, {
      ...vocabularyFixture,
      fields: [...vocabularyFixture.fields, { path: "parent_id", type: "card", group: "card", source: "builtin" }],
    });
    const conditions = {
      mode: "all" as const,
      members: [{ field: "parent_id", op: "is", value: "hidden:tok1" }],
    };
    const { result } = renderHook(() => useSentenceNames([rule("r", { conditions })]));
    await waitFor(() => expect(result.current.vocabularies.Application).toBeDefined());
    expect(mockApi.calls.filter((c) => c.path.startsWith("/cards"))).toEqual([]);
  });

  it("never exposes an id while its name is still being fetched", async () => {
    const { result } = renderHook(() => useSentenceNames([withRefs(TAG_A)]));
    expect(Object.values(result.current.userNames)).not.toContain(USER);
    await waitFor(() => expect(result.current.userNames[USER]).toBeTruthy());
    expect(Object.values(result.current.userNames)).not.toContain(USER);
  });
});

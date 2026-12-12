import { describe, it, expect } from "vitest";

import {
  allFieldsHidden,
  buildSectionOrder,
  calculatedFieldKeys,
  customSectionsOf,
  hiddenFieldKeys,
  isSectionCollapsedByDefault,
  initiativeSummaryAnchors,
  initiativeSummaryGroups,
  makeSectionConfigReader,
  sectionDefaultExpanded,
} from "./sectionConfig";
import type { SectionConfig, SectionDef } from "@/types";

const customSections: SectionDef[] = [
  { section: "Commercials", fields: [] },
  { section: "Operations", fields: [] },
];

const read = (sc: Parameters<typeof makeSectionConfigReader>[0]) =>
  makeSectionConfigReader(sc, customSections);

describe("makeSectionConfigReader", () => {
  describe("expanded", () => {
    it("uses the fallback when the section is unconfigured", () => {
      const sec = read({});
      // Relations is the one built-in that defaults to collapsed.
      expect(sec.expanded("relations", false)).toBe(false);
      expect(sec.expanded("description", true)).toBe(true);
    });

    it("honours an explicit true even when the fallback is collapsed", () => {
      // The reported bug: Relations configured "not collapsed" stayed collapsed
      // because the old check (`!== false ? fallback : false`) folded an
      // explicit `true` back into the collapsed fallback.
      const sec = read({ relations: { defaultExpanded: true } });
      expect(sec.expanded("relations", false)).toBe(true);
    });

    it("honours an explicit false even when the fallback is expanded", () => {
      const sec = read({ description: { defaultExpanded: false } });
      expect(sec.expanded("description", true)).toBe(false);
    });

    it("does not treat an unrelated stored key as a setting", () => {
      const sec = read({ relations: { hidden: false } });
      expect(sec.expanded("relations", false)).toBe(false);
      expect(sec.expanded("description", true)).toBe(true);
    });

    it("defaults the fallback parameter to true when omitted", () => {
      const sec = read({});
      expect(sec.expanded("description")).toBe(true);
    });
  });

  describe("raw", () => {
    it("distinguishes unconfigured from an explicit false", () => {
      const sec = read({ eol: { defaultExpanded: false } });
      // EolLinkSection needs this: `undefined` means "use my own default"
      // (expand only when a product is linked), not "collapse".
      expect(sec.raw("eol")).toBe(false);
      expect(sec.raw("lifecycle")).toBeUndefined();
    });

    it("returns an explicit true", () => {
      expect(read({ eol: { defaultExpanded: true } }).raw("eol")).toBe(true);
    });
  });

  describe("custom sections", () => {
    it("reads the custom:N key", () => {
      const sec = read({ "custom:1": { defaultExpanded: false } });
      expect(sec.expanded("custom:1", true)).toBe(false);
      expect(sec.expanded("custom:0", true)).toBe(true);
    });

    it("falls back to the legacy label key", () => {
      // Installs predating the custom:N scheme keyed custom sections by label.
      // The Card Layout editor still reads those, so the renderer must too.
      const sec = read({ Commercials: { defaultExpanded: false, hidden: true } });
      expect(sec.expanded("custom:0", true)).toBe(false);
      expect(sec.hidden("custom:0")).toBe(true);
    });

    it("prefers the custom:N key over a stale label key", () => {
      const sec = read({
        "custom:0": { defaultExpanded: true },
        Commercials: { defaultExpanded: false },
      });
      expect(sec.expanded("custom:0", true)).toBe(true);
    });

    it("never resolves a legacy label for a key that is not custom:-prefixed", () => {
      // "foo:0" has no direct entry and is not a custom:N key, but splitting
      // on ":" would still parse a valid customSections index (0) if the
      // "custom:" prefix check were ever skipped or loosened -- it must not be.
      const sec = read({ Commercials: { defaultExpanded: false } });
      expect(sec.expanded("foo:0", true)).toBe(true);
    });

    it("ignores a label key for an out-of-range index", () => {
      const sec = read({ Commercials: { defaultExpanded: false } });
      expect(sec.expanded("custom:9", true)).toBe(true);
    });
  });

  describe("hidden", () => {
    it("reports hidden sections and defaults to visible", () => {
      const sec = read({ lifecycle: { hidden: true }, tags: { hidden: false } });
      expect(sec.hidden("lifecycle")).toBe(true);
      expect(sec.hidden("tags")).toBe(false);
      expect(sec.hidden("relations")).toBe(false);
    });
  });

  describe("sectionDefaultExpanded", () => {
    it("collapses Relations and expands everything else", () => {
      expect(sectionDefaultExpanded("relations")).toBe(false);
      for (const key of ["description", "eol", "lifecycle", "hierarchy", "successors", "tags", "custom:0"]) {
        expect(sectionDefaultExpanded(key)).toBe(true);
      }
    });
  });

  describe("isSectionCollapsedByDefault", () => {
    it("reports Relations as collapsed when unconfigured", () => {
      // The bug: the Card Layout switch hardcoded "unconfigured = expanded", so
      // it read OFF on a Relations section the card rendered collapsed.
      expect(isSectionCollapsedByDefault(undefined, "relations")).toBe(true);
      expect(isSectionCollapsedByDefault({}, "relations")).toBe(true);
      expect(isSectionCollapsedByDefault(undefined, "description")).toBe(false);
    });

    it("lets an explicit setting override the section default", () => {
      expect(isSectionCollapsedByDefault({ defaultExpanded: true }, "relations")).toBe(false);
      expect(isSectionCollapsedByDefault({ defaultExpanded: false }, "description")).toBe(true);
    });
  });

  describe("editor / renderer agreement", () => {
    const keys = ["description", "eol", "lifecycle", "hierarchy", "successors", "tags", "relations", "custom:0"];
    const stored: (boolean | undefined)[] = [undefined, true, false];

    it("shows the switch as exactly the inverse of what the card will render", () => {
      // The Card Layout switch and CardDetailContent must never disagree —
      // that divergence is what made the Relations toggle look wrong.
      for (const key of keys) {
        for (const value of stored) {
          const cfg: SectionConfig | undefined =
            value === undefined ? undefined : { defaultExpanded: value };
          const reader = makeSectionConfigReader(
            cfg ? { [key]: cfg } : {},
            customSections,
          );
          expect(isSectionCollapsedByDefault(cfg, key)).toBe(
            !reader.expanded(key, sectionDefaultExpanded(key)),
          );
        }
      }
    });

    it("flips on one click and round-trips on two", () => {
      // `onToggleCollapsed` writes `isSectionCollapsedByDefault(cfg, key)`.
      const toggle = (cfg: SectionConfig | undefined, key: string): SectionConfig => ({
        ...cfg,
        defaultExpanded: isSectionCollapsedByDefault(cfg, key),
      });

      for (const key of keys) {
        const before = isSectionCollapsedByDefault(undefined, key);
        const once = toggle(undefined, key);
        expect(isSectionCollapsedByDefault(once, key)).toBe(!before);
        const twice = toggle(once, key);
        expect(isSectionCollapsedByDefault(twice, key)).toBe(before);
      }
    });
  });

  it("tolerates a missing section_config", () => {
    const sec = makeSectionConfigReader(undefined, []);
    expect(sec.expanded("relations", false)).toBe(false);
    expect(sec.expanded("description", true)).toBe(true);
    expect(sec.raw("eol")).toBeUndefined();
    expect(sec.hidden("lifecycle")).toBe(false);
  });
});

describe("buildSectionOrder", () => {
  const none = { hierarchy: false, successors: false };
  const both = { hierarchy: true, successors: true };

  it("uses the built-in order when none is stored", () => {
    expect(buildSectionOrder({}, 2, both)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "custom:0",
      "custom:1",
      "hierarchy",
      "successors",
      "tags",
      "relations",
    ]);
  });

  it("leaves hierarchy and successors out of the built-in order for a type without them", () => {
    expect(buildSectionOrder(undefined, 0, none)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "tags",
      "relations",
    ]);
  });

  it("treats an empty stored order as none", () => {
    expect(buildSectionOrder({ __order: [] }, 0, none)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "tags",
      "relations",
    ]);
  });

  it("keeps a stored order and appends the custom sections it does not name", () => {
    const sc = { __order: ["relations", "custom:1", "tags", "description"] };
    expect(buildSectionOrder(sc, 3, none)).toEqual([
      "relations",
      "custom:1",
      "tags",
      "description",
      "eol",
      "custom:0",
      "custom:2",
    ]);
  });

  it("splices successors, then tags, in just before relations", () => {
    const sc = { __order: ["description", "relations", "lifecycle"] };
    expect(buildSectionOrder(sc, 0, both)).toEqual([
      "description",
      "successors",
      "tags",
      "relations",
      "eol",
      "lifecycle",
    ]);
  });

  it("appends them when the stored order has no relations", () => {
    const sc = { __order: ["description"] };
    expect(buildSectionOrder(sc, 0, both)).toEqual(["description", "eol", "successors", "tags"]);
  });

  it("never adds successors to a type that has none, and never moves a stored one", () => {
    expect(buildSectionOrder({ __order: ["relations"] }, 0, none)).toEqual([
      "eol",
      "tags",
      "relations",
    ]);
    const stored = { __order: ["successors", "tags", "eol", "relations"] };
    expect(buildSectionOrder(stored, 0, both)).toEqual(["successors", "tags", "eol", "relations"]);
  });

  it("drops a stored hierarchy or successors the type no longer has", () => {
    const sc = { __order: ["hierarchy", "successors", "tags", "eol", "relations"] };
    expect(buildSectionOrder(sc, 0, none)).toEqual(["tags", "eol", "relations"]);
    expect(buildSectionOrder(sc, 0, { hierarchy: true, successors: false })).toEqual([
      "hierarchy",
      "tags",
      "eol",
      "relations",
    ]);
  });
});

describe("buildSectionOrder costs", () => {
  const cost = { hierarchy: false, successors: false, costs: true };
  const none = { hierarchy: false, successors: false };

  it("puts costs after lifecycle in the built-in order of a cost-item type only", () => {
    expect(buildSectionOrder(undefined, 1, cost)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "costs",
      "custom:0",
      "tags",
      "relations",
    ]);
    expect(buildSectionOrder(undefined, 0, none)).not.toContain("costs");
  });

  it("splices costs after lifecycle into a stored order that predates it", () => {
    const sc = { __order: ["description", "lifecycle", "relations"] };
    expect(buildSectionOrder(sc, 0, cost)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "costs",
      "tags",
      "relations",
    ]);
    expect(buildSectionOrder(sc, 0, none)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "tags",
      "relations",
    ]);
  });

  it("keeps a stored costs where the admin put it, and drops it for another type", () => {
    const sc = { __order: ["costs", "description", "tags", "relations"] };
    expect(buildSectionOrder(sc, 0, cost)).toEqual([
      "costs",
      "description",
      "eol",
      "tags",
      "relations",
    ]);
    expect(buildSectionOrder(sc, 0, none)).toEqual(["description", "eol", "tags", "relations"]);
  });
});

describe("customSectionsOf", () => {
  it("drops the description extras section", () => {
    const schema: SectionDef[] = [
      { section: "__description", fields: [] },
      { section: "Commercials", fields: [] },
    ];
    expect(customSectionsOf(schema).map((s) => s.section)).toEqual(["Commercials"]);
    expect(customSectionsOf(undefined)).toEqual([]);
  });
});

describe("hiddenFieldKeys", () => {
  const subtypes = [
    { key: "saas", hidden_fields: ["hosting", "region"] },
    { key: "onprem" },
  ];

  it("hides the active subtype's fields", () => {
    expect([...hiddenFieldKeys(subtypes, "saas", {}, [])]).toEqual(["hosting", "region"]);
    expect([...hiddenFieldKeys(subtypes, "onprem", {}, [])]).toEqual([]);
    expect([...hiddenFieldKeys(subtypes, null, {}, [])]).toEqual([]);
    expect([...hiddenFieldKeys(undefined, "saas", {}, [])]).toEqual([]);
  });

  it("is empty when the subtype is set but matches none of the type's subtypes", () => {
    // Distinct from "onprem" above (which matches but has no hidden_fields):
    // here .find() itself must come back empty, not short-circuit to the
    // first entry.
    expect([...hiddenFieldKeys(subtypes, "nonexistent", {}, [])]).toEqual([]);
  });

  it("adds what registered extensions report and ignores the rest", () => {
    const reported = { acme: ["cost"], gone: ["owner"] };
    expect([...hiddenFieldKeys(subtypes, "saas", reported, ["acme"])]).toEqual([
      "hosting",
      "region",
      "cost",
    ]);
  });
});

describe("allFieldsHidden", () => {
  const section = (keys: string[]): SectionDef =>
    ({ section: "S", fields: keys.map((key) => ({ key })) }) as unknown as SectionDef;

  it("is true only when every field of a non-empty section is hidden", () => {
    expect(allFieldsHidden(section(["a", "b"]), new Set(["a", "b", "c"]))).toBe(true);
    expect(allFieldsHidden(section(["a", "b"]), new Set(["a"]))).toBe(false);
    expect(allFieldsHidden(section([]), new Set(["a"]))).toBe(false);
  });
});

describe("calculatedFieldKeys", () => {
  const schema = [
    { section: "A", fields: [{ key: "total" }, { key: "name" }] },
    { section: "B", fields: [{ key: "score" }] },
  ] as unknown as SectionDef[];

  it("lists calculated fields, then auto fields not already among them", () => {
    const calc = (k: string) => k === "total" || k === "score";
    expect(calculatedFieldKeys(schema, calc, ["costActual", "total"])).toEqual([
      "total",
      "score",
      "costActual",
    ]);
  });

  it("is empty with no schema and no auto fields", () => {
    expect(calculatedFieldKeys(undefined, () => true, [])).toEqual([]);
  });

  it("skips a section with no fields property instead of throwing", () => {
    const withGap = [
      { section: "A" },
      { section: "B", fields: [{ key: "score" }] },
    ] as unknown as SectionDef[];
    expect(calculatedFieldKeys(withGap, (k) => k === "score", [])).toEqual(["score"]);
    expect(calculatedFieldKeys([{ section: "A" }] as unknown as SectionDef[], () => true, [])).toEqual([]);
  });
});

describe("buildSectionOrder licensing", () => {
  const both = { hierarchy: false, successors: false, costs: true, licensing: true };
  const none = { hierarchy: false, successors: false };

  it("splices licensing after costs into an older stored order", () => {
    const sc = { __order: ["description", "lifecycle", "relations"] };
    expect(buildSectionOrder(sc, 0, both)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "costs",
      "licensing",
      "tags",
      "relations",
    ]);
    const withCosts = { __order: ["description", "costs", "lifecycle", "relations"] };
    expect(buildSectionOrder(withCosts, 0, both).slice(0, 4)).toEqual([
      "description",
      "costs",
      "licensing",
      "eol",
    ]);
    expect(
      buildSectionOrder(sc, 0, { hierarchy: false, successors: false, licensing: true }),
    ).toEqual(["description", "eol", "lifecycle", "licensing", "tags", "relations"]);
  });

  it("is in the built-in order after costs, and dropped for other types", () => {
    expect(buildSectionOrder(undefined, 0, both)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "costs",
      "licensing",
      "tags",
      "relations",
    ]);
    expect(buildSectionOrder(undefined, 0, none)).not.toContain("licensing");
  });

  it("drops licensing for another type even when a stored order names it", () => {
    const sc = { __order: ["licensing", "description", "tags", "relations"] };
    expect(buildSectionOrder(sc, 0, none)).toEqual(["description", "eol", "tags", "relations"]);
    expect(buildSectionOrder(sc, 0, both)).toContain("licensing");
  });

  it("keeps an existing licensing section once in its saved position", () => {
    const stored = ["licensing", "description", "costs", "eol", "tags", "relations"];
    expect(buildSectionOrder({ __order: stored }, 0, both)).toEqual(stored);
  });
});

describe("buildSectionOrder — End of Life in a stored order", () => {
  const none = { hierarchy: false, successors: false };

  it("keeps eol where a stored order puts it", () => {
    const sc = { __order: ["eol", "description", "lifecycle", "tags", "relations"] };
    expect(buildSectionOrder(sc, 0, none)).toEqual(["eol", "description", "lifecycle", "tags", "relations"]);
  });

  it("splices a missing eol in before lifecycle", () => {
    const sc = { __order: ["description", "lifecycle", "tags", "relations"] };
    expect(buildSectionOrder(sc, 0, none)).toEqual([
      "description",
      "eol",
      "lifecycle",
      "tags",
      "relations",
    ]);
  });

  it("else after description, else before relations", () => {
    expect(buildSectionOrder({ __order: ["tags", "description", "relations"] }, 0, none)).toEqual([
      "tags",
      "description",
      "eol",
      "relations",
    ]);
    expect(buildSectionOrder({ __order: ["tags", "relations"] }, 0, none)).toEqual([
      "tags",
      "eol",
      "relations",
    ]);
  });
});

describe("Initiative summary layout", () => {
  const section: SectionDef = {
    section: "Cost & Timeline",
    fields: [
      { key: "startDate", type: "date", label: "Start Date" },
      { key: "ActualEnd", type: "date", label: "Custom Actual End", group: "Delivery" },
      { key: "costActual", type: "cost", label: "Actual Cost" },
    ],
  };

  it("retains administrator groups and picks a visible alternative date", () => {
    const grouped = initiativeSummaryGroups(section, "Cost", "Timeline");
    expect(grouped.fields.map((field) => field.group)).toEqual(["Timeline", "Delivery", "Cost"]);
    expect(initiativeSummaryAnchors([section], new Set(["startDate"]))).toEqual({
      financial: undefined,
      schedule: "ActualEnd",
    });
    expect(initiativeSummaryAnchors([], new Set()).schedule).toBeUndefined();
  });

  it("initiativeSummaryGroups puts the Timeline group before the Cost group", () => {
    const costFirst: SectionDef = {
      section: "Cost & Timeline",
      fields: [
        { key: "costBudget", type: "cost", label: "Budget" },
        { key: "costActual", type: "cost", label: "Actual Cost" },
        { key: "owner", type: "text", label: "Owner" },
        { key: "startDate", type: "date", label: "Start Date" },
        { key: "actualStart", type: "date", label: "Actual Start" },
        { key: "endDate", type: "date", label: "End Date" },
        { key: "actualEnd", type: "date", label: "Actual End" },
      ],
    };
    const grouped = initiativeSummaryGroups(costFirst, "Cost", "Timeline");
    expect(grouped.fields.map((field) => field.key)).toEqual([
      "startDate", "actualStart", "endDate", "actualEnd", "costBudget", "costActual", "owner",
    ]);
    expect(grouped.fields.map((field) => field.group)).toEqual([
      "Timeline", "Timeline", "Timeline", "Timeline", "Cost", "Cost", undefined,
    ]);
  });

  it("initiativeSummaryGroups keeps the group of a cost or date field that already has one", () => {
    const configured: SectionDef = {
      section: "Cost & Timeline",
      fields: [
        { key: "costBudget", type: "cost", label: "Budget", group: "Money" },
        { key: "costActual", type: "cost", label: "Actual Cost" },
        { key: "startDate", type: "date", label: "Start Date", group: "Plan" },
        { key: "endDate", type: "date", label: "End Date" },
      ],
    };
    const grouped = initiativeSummaryGroups(configured, "Cost", "Timeline");
    const groupOf = Object.fromEntries(grouped.fields.map((f) => [f.key, f.group]));
    expect(groupOf).toEqual({
      costBudget: "Money",
      costActual: "Cost",
      startDate: "Plan",
      endDate: "Timeline",
    });
  });
});

describe("section config survivors", () => {
  const none = { hierarchy: false, successors: false };

  it("a custom section index that matches no section reads as unconfigured", () => {
    const sec = makeSectionConfigReader({ undefined: { defaultExpanded: true } } as never, customSections);
    expect(sec.expanded("custom:9", false)).toBe(false);
    expect(makeSectionConfigReader(undefined, customSections).expanded("custom:0", false)).toBe(false);
  });

  it("does not use an empty legacy section label as a configuration key", () => {
    const reader = makeSectionConfigReader({ "": { defaultExpanded: true, hidden: true } }, [
      { section: "", fields: [] },
    ]);
    expect(reader.raw("custom:0")).toBeUndefined();
    expect(reader.expanded("custom:0", false)).toBe(false);
    expect(reader.hidden("custom:0")).toBe(false);
  });

  it("splices eol straight after a description that leads the stored order", () => {
    expect(buildSectionOrder({ __order: ["description", "relations"] }, 0, none)).toEqual([
      "description", "eol", "tags", "relations",
    ]);
  });

  it("splices costs and licensing after a lifecycle that leads the stored order", () => {
    const sc = { __order: ["lifecycle", "relations"] };
    expect(buildSectionOrder(sc, 0, { ...none, costs: true })).toEqual([
      "eol", "lifecycle", "costs", "tags", "relations",
    ]);
    expect(buildSectionOrder(sc, 0, { ...none, licensing: true })).toEqual([
      "eol", "lifecycle", "licensing", "tags", "relations",
    ]);
  });

  it("inserts financial sections after a leading lifecycle without moving a saved eol", () => {
    const sc = { __order: ["lifecycle", "tags", "relations", "eol"] };
    expect(buildSectionOrder(sc, 0, { ...none, costs: true, licensing: true })).toEqual([
      "lifecycle", "costs", "licensing", "tags", "relations", "eol",
    ]);
    expect(buildSectionOrder(sc, 0, { ...none, licensing: true })).toEqual([
      "lifecycle", "licensing", "tags", "relations", "eol",
    ]);
  });

  it("puts costs and licensing first when the stored order has no lifecycle or costs", () => {
    const sc = { __order: ["description", "relations"] };
    expect(buildSectionOrder(sc, 0, { ...none, costs: true }).slice(0, 2)).toEqual(["costs", "description"]);
    expect(buildSectionOrder(sc, 0, { ...none, licensing: true }).slice(0, 2)).toEqual([
      "licensing", "description",
    ]);
  });

  it("hiddenFieldKeys ignores an empty-string subtype", () => {
    const subtypes = [{ key: "", hidden_fields: ["h"] }];
    expect([...hiddenFieldKeys(subtypes, "", {}, [])]).toEqual([]);
  });

  it("initiativeSummaryGroups leaves every other section untouched", () => {
    const other: SectionDef = {
      section: "Other",
      fields: [
        { key: "costActual", type: "cost", label: "Cost" },
        { key: "startDate", type: "date", label: "Start" },
      ],
    };
    expect(initiativeSummaryGroups(other, "Cost", "Timeline")).toBe(other);
  });

  describe("initiativeSummaryAnchors schedule", () => {
    const f = (key: string, type = "date") => ({ key, type, label: key }) as SectionDef["fields"][number];
    const sectionOf = (name: string, ...fields: SectionDef["fields"]): SectionDef => ({ section: name, fields });

    it("prefers the latest standard date and falls back down the list", () => {
      const all = sectionOf("Cost & Timeline", f("startDate"), f("actualStart"), f("endDate"), f("actualEnd"));
      expect(initiativeSummaryAnchors([all], new Set()).schedule).toBe("actualEnd");
      expect(initiativeSummaryAnchors([all], new Set(["actualEnd", "endDate", "actualStart"])).schedule).toBe(
        "startDate",
      );
    });

    it("falls back to a date field of the Cost & Timeline section", () => {
      const s = sectionOf("Cost & Timeline", f("note", "text"), f("goLive"));
      expect(initiativeSummaryAnchors([s], new Set()).schedule).toBe("goLive");
      expect(initiativeSummaryAnchors([s], new Set(["goLive"])).schedule).toBeUndefined();
    });

    it("ignores a custom date in an unrelated section, but not one beside a standard date field", () => {
      const unrelated = sectionOf("Other", f("goLive"));
      expect(initiativeSummaryAnchors([unrelated], new Set()).schedule).toBeUndefined();
      const beside = sectionOf("Other", f("startDate"), f("goLive"));
      expect(initiativeSummaryAnchors([beside], new Set(["startDate"])).schedule).toBe("goLive");
    });

    it("anchors the financial summary on costActual only when both cost fields show", () => {
      const s = sectionOf("Cost & Timeline", f("costBudget", "cost"), f("costActual", "cost"));
      expect(initiativeSummaryAnchors([s], new Set()).financial).toBe("costActual");
      expect(initiativeSummaryAnchors([s], new Set(["costBudget"])).financial).toBeUndefined();
    });
  });
});

import i18n from "@/i18n";
import type { TagGroup } from "@/types";
import type { FormEnv } from "./actionForms";
import type { SummaryLabels } from "./summary";
import { vocabularyFixture } from "./vocabularyFixture";

export const TAG_GROUPS = [
  { id: "g1", name: "Domain", mode: "multi", mandatory: false, tags: [{ id: "t1", name: "Finance" }] },
] as unknown as TagGroup[];

/** The names a sentence is worded with, over the real English table. */
export const fixtureLabels = (): SummaryLabels => ({
  t: i18n.getFixedT("en", "automations") as SummaryLabels["t"],
  vocabulary: vocabularyFixture,
  typeNames: { Application: "Application", ITComponent: "IT Component" },
  fieldNames: {
    "attributes.criticality": "Business criticality",
    "attributes.active": "Active",
    "attributes.launched": "Launch date",
    name: "Name",
  },
  optionNames: { "attributes.criticality": { high: "Mission critical", low: "Minor" } },
  roleNames: { owner: "Owner" },
  relationNames: { uses: "uses" },
  tagNames: { t1: "Finance" },
  userNames: { u1: "Ada Lovelace" },
  cardNames: { c1: "Alpha" },
  subtypeNames: { businessApplication: "Business application" },
});

/** What an action form needs from the metamodel and the vocabulary, for an Application rule. */
export const formEnv = (over: Partial<FormEnv> = {}): FormEnv => ({
  vocabulary: vocabularyFixture,
  labels: fixtureLabels(),
  subjectType: "Application",
  triggerKind: "card.updated",
  tagGroups: TAG_GROUPS,
  roles: [{ key: "owner", label: "Owner" }],
  hasHierarchy: true,
  subtypes: [{ key: "businessApplication", label: "Business application" }],
  subtypesOf: (type) => (type === "ITComponent" ? [{ key: "saas", label: "SaaS" }] : []),
  relations: [{ key: "uses", label: "uses IT Component", otherType: "ITComponent" }],
  disabled: false,
  ...over,
});

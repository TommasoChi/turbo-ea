import { describe, expect, it } from "vitest";

import type { AutomationVocabulary, CardType } from "@/types";
import { fieldNamesFor } from "./useSentenceNames";
import { vocabularyFixture } from "./vocabularyFixture";

const type = {
  key: "Application",
  fields_schema: [
    {
      section: "Main",
      fields: [
        {
          key: "criticality",
          label: "Criticality",
          type: "single_select",
          options: [
            { key: "high", label: "High" },
            { key: "low", label: "Low" },
          ],
        },
      ],
    },
  ],
} as unknown as CardType;

const label = (e: { label: string }) => `<${e.label}>`;
const builtin = (path: string) => ({ name: "the name", data_quality: "the data quality" })[path] ?? "";
// Names that differ from the vocabulary's own labels: the result must come from the metamodel.
const vocabulary = {
  ...vocabularyFixture,
  fields: [...vocabularyFixture.fields, { path: "attributes.gone", type: "text", label: "Server label", group: "attributes" }],
} as AutomationVocabulary;

describe("fieldNamesFor", () => {
  const out = fieldNamesFor(type, vocabulary, { owner: "Owner" }, label, builtin);

  it("names an attribute and its options from the metamodel, not from the vocabulary", () => {
    expect(out.fieldNames["attributes.criticality"]).toBe("<Criticality>");
    expect(out.optionNames["attributes.criticality"]).toEqual({ high: "<High>", low: "<Low>" });
  });

  it("names a stakeholder field after its role", () => {
    expect(out.fieldNames["stakeholders.owner"]).toBe("Owner");
  });

  it("names a built-in field through the translated builtin lookup", () => {
    expect(out.fieldNames.name).toBe("the name");
    expect(out.fieldNames.data_quality).toBe("the data quality");
  });

  it("leaves a field it cannot name out, so the sentence says 'a field'", () => {
    expect(out.fieldNames["attributes.gone"]).toBeUndefined();
    expect(out.fieldNames["lifecycle.phase"]).toBeUndefined();
  });
});

import { describe, expect, it } from "vitest";

import en from "@/i18n/locales/en/automations.json";

const table = en as Record<string, string>;
describe("problem sentences", () => {
  it("uses only placeholders a problem carries: a number, the field it is about, the placeholder refused, or a host or secret name", () => {
    const used = Object.entries(table)
      .filter(([k]) => k.startsWith("problems."))
      .flatMap(([, v]) => [...v.matchAll(/\{\{(\w+)\}\}/g)].map((m) => m[1]));
    expect(new Set(used)).toEqual(new Set(["min", "max", "field", "placeholder", "host", "name"]));
  });
});

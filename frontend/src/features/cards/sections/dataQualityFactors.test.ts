import { renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("@/hooks/useMetamodel", () => ({
  useMetamodel: () => ({
    types: TYPES,
    relationTypes: [],
    loading: false,
    getType: (key: string) => TYPES.find((t) => t.key === key),
  }),
}));

import i18n from "@/i18n";
import type { CardType, DataQualityFactor } from "@/types";
import { rankUnmet, unlocksScore, useFactorText } from "./dataQualityFactors";

const TYPES = [
  {
    key: "Application",
    label: "Application",
    fields_schema: [
      { section: "Details", fields: [{ key: "description", label: "Long text", type: "text" }] },
    ],
  },
] as unknown as CardType[];

const SPONSOR = { key: "sponsor", label: "Sponsor", translations: { label: { de: "Auftraggeber" } } };

function factor(kind: DataQualityFactor["kind"], key: string, gain: number | null = 10): DataQualityFactor {
  return { kind, key, weight: 1, filled: gain === null, gain, score_if_filled: null };
}

describe("unlocksScore", () => {
  it("is a blocked required field", () => {
    expect(unlocksScore(factor("field", "code"), ["code"])).toBe(true);
    expect(unlocksScore(factor("field", "code"), [])).toBe(false);
  });

  it("never gates a non-field slot even when a blocked field has its key", () => {
    for (const kind of ["description", "lifecycle", "subtype", "stakeholders", "relation", "tag_group"] as const) {
      expect(unlocksScore(factor(kind, kind), [kind])).toBe(false);
    }
  });
});

describe("rankUnmet", () => {
  it("puts gating fields first, then orders every other factor by gain", () => {
    const ranked = rankUnmet(
      [
        factor("field", "team", 40),
        factor("stakeholders", "stakeholders", 5),
        factor("field", "code", 1),
        factor("lifecycle", "lifecycle", 30),
        factor("field", "done", null),
      ],
      ["code"],
    );
    expect(ranked.map((f) => `${f.kind}:${f.key}`)).toEqual([
      "field:code",
      "field:team",
      "lifecycle:lifecycle",
      "stakeholders:stakeholders",
    ]);
  });
});

describe("useFactorText", () => {
  it("uses translated labels for approval blockers without changing their gains", () => {
    const { result } = renderHook(() => useFactorText("Application"));
    expect(result.current.approvalNames(["description", "subtype"], [SPONSOR])).toBe(
      "Description, Subtype, Stakeholder: Sponsor",
    );
    expect(result.current.gain(factor("stakeholders", "stakeholders", 8), [])).toBe("+8%");
    expect(result.current.gain(factor("description", "description", 12), [])).toBe("+12%");
    const subtype = factor("subtype", "subtype", 5);
    expect(result.current.gain(subtype, [])).toBe("+5%");
    expect(result.current.action(subtype)).toBe("Select a subtype");
    expect(result.current.noun(subtype)).toBe("Subtype");
  });

  it("names a field from the card type it is given now, not the one it was first given", () => {
    const { result, rerender } = renderHook(({ type }: { type: string | undefined }) => useFactorText(type), {
      initialProps: { type: "Application" as string | undefined },
    });
    expect(result.current.requiredField("description")).toBe("Long text");
    rerender({ type: undefined });
    expect(result.current.requiredField("description")).toBe(i18n.t("cards:dataQuality.field"));
  });
});

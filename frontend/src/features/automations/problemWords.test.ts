import { describe, expect, it } from "vitest";
import type { AutomationProblem } from "@/types";
import { problemText, withoutRepeats } from "./problemWords";

const p = (code: string, path: string): AutomationProblem => ({ code, path, params: {} });

describe("withoutRepeats", () => {
  it("keeps one problem per code and place, in order", () => {
    expect(withoutRepeats([p("a", "x"), p("a", "x"), p("a", "y"), p("b", "x")])).toEqual([p("a", "x"), p("a", "y"), p("b", "x")]);
  });
});

describe("problemText: the card type", () => {
  const t = ((key: string) =>
    ({
      "when.cardTypeMissing": "Choose a card type.",
      "problems.card_type_unknown": "The card type of this rule does not exist.",
    })[key] ?? key) as never;

  it("asks for a card type when none was chosen, with no params or an empty one", () => {
    expect(problemText(t, { code: "card_type_unknown", path: "subject_type" })).toBe("Choose a card type.");
    expect(problemText(t, p("card_type_unknown", "subject_type"))).toBe("Choose a card type.");
    expect(problemText(t, { code: "card_type_unknown", path: "subject_type", params: { subject_type: "" } })).toBe("Choose a card type.");
  });

  it("says the type does not exist when a named one is unknown", () => {
    expect(problemText(t, { code: "card_type_unknown", path: "subject_type", params: { subject_type: "Gone" } })).toBe(
      "The card type of this rule does not exist.",
    );
  });
});
